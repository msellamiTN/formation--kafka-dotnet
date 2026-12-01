import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from confluent_kafka import Producer

from .models import ProduceRecord, ProduceResultDto, ProducerMetrics, Transaction

logger = logging.getLogger(__name__)


def _produce_sync(producer: Producer, **kwargs):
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


class IdempotentProducerService:
    """Producer avec `enable.idempotence=true`.

    Le broker assigne un PID (Producer ID) unique à la première connexion et
    suit les numéros de séquence par partition → les messages retentés sont
    **dédupliqués silencieusement** côté broker.
    """

    def __init__(self, bootstrap_servers: str, topic: str):
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": "ebanking-idempotent-producer",
                # ═══ IDEMPOTENCE ACTIVÉE — le réglage clé de ce lab ═══
                "enable.idempotence": True,
                # Forcés par l'idempotence : acks=all, max.in.flight<=5,
                # retries=infini (2147483647 côté librdkafka)
                "acks": "all",
                "max.in.flight.requests.per.connection": 5,
                "retries": 2147483647,
                # Tuning performance (identique aux autres labs)
                "linger.ms": 10,
                "batch.size": 16384,
                "compression.type": "snappy",
                "retry.backoff.ms": 100,
                "error_cb": self._on_error,
            }
        )
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._lock = threading.Lock()
        self._messages_produced = 0
        self._messages_failed = 0
        self._recent_messages: list[ProduceRecord] = []

        logger.info(
            "Idempotent producer created. enable.idempotence=true, acks=all, max.in.flight=5"
        )

    @staticmethod
    def _on_error(err) -> None:
        logger.error(
            "Idempotent producer error: %s - %s (Fatal=%s)",
            err.code(),
            err.str(),
            err.fatal(),
        )

    async def send(self, tx: Transaction) -> ProduceResultDto:
        try:
            payload = json.dumps(tx.model_dump(mode="json", by_alias=True), ensure_ascii=False)
            msg = await asyncio.get_running_loop().run_in_executor(
                self._executor,
                lambda: _produce_sync(
                    self._producer,
                    topic=self._topic,
                    key=tx.customer_id,
                    value=payload,
                    headers=[
                        ("producer-type", "idempotent"),
                        ("enable-idempotence", "true"),
                        ("source", "ebanking-idempotent-api"),
                    ],
                ),
            )

            with self._lock:
                self._messages_produced += 1
                self._recent_messages.append(
                    ProduceRecord(
                        transaction_id=tx.transaction_id,
                        partition=msg.partition(),
                        offset=msg.offset(),
                        producer_type="idempotent",
                    )
                )

            logger.info(
                "[IDEMPOTENT] %s → P%s:O%s",
                tx.transaction_id,
                msg.partition(),
                msg.offset(),
            )
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Produced",
                producer_type="idempotent (enable.idempotence=true)",
                partition=msg.partition(),
                offset=msg.offset(),
                enable_idempotence=True,
                acks_config="All (forced by idempotence)",
            )
        except Exception as exc:
            with self._lock:
                self._messages_failed += 1
            logger.error("[IDEMPOTENT] Failed %s: %s", tx.transaction_id, exc)
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Failed",
                producer_type="idempotent",
                error_message=str(exc),
                enable_idempotence=True,
            )

    def get_metrics(self) -> ProducerMetrics:
        with self._lock:
            return ProducerMetrics(
                enable_idempotence=True,
                acks_config="All (forced)",
                max_in_flight=5,
                max_retries="int.MaxValue (forced)",
                messages_produced=self._messages_produced,
                messages_failed=self._messages_failed,
                recent_messages=sorted(
                    self._recent_messages, key=lambda m: m.timestamp, reverse=True
                )[:20],
            )

    def close(self) -> None:
        self._producer.flush(10.0)
        self._executor.shutdown(wait=False)


class NonIdempotentProducerService:
    """Producer SANS idempotence — pour comparaison côte à côte.

    Sans idempotence, un retry peut créer un doublon si le broker a écrit le
    message mais que l'ACK s'est perdu avant de revenir au producer.
    """

    def __init__(self, bootstrap_servers: str, topic: str):
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": "ebanking-non-idempotent-producer",
                # ═══ IDEMPOTENCE DÉSACTIVÉE ═══
                "enable.idempotence": False,
                "acks": "1",                    # Leader seulement (pas toutes les ISR)
                "max.in.flight.requests.per.connection": 5,
                "retries": 3,                   # retries limités
                "retry.backoff.ms": 1000,
                "linger.ms": 10,
                "batch.size": 16384,
                "compression.type": "snappy",
                "error_cb": self._on_error,
            }
        )
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._lock = threading.Lock()
        self._messages_produced = 0
        self._messages_failed = 0
        self._recent_messages: list[ProduceRecord] = []

        logger.info(
            "Non-idempotent producer created. enable.idempotence=false, acks=1(leader)"
        )

    @staticmethod
    def _on_error(err) -> None:
        logger.error(
            "Non-idempotent producer error: %s - %s", err.code(), err.str()
        )

    async def send(self, tx: Transaction) -> ProduceResultDto:
        try:
            payload = json.dumps(tx.model_dump(mode="json", by_alias=True), ensure_ascii=False)
            msg = await asyncio.get_running_loop().run_in_executor(
                self._executor,
                lambda: _produce_sync(
                    self._producer,
                    topic=self._topic,
                    key=tx.customer_id,
                    value=payload,
                    headers=[
                        ("producer-type", "non-idempotent"),
                        ("enable-idempotence", "false"),
                        ("source", "ebanking-idempotent-api"),
                    ],
                ),
            )

            with self._lock:
                self._messages_produced += 1
                self._recent_messages.append(
                    ProduceRecord(
                        transaction_id=tx.transaction_id,
                        partition=msg.partition(),
                        offset=msg.offset(),
                        producer_type="non-idempotent",
                    )
                )

            logger.info(
                "[NON-IDEMPOTENT] %s → P%s:O%s",
                tx.transaction_id,
                msg.partition(),
                msg.offset(),
            )
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Produced",
                producer_type="non-idempotent (enable.idempotence=false)",
                partition=msg.partition(),
                offset=msg.offset(),
                enable_idempotence=False,
                acks_config="Leader (not All — weaker guarantee)",
            )
        except Exception as exc:
            with self._lock:
                self._messages_failed += 1
            return ProduceResultDto(
                transaction_id=tx.transaction_id,
                status="Failed",
                producer_type="non-idempotent",
                error_message=str(exc),
                enable_idempotence=False,
            )

    def get_metrics(self) -> ProducerMetrics:
        with self._lock:
            return ProducerMetrics(
                enable_idempotence=False,
                acks_config="Leader",
                max_in_flight=5,
                max_retries="3",
                messages_produced=self._messages_produced,
                messages_failed=self._messages_failed,
                duplicate_risk=(
                    "YES — if a retry occurs after broker wrote but before ACK received"
                ),
                recent_messages=sorted(
                    self._recent_messages, key=lambda m: m.timestamp, reverse=True
                )[:20],
            )

    def close(self) -> None:
        self._producer.flush(10.0)
        self._executor.shutdown(wait=False)
