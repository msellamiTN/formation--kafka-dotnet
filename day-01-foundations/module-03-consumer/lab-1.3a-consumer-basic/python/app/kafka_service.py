import json
import logging
import socket
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Consumer

from .models import ConsumerMetrics, FraudAlert, Transaction

logger = logging.getLogger(__name__)


class FraudDetectionConsumerService:
    """Consumer Kafka dans un thread dédié :

    - Groupe `fraud-detection-service`, CooperativeSticky, auto-commit (5s)
    - Désérialise la transaction, calcule un score de risque par règles
    - Génère une alerte fraude en mémoire si score >= 40
    - Suit les offsets par partition et l'historique des assignations
    """

    def __init__(self, bootstrap_servers: str, group_id: str, topic: str):
        self._topic = topic
        self._group_id = group_id
        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "client.id": f"fraud-detector-{socket.gethostname()}-{uuid4().hex[:8]}",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": True,
            "auto.commit.interval.ms": 5000,
            "session.timeout.ms": 10000,
            "heartbeat.interval.ms": 3000,
            "max.poll.interval.ms": 300000,
            "partition.assignment.strategy": "cooperative-sticky",
            "error_cb": self._on_error,
        }

        self._lock = threading.Lock()
        self._alerts: list[FraudAlert] = []
        self._partition_offsets: dict[int, int] = {}
        self._messages_consumed = 0
        self._fraud_alerts = 0
        self._processing_errors = 0
        self._total_risk_score = 0.0
        self._started_at: datetime | None = None
        self._last_message_at: datetime | None = None
        self._status = "Starting"

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._consumer: Consumer | None = None

    # ------------------------------------------------------------------ loop
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="fraud-consumer", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        self._started_at = datetime.now(timezone.utc)
        self._status = "Running"

        logger.info(
            "Starting Fraud Detection Consumer. Group: %s, Topic: %s, Servers: %s",
            self._group_id,
            self._topic,
            self._config["bootstrap.servers"],
        )

        consumer = Consumer(self._config)
        self._consumer = consumer

        def on_assign(c, partitions):
            logger.info(
                "✅ Partitions assigned: %s",
                ", ".join(f"[{p.partition}]" for p in partitions),
            )
            self._status = "Consuming"

        def on_revoke(c, partitions):
            logger.warning(
                "⚠️ Partitions revoked: %s",
                ", ".join(f"[{p.partition}]" for p in partitions),
            )
            self._status = "Rebalancing"

        def on_lost(c, partitions):
            logger.error(
                "❌ Partitions lost: %s",
                ", ".join(f"[{p.partition}]" for p in partitions),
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
                    logger.error("Consume error: %s", msg.error().str())
                    with self._lock:
                        self._processing_errors += 1
                    continue
                self._process_message(msg)
        except Exception:
            logger.critical("Uncaught exception in Consumer loop", exc_info=True)
            self._status = "Faulted"
        finally:
            self._status = "Stopped"
            consumer.close()
            logger.info("Consumer closed gracefully")

    def _on_error(self, err) -> None:
        logger.error(
            "Consumer error: Code=%s, Reason=%s, IsFatal=%s",
            err.code(),
            err.str(),
            err.fatal(),
        )
        if err.fatal():
            self._status = "Fatal Error"

    # ------------------------------------------------------------ processing
    def _process_message(self, msg) -> None:
        try:
            raw = msg.value()
            transaction = Transaction.model_validate(json.loads(raw))
        except Exception:
            logger.warning(
                "Failed to deserialize message at P%s:O%s",
                msg.partition(),
                msg.offset(),
            )
            with self._lock:
                self._processing_errors += 1
            return

        try:
            risk_score, risk_level, reason = self._calculate_risk_score(transaction)

            with self._lock:
                self._messages_consumed += 1
                self._total_risk_score += risk_score
                self._last_message_at = datetime.now(timezone.utc)
                self._partition_offsets[msg.partition()] = msg.offset()

            logger.info(
                "📦 Transaction %s | Customer: %s | %s %s | Risk: %s/100 (%s) | P%s:O%s",
                transaction.transaction_id,
                transaction.customer_id,
                transaction.amount,
                transaction.currency,
                risk_score,
                risk_level,
                msg.partition(),
                msg.offset(),
            )

            if risk_score >= 40:
                alert = FraudAlert(
                    transaction_id=transaction.transaction_id,
                    customer_id=transaction.customer_id,
                    amount=transaction.amount,
                    currency=transaction.currency,
                    type=str(transaction.type),
                    risk_score=risk_score,
                    risk_level=risk_level,
                    reason=reason,
                    kafka_partition=msg.partition(),
                    kafka_offset=msg.offset(),
                )
                with self._lock:
                    self._alerts.append(alert)
                    self._fraud_alerts += 1

                logger.warning(
                    "🚨 FRAUD ALERT: %s | %s | %s%s | Score: %s | %s",
                    transaction.transaction_id,
                    transaction.customer_id,
                    transaction.amount,
                    transaction.currency,
                    risk_score,
                    reason,
                )

            time.sleep(0.05)  # simule le temps de traitement (comme la version .NET)
        except Exception:
            logger.error(
                "Error processing message at P%s:O%s",
                msg.partition(),
                msg.offset(),
                exc_info=True,
            )
            with self._lock:
                self._processing_errors += 1

    @staticmethod
    def _calculate_risk_score(tx: Transaction) -> tuple[int, str, str]:
        score = 0
        reasons: list[str] = []

        if tx.amount > 10000:
            score += 40
            reasons.append(f"High amount: {tx.amount}{tx.currency}")
        elif tx.amount > 5000:
            score += 20
            reasons.append(f"Large amount: {tx.amount}{tx.currency}")

        if tx.type == 2:
            score += 30
            reasons.append("High-risk transaction type")

        if tx.timestamp.hour < 6 or tx.timestamp.hour > 22:
            score += 15
            reasons.append("Off-hours transaction")

        if tx.risk_score > 50:
            score += 20
            reasons.append(f"Original risk score high: {tx.risk_score}")

        score = min(score, 100)

        if score >= 75:
            level = "Critical"
        elif score >= 50:
            level = "High"
        elif score >= 25:
            level = "Medium"
        else:
            level = "Low"

        return score, level, " | ".join(reasons) if reasons else "No significant risk factors"

    # ------------------------------------------------------------------- API
    def get_alerts(self) -> list[FraudAlert]:
        with self._lock:
            return list(self._alerts)

    def get_high_risk_alerts(self) -> list[FraudAlert]:
        with self._lock:
            return sorted(
                (a for a in self._alerts if a.risk_score >= 50),
                key=lambda a: a.risk_score,
                reverse=True,
            )

    def get_metrics(self) -> ConsumerMetrics:
        with self._lock:
            return ConsumerMetrics(
                messages_consumed=self._messages_consumed,
                fraud_alerts_generated=self._fraud_alerts,
                processing_errors=self._processing_errors,
                average_risk_score=(
                    self._total_risk_score / self._messages_consumed
                    if self._messages_consumed > 0
                    else 0.0
                ),
                consumer_group_id=self._group_id,
                consumer_status=self._status,
                partition_offsets=dict(self._partition_offsets),
                started_at=self._started_at,
                last_message_at=self._last_message_at,
            )

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
