import json
import logging
import random
import threading
import time
from datetime import datetime, timezone

from confluent_kafka import Consumer, KafkaException, Producer
from confluent_kafka.error import KafkaError

from .models import ConsumerStats, DltMessageInfo
from .telemetry import (
    MESSAGES_DLT,
    MESSAGES_PROCESSED,
    MESSAGES_RETRIED,
    PROCESSING_ERRORS,
)

logger = logging.getLogger(__name__)


class ObservableDltConsumerService:
    """Consumer DLT-retry **instrumenté** — même logique que le lab 2.3a,
    enrichi d'observabilité :

    - Tracing OTel : span `process_message` (kafka.topic/partition/offset,
      message.key) + span enfant `send_to_dlt` (dlt.*, error.reason)
    - Prometheus : counters messages_processed/retried/dlt + processing_errors
      exposés sur `/metrics`
    """

    def __init__(
        self,
        bootstrap_servers: str,
        topic: str,
        group_id: str,
        dlt_topic: str,
        auto_offset_reset: str,
        max_retries: int,
        retry_backoff_ms: int,
        tracer,
    ):
        self._topic = topic
        self._group_id = group_id
        self._dlt_topic = dlt_topic
        self._max_retries = max_retries
        self._retry_backoff_ms = retry_backoff_ms
        self._tracer = tracer

        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "auto.offset.reset": auto_offset_reset,
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "session.timeout.ms": 45000,
            "heartbeat.interval.ms": 15000,
            "max.poll.interval.ms": 300000,
            "partition.assignment.strategy": "cooperative-sticky",
        }

        self._dlt_producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": "dlt-retry-producer",
                "acks": "all",
            }
        )

        self._lock = threading.Lock()
        self._messages_processed = 0
        self._messages_retried = 0
        self._messages_sent_to_dlt = 0
        self._processing_errors = 0
        self._partitions_assigned: list[str] = []
        self._rebalance_count = 0
        self._last_rebalance_time: datetime | None = None
        self._dlt_messages: list[DltMessageInfo] = []

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ loop
    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, name="observable-dlt-consumer", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        consumer = Consumer(self._config)

        def on_assign(c, partitions):
            with self._lock:
                self._rebalance_count += 1
                self._last_rebalance_time = datetime.now(timezone.utc)
                self._partitions_assigned = [
                    f"{p.topic}-{p.partition}" for p in partitions
                ]
            logger.info(
                "[REBALANCE] Partitions assigned: %s",
                ", ".join(self._partitions_assigned),
            )

        def on_revoke(c, partitions):
            revoked = ", ".join(f"{p.topic}-{p.partition}" for p in partitions)
            logger.info("[REBALANCE] Partitions revoked: %s", revoked)
            try:
                c.commit()
                logger.info("[REBALANCE] Offsets committed before revocation")
            except Exception as ex:
                logger.error("[REBALANCE] Error committing offsets: %s", ex)

        def on_lost(c, partitions):
            lost = ", ".join(f"{p.topic}-{p.partition}" for p in partitions)
            logger.error("[REBALANCE] Partitions lost: %s", lost)

        consumer.subscribe(
            [self._topic], on_assign=on_assign, on_revoke=on_revoke, on_lost=on_lost
        )
        logger.info("[CONSUMER] Subscribed to topic: %s", self._topic)
        logger.info("[CONSUMER] Group ID: %s | DLT: %s", self._group_id, self._dlt_topic)
        logger.info(
            "[CONSUMER] Max retries: %s, Backoff: %sms",
            self._max_retries,
            self._retry_backoff_ms,
        )

        try:
            while not self._stop.is_set():
                try:
                    msg = consumer.poll(1.0)
                    if msg is None:
                        continue
                    if msg.error():
                        logger.error("[ERROR] Consume error: %s", msg.error().str())
                        PROCESSING_ERRORS.inc()
                        with self._lock:
                            self._processing_errors += 1
                        continue

                    logger.info(
                        "[MESSAGE] Key: %s, Partition: %s, Offset: %s",
                        msg.key(),
                        msg.partition(),
                        msg.offset(),
                    )

                    # ── Span OTel : process_message ────────────────────
                    with self._tracer.start_as_current_span("process_message") as span:
                        span.set_attribute("kafka.topic", msg.topic())
                        span.set_attribute("kafka.partition", msg.partition())
                        span.set_attribute("kafka.offset", msg.offset())
                        key = msg.key()
                        span.set_attribute(
                            "message.key", key.decode("utf-8", "replace") if key else ""
                        )

                        success = self._process_with_retry(msg)

                        consumer.store_offsets(msg)
                        consumer.commit(message=msg)
                        if success:
                            MESSAGES_PROCESSED.inc()
                            with self._lock:
                                self._messages_processed += 1

                except KafkaException as ex:
                    logger.error("[ERROR] Consume error: %s", ex)
                    PROCESSING_ERRORS.inc()
                    with self._lock:
                        self._processing_errors += 1
        finally:
            consumer.close()
            self._dlt_producer.flush(10.0)

    # ------------------------------------------------------------ processing
    def _process_with_retry(self, msg) -> bool:
        for attempt in range(1, self._max_retries + 1):
            try:
                self._process_record(msg)
                return True
            except Exception as exc:
                if self._is_transient(exc) and attempt < self._max_retries:
                    MESSAGES_RETRIED.inc()
                    with self._lock:
                        self._messages_retried += 1
                    base_delay = self._retry_backoff_ms * (2 ** (attempt - 1))
                    jitter = random.randint(0, int(base_delay * 0.2))
                    delay_ms = base_delay + jitter
                    logger.warning(
                        "[RETRY] Attempt %s/%s for P%s:O%s — retrying in %sms: %s",
                        attempt,
                        self._max_retries,
                        msg.partition(),
                        msg.offset(),
                        delay_ms,
                        exc,
                    )
                    time.sleep(delay_ms / 1000.0)
                else:
                    logger.error(
                        "[ERROR] Non-retryable error for P%s:O%s: %s",
                        msg.partition(),
                        msg.offset(),
                        exc,
                    )
                    PROCESSING_ERRORS.inc()
                    MESSAGES_DLT.inc()
                    with self._lock:
                        self._processing_errors += 1
                    self._send_to_dlt(msg, str(exc), attempt)
                    return False

        logger.warning(
            "[DLT] Max retries (%s) exhausted for P%s:O%s",
            self._max_retries,
            msg.partition(),
            msg.offset(),
        )
        PROCESSING_ERRORS.inc()
        MESSAGES_DLT.inc()
        with self._lock:
            self._processing_errors += 1
        self._send_to_dlt(msg, "Max retries exceeded", self._max_retries)
        return False

    def _process_record(self, msg) -> None:
        value = msg.value()
        if not value or not value.strip():
            raise NonTransientError("Empty message value")

        try:
            doc = json.loads(value)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise NonTransientError(f"Invalid JSON: {exc}") from exc

        amount = doc.get("amount")
        if amount is not None and amount < 0:
            raise NonTransientError(
                f"Validation failed: negative amount ({amount})"
            )

        time.sleep(0.1)

    def _send_to_dlt(self, msg, error_reason: str, attempts: int) -> None:
        # ── Span OTel : send_to_dlt ──────────────────────────────────
        with self._tracer.start_as_current_span("send_to_dlt") as span:
            span.set_attribute("dlt.topic", self._dlt_topic)
            span.set_attribute("original.topic", msg.topic())
            span.set_attribute("original.partition", msg.partition())
            span.set_attribute("original.offset", msg.offset())
            span.set_attribute("error.reason", error_reason)
            span.set_attribute("retry.attempts", attempts)

            try:
                done = threading.Event()

                def on_delivery(err, m):
                    done.set()

                self._dlt_producer.produce(
                    self._dlt_topic,
                    key=msg.key(),
                    value=msg.value(),
                    headers=[
                        ("original-topic", msg.topic()),
                        ("original-partition", str(msg.partition())),
                        ("original-offset", str(msg.offset())),
                        ("error-reason", error_reason),
                        ("retry-count", str(attempts)),
                        ("consumer-group", self._group_id),
                        ("failed-at", datetime.now(timezone.utc).isoformat()),
                    ],
                    on_delivery=on_delivery,
                )
                self._dlt_producer.flush(10.0)
                done.wait(10.0)

                with self._lock:
                    self._messages_sent_to_dlt += 1
                    self._dlt_messages.append(
                        DltMessageInfo(
                            key=(msg.key() or b"").decode("utf-8", "replace"),
                            original_partition=msg.partition(),
                            original_offset=msg.offset(),
                            error_reason=error_reason,
                            attempts=attempts,
                        )
                    )

                logger.warning(
                    "[DLT] Sent to %s: Key=%s | P%s:O%s | Reason: %s",
                    self._dlt_topic,
                    msg.key(),
                    msg.partition(),
                    msg.offset(),
                    error_reason,
                )
            except Exception as ex:
                PROCESSING_ERRORS.inc()
                with self._lock:
                    self._processing_errors += 1
                logger.error("[ERROR] Failed to send to DLT: %s", ex)

    @staticmethod
    def _is_transient(exc: Exception) -> bool:
        if isinstance(exc, NonTransientError):
            return False
        if isinstance(exc, TimeoutError):
            return True
        if isinstance(exc, KafkaException):
            err = exc.args[0] if exc.args else None
            if isinstance(err, KafkaError):
                return not err.fatal()
            return True
        return False

    # ------------------------------------------------------------------- API
    def get_stats(self) -> ConsumerStats:
        with self._lock:
            return ConsumerStats(
                messages_processed=self._messages_processed,
                messages_retried=self._messages_retried,
                messages_sent_to_dlt=self._messages_sent_to_dlt,
                processing_errors=self._processing_errors,
                partitions_assigned=list(self._partitions_assigned),
                rebalance_count=self._rebalance_count,
                last_rebalance_time=(
                    self._last_rebalance_time.isoformat()
                    if self._last_rebalance_time
                    else "N/A"
                ),
            )

    def get_partitions(self) -> list[str]:
        with self._lock:
            return list(self._partitions_assigned)

    def get_dlt_messages(self) -> list[DltMessageInfo]:
        with self._lock:
            return list(self._dlt_messages)

    @property
    def dlt_topic(self) -> str:
        return self._dlt_topic

    @property
    def messages_sent_to_dlt(self) -> int:
        with self._lock:
            return self._messages_sent_to_dlt

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)


class NonTransientError(Exception):
    """Erreur permanente → DLT immédiat."""
