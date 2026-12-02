import asyncio
import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import KafkaError, Message, Producer

from .models import ProducerMetrics, Transaction, TransactionResult

logger = logging.getLogger(__name__)

# Erreurs transitoires → retry ; tout le reste → DLQ immédiat
RETRIABLE_ERROR_CODES = {
    KafkaError._TRANSPORT,           # Local_Transport
    KafkaError._MSG_TIMED_OUT,       # Local_TimedOut
    KafkaError.NOT_ENOUGH_REPLICAS,  # NotEnoughReplicas
    KafkaError.LEADER_NOT_AVAILABLE, # LeaderNotAvailable
    KafkaError.REQUEST_TIMED_OUT,    # RequestTimedOut
}

ERROR_CODE_NAMES = {
    KafkaError._TRANSPORT: "Local_Transport",
    KafkaError._MSG_TIMED_OUT: "Local_TimedOut",
    KafkaError.NOT_ENOUGH_REPLICAS: "NotEnoughReplicas",
    KafkaError.LEADER_NOT_AVAILABLE: "LeaderNotAvailable",
    KafkaError.REQUEST_TIMED_OUT: "RequestTimedOut",
}


class ResilientKafkaProducerService:
    """Producer avec gestion d'erreurs complète :

    - Retry avec backoff exponentiel (1s, 2s, 4s) pour les erreurs transitoires
    - Circuit breaker : ouvert après 5 échecs consécutifs, fermé après 1 minute
    - Dead Letter Queue (DLQ) avec headers de diagnostic
    - Fallback fichier local si la DLQ échoue
    """

    CIRCUIT_BREAKER_THRESHOLD = 5
    CIRCUIT_BREAKER_TIMEOUT_S = 60.0
    MAX_RETRIES = 3

    def __init__(
        self,
        bootstrap_servers: str,
        topic: str,
        dlq_topic: str,
        client_id: str,
        fallback_dir: str = "fallback",
    ):
        self._topic = topic
        self._dlq_topic = dlq_topic
        self._fallback_dir = fallback_dir

        producer_config = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": client_id,
            "acks": "1",  # Leader — stabilité Sandbox (comme la version .NET)
            "enable.idempotence": False,
            "retries": 3,
            "retry.backoff.ms": 1000,
            "request.timeout.ms": 10000,
            "linger.ms": 10,
            "batch.size": 16384,
            "compression.type": "snappy",
            "error_cb": self._on_error,
        }
        self._producer = Producer(producer_config)
        self._dlq_producer = Producer(producer_config)
        self._executor = ThreadPoolExecutor(max_workers=4)

        self._lock = threading.RLock()
        self._consecutive_failures = 0
        self._last_failure: float = 0.0
        self._messages_produced = 0
        self._messages_failed = 0
        self._messages_sent_to_dlq = 0
        self._messages_saved_to_file = 0
        self._error_counts: dict[str, int] = {}

        logger.info(
            "Resilient Kafka Producer initialized → %s, Topic: %s, DLQ: %s",
            bootstrap_servers,
            topic,
            dlq_topic,
        )

    @staticmethod
    def _on_error(err) -> None:
        if err.fatal():
            logger.critical("FATAL Kafka Error: %s", err.str())
        else:
            logger.warning("Kafka Error: %s (Code: %s)", err.str(), err.code())

    def _produce_sync(self, producer: Producer, **kwargs) -> Message:
        done = threading.Event()
        delivered: dict = {}

        def on_delivery(err, msg) -> None:
            delivered["err"] = err
            delivered["msg"] = msg
            done.set()

        producer.produce(on_delivery=on_delivery, **kwargs)
        producer.flush(10.0)
        if not done.wait(10.0):
            raise TimeoutError("Kafka delivery timeout")
        if delivered["err"] is not None:
            raise KafkaProduceError(delivered["err"])
        return delivered["msg"]

    async def send_transaction(self, transaction: Transaction) -> TransactionResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor, self._send_sync, transaction
        )

    def _send_sync(self, transaction: Transaction) -> TransactionResult:
        # --- Circuit breaker ---
        if self.is_circuit_open():
            logger.warning(
                "Circuit breaker OPEN. Sending %s directly to DLQ",
                transaction.transaction_id,
            )
            self._send_to_dlq_sync(
                transaction, "Circuit breaker open", "CircuitBreakerException"
            )
            return TransactionResult(
                transaction_id=transaction.transaction_id,
                status="SentToDLQ",
                error_message="Circuit breaker is open - too many consecutive failures",
                attempts=0,
            )

        payload = json.dumps(
            transaction.model_dump(mode="json", by_alias=True), ensure_ascii=False
        )

        for attempt in range(self.MAX_RETRIES + 1):
            try:
                msg = self._produce_sync(
                    self._producer,
                    topic=self._topic,
                    key=transaction.customer_id,
                    value=payload,
                    headers=[
                        ("correlation-id", str(uuid4())),
                        ("event-type", "transaction.created"),
                        ("source", "ebanking-resilient-api"),
                        ("attempt", str(attempt + 1)),
                    ],
                    timestamp=int(transaction.timestamp.timestamp() * 1000),
                )

                with self._lock:
                    self._messages_produced += 1
                    self._consecutive_failures = 0

                logger.info(
                    "✅ Transaction %s sent (attempt %s) → Partition: %s, Offset: %s",
                    transaction.transaction_id,
                    attempt + 1,
                    msg.partition(),
                    msg.offset(),
                )
                _, ts_ms = msg.timestamp()
                return TransactionResult(
                    transaction_id=transaction.transaction_id,
                    status="Processing",
                    kafka_partition=msg.partition(),
                    kafka_offset=msg.offset(),
                    timestamp=datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc),
                    attempts=attempt + 1,
                )

            except KafkaProduceError as exc:
                err = exc.error
                code_name = ERROR_CODE_NAMES.get(err.code(), err.name())
                logger.warning(
                    "⚠️ Attempt %s/%s failed for %s: %s",
                    attempt + 1,
                    self.MAX_RETRIES + 1,
                    transaction.transaction_id,
                    err.str(),
                )
                self._track_error(code_name)

                if err.code() not in RETRIABLE_ERROR_CODES or attempt == self.MAX_RETRIES:
                    with self._lock:
                        self._messages_failed += 1
                        self._consecutive_failures += 1
                        self._last_failure = datetime.now(timezone.utc).timestamp()

                    self._send_to_dlq_sync(transaction, err.str(), code_name)
                    return TransactionResult(
                        transaction_id=transaction.transaction_id,
                        status="SentToDLQ",
                        error_message=f"Error: {err.str()} (Code: {code_name})",
                        attempts=attempt + 1,
                    )

                delay_ms = 2**attempt * 1000  # 1s, 2s, 4s
                logger.info("⏳ Retrying in %sms...", delay_ms)
                threading.Event().wait(delay_ms / 1000.0)

            except TimeoutError as exc:
                self._track_error("TimeoutError")
                with self._lock:
                    self._messages_failed += 1
                    self._consecutive_failures += 1
                    self._last_failure = datetime.now(timezone.utc).timestamp()
                self._send_to_dlq_sync(transaction, str(exc), "TimeoutError")
                return TransactionResult(
                    transaction_id=transaction.transaction_id,
                    status="SentToDLQ",
                    error_message=f"Error: {exc}",
                    attempts=attempt + 1,
                )

        return TransactionResult(
            transaction_id=transaction.transaction_id,
            status="Failed",
            error_message="Unexpected: all retries exhausted",
        )

    def _send_to_dlq_sync(
        self, transaction: Transaction, error_message: str, error_code: str
    ) -> None:
        try:
            payload = json.dumps(
                transaction.model_dump(mode="json", by_alias=True), ensure_ascii=False
            )
            self._produce_sync(
                self._dlq_producer,
                topic=self._dlq_topic,
                key=transaction.customer_id,
                value=payload,
                headers=[
                    ("original-topic", self._topic),
                    ("error-timestamp", datetime.now(timezone.utc).isoformat()),
                    ("error-code", error_code),
                    ("error-message", error_message),
                    ("transaction-id", transaction.transaction_id),
                ],
            )
            with self._lock:
                self._messages_sent_to_dlq += 1
            logger.warning(
                "💀 Transaction %s sent to DLQ: %s",
                transaction.transaction_id,
                error_message,
            )
        except Exception as dlq_exc:
            logger.error(
                "❌ DLQ failed for %s. Saving to local file.",
                transaction.transaction_id,
            )
            self._save_to_local_file(transaction, error_message, str(dlq_exc))

    def _save_to_local_file(
        self, transaction: Transaction, original_error: str, dlq_error: str
    ) -> None:
        try:
            os.makedirs(self._fallback_dir, exist_ok=True)
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "transaction": transaction.model_dump(mode="json", by_alias=True),
                "originalError": original_error,
                "dlqError": dlq_error,
            }
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            file_name = os.path.join(
                self._fallback_dir,
                f"failed-tx-{transaction.transaction_id}-{stamp}.json",
            )
            with open(file_name, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, indent=2, ensure_ascii=False) + "\n")
            with self._lock:
                self._messages_saved_to_file += 1
            logger.critical(
                "💾 Transaction %s saved to fallback file: %s",
                transaction.transaction_id,
                file_name,
            )
        except Exception as exc:
            logger.error(
                "FAILED TO SAVE FALLBACK FILE for %s: %s",
                transaction.transaction_id,
                exc,
            )

    def is_circuit_open(self) -> bool:
        with self._lock:
            return (
                self._consecutive_failures >= self.CIRCUIT_BREAKER_THRESHOLD
                and datetime.now(timezone.utc).timestamp() - self._last_failure
                < self.CIRCUIT_BREAKER_TIMEOUT_S
            )

    def _track_error(self, error_code: str) -> None:
        with self._lock:
            self._error_counts[error_code] = self._error_counts.get(error_code, 0) + 1

    def get_metrics(self) -> ProducerMetrics:
        with self._lock:
            total = self._messages_produced + self._messages_failed
            return ProducerMetrics(
                messages_produced=self._messages_produced,
                messages_failed=self._messages_failed,
                messages_sent_to_dlq=self._messages_sent_to_dlq,
                messages_saved_to_file=self._messages_saved_to_file,
                circuit_breaker_open=self.is_circuit_open(),
                consecutive_failures=self._consecutive_failures,
                error_counts=dict(self._error_counts),
                success_rate=(
                    self._messages_produced / total * 100 if total > 0 else 100.0
                ),
            )

    def simulate_failure(
        self, transaction: Transaction, error_code: str
    ) -> TransactionResult:
        logger.warning(
            "🧪 SIMULATED failure for %s: %s",
            transaction.transaction_id,
            error_code,
        )
        with self._lock:
            self._messages_failed += 1
            self._consecutive_failures += 1
            self._last_failure = datetime.now(timezone.utc).timestamp()
        self._track_error(error_code)
        self._send_to_dlq_sync(
            transaction, f"Simulated error: {error_code}", error_code
        )
        return TransactionResult(
            transaction_id=transaction.transaction_id,
            status="SentToDLQ",
            error_message=f"Simulated error: {error_code}",
            attempts=1,
        )

    def reset_circuit_breaker(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._last_failure = 0.0
        logger.info("🔄 Circuit breaker RESET")

    def close(self) -> None:
        self._producer.flush(10.0)
        self._dlq_producer.flush(10.0)
        self._executor.shutdown(wait=False)
        logger.info("Resilient Kafka Producer disposed")


class KafkaProduceError(Exception):
    """Envelope pour un KafkaError de delivery."""

    def __init__(self, error: KafkaError):
        super().__init__(error.str())
        self.error = error
