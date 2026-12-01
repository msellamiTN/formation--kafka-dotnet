import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Producer

from .models import (
    ProducedMessageInfo,
    ProduceResultDto,
    SerializationMetrics,
    Transaction,
    TransactionV2,
)
from .serializers import TransactionJsonSerializer

logger = logging.getLogger(__name__)


class SerializationProducerService:
    """Producer Kafka démontrant la sérialisation typée avec validation.

    - v1 : `TransactionJsonSerializer` valide AVANT l'envoi → rejets côté producer
    - v2 : sérialisation brute (JsonSerializer) avec champs optionnels extra —
      headers `schema-version` permettant au consumer de s'adapter
    """

    def __init__(self, bootstrap_servers: str, topic: str):
        self._topic = topic

        producer_config = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": "ebanking-serialization-producer",
            "acks": "all",
            "retries": 3,
            "retry.backoff.ms": 1000,
            "error_cb": self._on_error,
        }
        self._typed_producer = Producer(producer_config)
        self._raw_producer = Producer(producer_config)
        self._executor = ThreadPoolExecutor(max_workers=4)

        self._lock = threading.Lock()
        self._v1_produced = 0
        self._v2_produced = 0
        self._validation_errors = 0
        self._serialization_errors = 0
        self._recent_messages: list[ProducedMessageInfo] = []

    @staticmethod
    def _on_error(err) -> None:
        logger.error("Producer error: %s - %s", err.code(), err.str())

    def _produce_sync(self, producer: Producer, **kwargs):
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
            raise RuntimeError(delivered["err"].str())
        return delivered["msg"]

    async def send_transaction_v1(self, tx: Transaction) -> ProduceResultDto:
        """v1 : le serializer typé valide AVANT d'envoyer (rejet = HTTP 400)."""
        try:
            serialized = await asyncio.get_running_loop().run_in_executor(
                self._executor, TransactionJsonSerializer.serialize, tx
            )
            msg = await asyncio.get_running_loop().run_in_executor(
                self._executor,
                lambda: self._produce_sync(
                    self._typed_producer,
                    topic=self._topic,
                    key=tx.customer_id,
                    value=serialized,
                    headers=[
                        ("schema-version", "1"),
                        ("serializer", "TransactionJsonSerializer"),
                        ("source", "ebanking-serialization-api"),
                    ],
                ),
            )

            with self._lock:
                self._v1_produced += 1
                self._recent_messages.append(
                    ProducedMessageInfo(
                        transaction_id=tx.transaction_id,
                        schema_version=1,
                        partition=msg.partition(),
                        offset=msg.offset(),
                    )
                )

            logger.info(
                "v1 Transaction %s → P%s:O%s (typed serializer, validated)",
                tx.transaction_id,
                msg.partition(),
                msg.offset(),
            )
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Produced",
                schema_version=1,
                partition=msg.partition(),
                offset=msg.offset(),
                serializer_used="TransactionJsonSerializer (validated)",
            )

        except ValueError as exc:
            # Erreur de validation du serializer — message NON envoyé à Kafka
            with self._lock:
                self._validation_errors += 1
            logger.warning(
                "Validation rejected %s: %s", tx.transaction_id, exc
            )
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="RejectedByValidation",
                error_message=str(exc),
                schema_version=1,
                serializer_used="TransactionJsonSerializer (validated)",
            )
        except Exception as exc:
            with self._lock:
                self._serialization_errors += 1
            logger.error("Produce failed for %s", tx.transaction_id, exc_info=True)
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Failed",
                error_message=str(exc),
                schema_version=1,
            )

    async def send_transaction_v2(self, tx: TransactionV2) -> ProduceResultDto:
        """v2 : raw producer + champs optionnels (démo d'évolution de schéma)."""
        try:
            if not tx.transaction_id or not tx.transaction_id.strip():
                raise ValueError("TransactionId is required")
            if tx.amount <= 0:
                raise ValueError(f"Amount must be > 0 (got {tx.amount})")
            if tx.risk_score is not None and not (0 <= tx.risk_score <= 1):
                raise ValueError(
                    f"RiskScore must be between 0 and 1 (got {tx.risk_score})"
                )

            import json

            payload = json.dumps(
                tx.model_dump(mode="json", by_alias=True), ensure_ascii=False
            )
            msg = await asyncio.get_running_loop().run_in_executor(
                self._executor,
                lambda: self._produce_sync(
                    self._raw_producer,
                    topic=self._topic,
                    key=tx.customer_id,
                    value=payload,
                    headers=[
                        ("schema-version", "2"),
                        ("serializer", "JsonSerializer (v2)"),
                        ("source", "ebanking-serialization-api"),
                    ],
                ),
            )

            with self._lock:
                self._v2_produced += 1
                self._recent_messages.append(
                    ProducedMessageInfo(
                        transaction_id=tx.transaction_id,
                        schema_version=2,
                        partition=msg.partition(),
                        offset=msg.offset(),
                        has_risk_score=tx.risk_score is not None,
                    )
                )

            logger.info(
                "v2 Transaction %s → P%s:O%s (riskScore=%s)",
                tx.transaction_id,
                msg.partition(),
                msg.offset(),
                tx.risk_score,
            )
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Produced",
                schema_version=2,
                partition=msg.partition(),
                offset=msg.offset(),
                serializer_used="JsonSerializer (v2 with riskScore)",
            )

        except ValueError as exc:
            with self._lock:
                self._validation_errors += 1
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="RejectedByValidation",
                error_message=str(exc),
                schema_version=2,
            )
        except Exception as exc:
            with self._lock:
                self._serialization_errors += 1
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Failed",
                error_message=str(exc),
                schema_version=2,
            )

    def get_metrics(self) -> SerializationMetrics:
        with self._lock:
            return SerializationMetrics(
                v1_messages_produced=self._v1_produced,
                v2_messages_produced=self._v2_produced,
                validation_errors=self._validation_errors,
                serialization_errors=self._serialization_errors,
                recent_messages=sorted(
                    self._recent_messages, key=lambda m: m.timestamp, reverse=True
                )[:20],
            )

    def close(self) -> None:
        self._typed_producer.flush(10.0)
        self._raw_producer.flush(10.0)
        self._executor.shutdown(wait=False)
