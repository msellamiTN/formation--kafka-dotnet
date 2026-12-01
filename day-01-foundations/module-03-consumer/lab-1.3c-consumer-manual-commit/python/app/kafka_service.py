import json
import logging
import socket
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Consumer, KafkaError, Producer

from .models import AuditMetrics, AuditRecord, DlqMessage, Transaction

logger = logging.getLogger(__name__)

COMMIT_BATCH_SIZE = 10


class AuditConsumerService:
    """Consumer `audit-compliance-service` avec **commit manuel** des offsets.

    - `enable.auto.commit=false` : l'application décide quand commiter
    - `store_offsets()` après chaque message traité, `commit()` toutes les
      10 messages (batch), avant révocation de partitions, et au shutdown
    - Journal d'audit **idempotent** (clé = transactionId) : les doublons
      sont détectés et comptabilisés
    - Échecs après 3 tentatives → DLQ avec headers de diagnostic
    """

    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str,
        topic: str,
        dlq_topic: str,
    ):
        self._topic = topic
        self._dlq_topic = dlq_topic
        self._group_id = group_id
        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "client.id": f"audit-worker-{socket.gethostname()}-{uuid4().hex[:8]}",
            "auto.offset.reset": "earliest",
            # *** COMMIT MANUEL : la fonctionnalité clé de ce lab ***
            "enable.auto.commit": False,
            "session.timeout.ms": 10000,
            "heartbeat.interval.ms": 3000,
            "max.poll.interval.ms": 300000,
            "partition.assignment.strategy": "cooperative-sticky",
            "error_cb": self._on_error,
        }

        self._dlq_producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": "audit-dlq-producer",
                "acks": "all",
            }
        )

        self._lock = threading.Lock()
        self._audit_log: dict[str, AuditRecord] = {}
        self._dlq_messages: list[DlqMessage] = []
        self._committed_offsets: dict[int, int] = {}
        self._messages_consumed = 0
        self._audit_records = 0
        self._duplicates_skipped = 0
        self._processing_errors = 0
        self._dlq_count = 0
        self._manual_commits = 0
        self._uncommitted_count = 0
        self._started_at: datetime | None = None
        self._last_commit_at: datetime | None = None
        self._last_message_at: datetime | None = None
        self._status = "Starting"

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._consumer: Consumer | None = None

    # ------------------------------------------------------------------ loop
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="audit-consumer", daemon=True)
        self._thread.start()

    def _commit_now(self, consumer: Consumer, msg=None) -> None:
        consumer.commit(asynchronous=False)
        with self._lock:
            self._manual_commits += 1
            self._last_commit_at = datetime.now(timezone.utc)
            if msg is not None:
                self._committed_offsets[msg.partition()] = msg.offset()

    def _run(self) -> None:
        self._started_at = datetime.now(timezone.utc)
        self._status = "Running"

        logger.info(
            "🚀 Starting Audit Consumer. Group: %s, Topic: %s, ManualCommit: ENABLED",
            self._group_id,
            self._topic,
        )

        consumer = Consumer(self._config)
        self._consumer = consumer

        def on_assign(c, partitions):
            logger.info(
                "✅ Partitions assigned: [%s]",
                ", ".join(str(p.partition) for p in partitions),
            )
            self._status = "Consuming"

        def on_revoke(c, partitions):
            # IMPORTANT : commiter AVANT que les partitions soient révoquées
            logger.warning(
                "⚠️ Partitions revoked: [%s] — Committing offsets before revocation",
                ", ".join(str(p.partition) for p in partitions),
            )
            try:
                self._commit_now(c)
                logger.info("✅ Offsets committed before revocation")
            except Exception:
                logger.error("Failed to commit offsets during revocation", exc_info=True)
            self._status = "Rebalancing"

        def on_lost(c, partitions):
            logger.error(
                "❌ Partitions lost: [%s] — Offsets may not be committed",
                ", ".join(str(p.partition) for p in partitions),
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

                self._process_with_retry(msg)

                # Stocke l'offset pour le prochain commit (succès OU envoyé en DLQ)
                consumer.store_offsets(msg)
                with self._lock:
                    self._uncommitted_count += 1
                    should_commit = self._uncommitted_count >= COMMIT_BATCH_SIZE
                    self._uncommitted_count = 0 if should_commit else self._uncommitted_count

                if should_commit:
                    self._commit_now(consumer, msg)
                    logger.debug(
                        "💾 Manual commit: P%s:O%s (%s messages)",
                        msg.partition(),
                        msg.offset(),
                        COMMIT_BATCH_SIZE,
                    )
        except Exception:
            logger.critical("Uncaught exception in Consumer loop", exc_info=True)
            self._status = "Faulted"
        finally:
            # GRACEFUL SHUTDOWN : commit final avant fermeture
            logger.info("🛑 Graceful shutdown: committing final offsets...")
            try:
                self._commit_now(consumer)
                logger.info("✅ Final offsets committed successfully")
            except Exception:
                logger.error("Failed to commit final offsets", exc_info=True)

            self._status = "Stopped"
            consumer.close()
            self._dlq_producer.flush(10.0)
            logger.info(
                "Consumer closed gracefully. Total commits: %s", self._manual_commits
            )

    def _on_error(self, err) -> None:
        logger.error("Consumer error: %s - %s", err.code(), err.str())
        if err.fatal():
            self._status = "Fatal Error"

    # ------------------------------------------------------------ processing
    def _process_with_retry(self, msg, max_retries: int = 3) -> bool:
        with self._lock:
            self._messages_consumed += 1
            self._last_message_at = datetime.now(timezone.utc)

        for attempt in range(1, max_retries + 1):
            try:
                transaction = Transaction.model_validate(json.loads(msg.value()))

                # IDEMPOTENCE : déjà traité ?
                with self._lock:
                    already_done = transaction.transaction_id in self._audit_log
                if already_done:
                    with self._lock:
                        self._duplicates_skipped += 1
                    logger.info(
                        "⏭️ Duplicate skipped: %s (already in audit log) | P%s:O%s",
                        transaction.transaction_id,
                        msg.partition(),
                        msg.offset(),
                    )
                    return True

                audit_record = AuditRecord(
                    transaction_id=transaction.transaction_id,
                    customer_id=transaction.customer_id,
                    amount=transaction.amount,
                    currency=transaction.currency,
                    type=transaction.type,
                    from_account=transaction.from_account,
                    to_account=transaction.to_account,
                    transaction_timestamp=transaction.timestamp,
                    kafka_partition=msg.partition(),
                    kafka_offset=msg.offset(),
                    consumer_group_id=self._group_id,
                    processing_attempts=attempt,
                )

                with self._lock:
                    self._audit_log[transaction.transaction_id] = audit_record
                    self._audit_records += 1

                logger.info(
                    "📋 Audit recorded: %s | %s | %s%s | %s | P%s:O%s | Attempt %s",
                    transaction.transaction_id,
                    transaction.customer_id,
                    transaction.amount,
                    transaction.currency,
                    transaction.type,
                    msg.partition(),
                    msg.offset(),
                    attempt,
                )

                time.sleep(0.03)  # simule la persistance DB (comme la version .NET)
                return True

            except Exception as exc:
                logger.warning(
                    "Processing attempt %s/%s failed for P%s:O%s: %s",
                    attempt,
                    max_retries,
                    msg.partition(),
                    msg.offset(),
                    exc,
                )
                if attempt < max_retries:
                    delay = 2 ** (attempt - 1)  # 1s, 2s
                    logger.info("⏳ Retrying in %ss...", delay)
                    time.sleep(delay)
                else:
                    with self._lock:
                        self._processing_errors += 1
                    self._send_to_dlq(msg, str(exc), attempt)
                    return False
        return False

    def _send_to_dlq(self, msg, error_reason: str, attempts: int) -> None:
        try:
            done = threading.Event()
            delivered: dict = {}

            def on_delivery(err, m):
                delivered["err"] = err
                done.set()

            self._dlq_producer.produce(
                self._dlq_topic,
                key=msg.key(),
                value=msg.value(),
                headers=[
                    ("original-topic", self._topic),
                    ("original-partition", str(msg.partition())),
                    ("original-offset", str(msg.offset())),
                    ("error-reason", error_reason),
                    ("attempts", str(attempts)),
                    ("consumer-group", self._group_id),
                    ("failed-at", datetime.now(timezone.utc).isoformat()),
                ],
                on_delivery=on_delivery,
            )
            self._dlq_producer.flush(10.0)
            done.wait(10.0)

            with self._lock:
                self._dlq_count += 1
                self._dlq_messages.append(
                    DlqMessage(
                        transaction_id=(msg.key() or b"unknown").decode("utf-8", "replace"),
                        original_message=msg.value().decode("utf-8", "replace"),
                        error_reason=error_reason,
                        attempts=attempts,
                        original_partition=msg.partition(),
                        original_offset=msg.offset(),
                    )
                )

            logger.warning(
                "☠️ Sent to DLQ: Key=%s | P%s:O%s | Reason: %s",
                msg.key(),
                msg.partition(),
                msg.offset(),
                error_reason,
            )
        except Exception:
            logger.error("Failed to send message to DLQ", exc_info=True)

    # ------------------------------------------------------------------- API
    def get_audit_log(self) -> list[AuditRecord]:
        with self._lock:
            return sorted(
                self._audit_log.values(), key=lambda a: a.audit_timestamp, reverse=True
            )

    def get_audit_record(self, transaction_id: str) -> AuditRecord | None:
        with self._lock:
            return self._audit_log.get(transaction_id)

    def get_dlq_messages(self) -> list[DlqMessage]:
        with self._lock:
            return list(self._dlq_messages)

    def get_metrics(self) -> AuditMetrics:
        with self._lock:
            return AuditMetrics(
                messages_consumed=self._messages_consumed,
                audit_records_created=self._audit_records,
                duplicates_skipped=self._duplicates_skipped,
                processing_errors=self._processing_errors,
                messages_sent_to_dlq=self._dlq_count,
                manual_commits=self._manual_commits,
                consumer_status=self._status,
                group_id=self._group_id,
                committed_offsets=dict(self._committed_offsets),
                started_at=self._started_at,
                last_commit_at=self._last_commit_at,
                last_message_at=self._last_message_at,
            )

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)
