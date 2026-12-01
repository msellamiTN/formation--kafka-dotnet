import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from confluent_kafka import Message, Producer

from .models import Transaction

logger = logging.getLogger(__name__)


class KafkaProducerService:
    """Équivalent Python de KafkaProducerService (.NET / Confluent.Kafka).

    Basé sur confluent-kafka-python, qui repose sur la même librdkafka que le
    client .NET : les paramètres (acks, idempotence, linger, batch, snappy)
    ont exactement le même comportement.
    """

    def __init__(self, bootstrap_servers: str, topic: str, client_id: str):
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": client_id,
                "acks": "all",
                "enable.idempotence": True,
                "retries": 3,
                "retry.backoff.ms": 1000,
                "linger.ms": 10,
                "batch.size": 16384,
                "compression.type": "snappy",
                "error_cb": self._on_error,
            }
        )
        self._executor = ThreadPoolExecutor(max_workers=4)
        logger.info(
            "Kafka Producer initialized → %s, Topic: %s", bootstrap_servers, topic
        )

    @staticmethod
    def _on_error(err) -> None:
        logger.error("Kafka Error: %s (Code: %s)", err.str(), err.code())

    async def send_transaction(self, transaction: Transaction) -> Message:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor, self._send_sync, transaction
        )

    def _send_sync(self, transaction: Transaction) -> Message:
        done = threading.Event()
        delivered: dict = {}

        def on_delivery(err, msg) -> None:
            delivered["err"] = err
            delivered["msg"] = msg
            done.set()

        payload = transaction.model_dump(mode="json", by_alias=True)
        headers = [
            ("correlation-id", str(uuid4())),
            ("event-type", "transaction.created"),
            ("source", "ebanking-api"),
            ("customer-id", transaction.customer_id),
            ("transaction-type", transaction.type.dotnet_name),
        ]

        self._producer.produce(
            self._topic,
            key=transaction.transaction_id,
            value=json.dumps(payload, ensure_ascii=False),
            headers=headers,
            timestamp=int(transaction.timestamp.timestamp() * 1000),
            on_delivery=on_delivery,
        )
        # flush() attend la livraison et déclenche les callbacks de livraison
        self._producer.flush(10.0)
        if not done.wait(10.0):
            raise TimeoutError("Kafka delivery timeout")
        if delivered["err"] is not None:
            raise RuntimeError(delivered["err"].str())

        msg: Message = delivered["msg"]
        logger.info(
            "✅ Transaction %s → Partition: %s, Offset: %s, Type: %s, Amount: %s %s",
            transaction.transaction_id,
            msg.partition(),
            msg.offset(),
            transaction.type.name,
            transaction.amount,
            transaction.currency,
        )
        return msg

    def close(self) -> None:
        self._producer.flush(10.0)
        self._executor.shutdown(wait=False)
        logger.info("Kafka Producer disposed")
