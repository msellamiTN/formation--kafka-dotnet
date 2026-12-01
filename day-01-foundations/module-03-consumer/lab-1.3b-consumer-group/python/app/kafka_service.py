import json
import logging
import socket
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Consumer

from .models import (
    ConsumerGroupMetrics,
    CustomerBalance,
    RebalancingEvent,
    Transaction,
)

logger = logging.getLogger(__name__)


class BalanceConsumerService:
    """Consumer group `balance-service` calculant les soldes clients en mémoire.

    Chaque instance a un `consumer_id` unique (member.id côté Kafka). Le
    cooperative-sticky assignor évite le stop-the-world lors du rebalancing ;
    chaque événement assigned/revoked/lost est consigné dans l'historique.
    """

    def __init__(self, bootstrap_servers: str, group_id: str, topic: str):
        self._topic = topic
        self._group_id = group_id
        self._consumer_id = f"balance-worker-{socket.gethostname()}-{uuid4().hex[:8]}"
        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "client.id": self._consumer_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": True,
            "auto.commit.interval.ms": 5000,
            "session.timeout.ms": 10000,
            "heartbeat.interval.ms": 3000,
            "max.poll.interval.ms": 300000,
            # CooperativeSticky : rééquilibrage incrémental (pas de stop-the-world)
            "partition.assignment.strategy": "cooperative-sticky",
            "error_cb": self._on_error,
        }

        self._lock = threading.Lock()
        self._balances: dict[str, CustomerBalance] = {}
        self._rebalancing_history: list[RebalancingEvent] = []
        self._assigned_partitions: list[int] = []
        self._partition_offsets: dict[int, int] = {}
        self._messages_consumed = 0
        self._balance_updates = 0
        self._processing_errors = 0
        self._started_at: datetime | None = None
        self._last_message_at: datetime | None = None
        self._status = "Starting"

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._consumer: Consumer | None = None

    @property
    def consumer_id(self) -> str:
        return self._consumer_id

    # ------------------------------------------------------------------ loop
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="balance-consumer", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        self._started_at = datetime.now(timezone.utc)
        self._status = "Running"

        logger.info(
            "🚀 Starting Balance Consumer [%s]. Group: %s, Topic: %s",
            self._consumer_id,
            self._group_id,
            self._topic,
        )

        consumer = Consumer(self._config)
        self._consumer = consumer

        def on_assign(c, partitions):
            partition_ids = [p.partition for p in partitions]
            with self._lock:
                self._assigned_partitions = list(partition_ids)
                self._rebalancing_history.append(
                    RebalancingEvent(
                        event_type="Assigned",
                        partitions=partition_ids,
                        details=(
                            f"Consumer {self._consumer_id} received "
                            f"{len(partition_ids)} partitions"
                        ),
                    )
                )
            logger.info(
                "✅ [%s] Partitions ASSIGNED: [%s]",
                self._consumer_id,
                ", ".join(map(str, partition_ids)),
            )
            self._status = "Consuming"

        def on_revoke(c, partitions):
            partition_ids = [p.partition for p in partitions]
            with self._lock:
                self._rebalancing_history.append(
                    RebalancingEvent(
                        event_type="Revoked",
                        partitions=partition_ids,
                        details=(
                            f"Consumer {self._consumer_id} lost "
                            f"{len(partition_ids)} partitions (rebalancing)"
                        ),
                    )
                )
            logger.warning(
                "⚠️ [%s] Partitions REVOKED: [%s] — Rebalancing in progress",
                self._consumer_id,
                ", ".join(map(str, partition_ids)),
            )
            self._status = "Rebalancing"

        def on_lost(c, partitions):
            partition_ids = [p.partition for p in partitions]
            with self._lock:
                self._rebalancing_history.append(
                    RebalancingEvent(
                        event_type="Lost",
                        partitions=partition_ids,
                        details=(
                            f"Consumer {self._consumer_id} unexpectedly lost "
                            f"{len(partition_ids)} partitions"
                        ),
                    )
                )
            logger.error(
                "❌ [%s] Partitions LOST: [%s]",
                self._consumer_id,
                ", ".join(map(str, partition_ids)),
            )
            self._status = "Partitions Lost"

        consumer.subscribe(
            [self._topic],
            on_assign=on_assign,
            on_revoke=on_revoke,
            on_lost=on_lost,
        )

        try:
            while not self._stop.is_set():
                msg = consumer.poll(1.0)
                if msg is None:
                    continue
                if msg.error():
                    logger.error(
                        "[%s] Consume error: %s", self._consumer_id, msg.error().str()
                    )
                    with self._lock:
                        self._processing_errors += 1
                    continue
                self._process_message(msg)
        except Exception:
            logger.critical(
                "[%s] Uncaught exception in Consumer loop",
                self._consumer_id,
                exc_info=True,
            )
            self._status = "Faulted"
        finally:
            self._status = "Stopped"
            consumer.close()
            logger.info("[%s] Consumer closed gracefully", self._consumer_id)

    def _on_error(self, err) -> None:
        logger.error(
            "[%s] Error: %s - %s", self._consumer_id, err.code(), err.str()
        )
        if err.fatal():
            self._status = "Fatal Error"

    # ------------------------------------------------------------ processing
    def _process_message(self, msg) -> None:
        try:
            transaction = Transaction.model_validate(json.loads(msg.value()))
        except Exception:
            with self._lock:
                self._processing_errors += 1
            return

        try:
            change = self._get_balance_change(transaction)
            now = datetime.now(timezone.utc)

            with self._lock:
                balance = self._balances.get(transaction.customer_id)
                if balance is None:
                    balance = CustomerBalance(
                        customer_id=transaction.customer_id,
                        balance=change,
                        transaction_count=1,
                        last_updated=now,
                        last_transaction_id=transaction.transaction_id,
                    )
                    self._balances[transaction.customer_id] = balance
                else:
                    balance.balance += change
                    balance.transaction_count += 1
                    balance.last_updated = now
                    balance.last_transaction_id = transaction.transaction_id

                self._messages_consumed += 1
                self._balance_updates += 1
                self._last_message_at = now
                self._partition_offsets[msg.partition()] = msg.offset()
                current_balance = balance.balance

            logger.info(
                "💰 [%s] %s: %s%s%s (type=%s) → Balance: %s%s | P%s:O%s",
                self._consumer_id,
                transaction.customer_id,
                "+" if change >= 0 else "",
                abs(change),
                transaction.currency,
                transaction.type,
                current_balance,
                transaction.currency,
                msg.partition(),
                msg.offset(),
            )

            time.sleep(0.02)  # simule le temps de traitement (comme la version .NET)
        except Exception:
            logger.error(
                "[%s] Error processing P%s:O%s",
                self._consumer_id,
                msg.partition(),
                msg.offset(),
                exc_info=True,
            )
            with self._lock:
                self._processing_errors += 1

    @staticmethod
    def _get_balance_change(tx: Transaction) -> float:
        # 3=Deposit, 1=Transfer → crédit ; 4=Withdrawal, 5=CardPayment, 7=BillPayment → débit
        if tx.type in (3, 1) and tx.amount > 0:
            return tx.amount
        if tx.type in (4, 5, 7):
            return -tx.amount
        return tx.amount

    # ------------------------------------------------------------------- API
    def get_all_balances(self) -> dict[str, CustomerBalance]:
        with self._lock:
            return dict(self._balances)

    def get_balance(self, customer_id: str) -> CustomerBalance | None:
        with self._lock:
            return self._balances.get(customer_id)

    def get_metrics(self) -> ConsumerGroupMetrics:
        with self._lock:
            return ConsumerGroupMetrics(
                consumer_id=self._consumer_id,
                group_id=self._group_id,
                status=self._status,
                assigned_partitions=list(self._assigned_partitions),
                messages_consumed=self._messages_consumed,
                balance_updates=self._balance_updates,
                processing_errors=self._processing_errors,
                partition_offsets=dict(self._partition_offsets),
                rebalancing_history=list(self._rebalancing_history),
                started_at=self._started_at,
                last_message_at=self._last_message_at,
            )

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
