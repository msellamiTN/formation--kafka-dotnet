import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from confluent_kafka import Message, Producer

from .models import Transaction

logger = logging.getLogger(__name__)


class KeyedKafkaProducerService:
    """Producer dont la clé de message est le `customerId`.

    Le partitionneur Kafka hash la clé → toutes les transactions d'un client
    aboutissent sur la MÊME partition, ce qui garantit l'ordre par client.
    Les stats locales exposent la distribution résultante par partition.
    """

    def __init__(self, bootstrap_servers: str, topic: str, client_id: str):
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": client_id,
                "acks": "1",  # Leader — stabilité Sandbox (comme la version .NET)
                "enable.idempotence": False,
                "retries": 3,
                "retry.backoff.ms": 1000,
                "linger.ms": 10,
                "batch.size": 16384,
                "compression.type": "snappy",
                "error_cb": self._on_error,
            }
        )
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._lock = threading.Lock()
        self._partition_stats: dict[int, int] = {}
        self._customer_partition_map: dict[str, int] = {}
        logger.info(
            "Keyed Kafka Producer initialized → %s, Topic: %s",
            bootstrap_servers,
            topic,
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
            ("partition-key", transaction.customer_id),
        ]

        # La clé (customerId) détermine la partition
        self._producer.produce(
            self._topic,
            key=transaction.customer_id,
            value=json.dumps(payload, ensure_ascii=False),
            headers=headers,
            timestamp=int(transaction.timestamp.timestamp() * 1000),
            on_delivery=on_delivery,
        )
        self._producer.flush(10.0)
        if not done.wait(10.0):
            raise TimeoutError("Kafka delivery timeout")
        if delivered["err"] is not None:
            raise RuntimeError(delivered["err"].str())

        msg: Message = delivered["msg"]
        partition = msg.partition()
        with self._lock:
            self._partition_stats[partition] = self._partition_stats.get(partition, 0) + 1
            self._customer_partition_map[transaction.customer_id] = partition

        logger.info(
            "✅ Produced → Key: %s, Partition: %s, Offset: %s",
            transaction.customer_id,
            partition,
            msg.offset(),
        )
        return msg

    def get_partition_stats(self) -> dict[int, int]:
        with self._lock:
            return dict(self._partition_stats)

    def get_customer_partition_map(self) -> dict[str, int]:
        with self._lock:
            return dict(self._customer_partition_map)

    def close(self) -> None:
        self._producer.flush(10.0)
        self._executor.shutdown(wait=False)
        logger.info("Keyed Kafka Producer disposed")
