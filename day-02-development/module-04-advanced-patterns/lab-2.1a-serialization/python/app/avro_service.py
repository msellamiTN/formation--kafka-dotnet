import logging
import threading

from confluent_kafka import Producer
from confluent_kafka.schema_registry import SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroDeserializer, AvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext

from .models import Transaction
from .serializers import TransactionJsonSerializer

logger = logging.getLogger(__name__)

TRANSACTION_AVRO_SCHEMA = """{
  "type": "record",
  "name": "Transaction",
  "namespace": "ebanking",
  "doc": "Transaction E-Banking — schéma Avro v1 (TP M2i : gestion des schémas)",
  "fields": [
    {"name": "transactionId", "type": "string"},
    {"name": "customerId", "type": "string"},
    {"name": "fromAccount", "type": "string"},
    {"name": "toAccount", "type": "string"},
    {"name": "amount", "type": "double"},
    {"name": "currency", "type": "string", "default": "EUR"},
    {"name": "type", "type": "int"},
    {"name": "description", "type": ["null", "string"], "default": null},
    {"name": "timestamp", "type": "string"}
  ]
}"""


class AvroSerializationService:
    """Pipeline Avro réel — équivalent de `AvroSerializer<Transaction>` (.NET)
    / `KafkaAvroSerializer` (Java) via `confluent_kafka.schema_registry.avro`.

    Format wire Confluent : [magic byte 0x00][schema id — 4B big-endian][payload Avro binaire].
    Le schéma est auto-enregistré sous le sujet `{topic}-value` à la 1re sérialisation.
    """

    def __init__(self, bootstrap_servers: str, registry_url: str, topic: str):
        self._topic = topic
        # Apicurio expose l'API compatible Confluent sous /apis/ccompat/v7 —
        # SchemaRegistryClient appelle /subjects etc. à la racine de l'URL donnée.
        if "/apis/ccompat" not in registry_url:
            registry_url = registry_url.rstrip("/") + "/apis/ccompat/v7"
        registry_client = SchemaRegistryClient({"url": registry_url})
        self._ctx = SerializationContext(topic, MessageField.VALUE)

        self._serializer = AvroSerializer(
            registry_client,
            TRANSACTION_AVRO_SCHEMA,
            lambda tx, ctx: tx.model_dump(mode="json", by_alias=True)
            if isinstance(tx, Transaction)
            else tx,
        )
        self._deserializer = AvroDeserializer(registry_client, TRANSACTION_AVRO_SCHEMA)

        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": "ebanking-avro-producer",
                "acks": "all",
                "enable.idempotence": True,
                "error_cb": self._on_error,
            }
        )

    @staticmethod
    def _on_error(err) -> None:
        logger.error("Avro producer error: %s - %s", err.code(), err.str())

    def _wire_info(self, raw: bytes) -> dict:
        """Anatomie du frame Confluent — le cœur pédagogique du TP."""
        return {
            "magicByte": f"0x{raw[0]:02x}",
            "schemaId": int.from_bytes(raw[1:5], "big"),
            "headerHex": " ".join(f"{b:02x}" for b in raw[:5]),
            "avroPayloadBytes": len(raw) - 5,
        }

    def serialize(self, tx: Transaction) -> bytes:
        return self._serializer(tx, self._ctx)

    def deserialize(self, raw: bytes) -> dict:
        return self._deserializer(raw, self._ctx)

    def roundtrip(self, tx: Transaction) -> dict:
        """Sérialise puis désérialise en mémoire — démontre le format wire."""
        json_bytes = len(TransactionJsonSerializer.serialize(tx))
        raw = self.serialize(tx)
        decoded = self.deserialize(raw)
        return {
            "original": tx.model_dump(mode="json", by_alias=True),
            "decoded": decoded,
            "jsonBytes": json_bytes,
            "avroBytes": len(raw),
            "compressionRatio": f"{(1 - len(raw) / json_bytes) * 100:.0f}%",
            "wireFormat": self._wire_info(raw),
        }

    def produce(self, tx: Transaction) -> dict:
        raw = self.serialize(tx)
        done = threading.Event()
        delivered: dict = {}

        def on_delivery(err, msg) -> None:
            delivered["error"] = err
            delivered["msg"] = msg
            done.set()

        self._producer.produce(
            self._topic,
            key=tx.transaction_id,
            value=raw,
            headers={"serialization": "avro"},
            on_delivery=on_delivery,
        )
        self._producer.flush(timeout=10)
        if not done.wait(10):
            raise TimeoutError("Avro produce timeout")
        err, msg = delivered["error"], delivered["msg"]
        if err is not None:
            raise RuntimeError(str(err))

        logger.info(
            "[AVRO] ✅ Transaction %s → %s [%d] offset=%d (%d bytes, schemaId=%d)",
            tx.transaction_id,
            msg.topic(),
            msg.partition(),
            msg.offset(),
            len(raw),
            self._wire_info(raw)["schemaId"],
        )
        return {
            "partition": msg.partition(),
            "offset": msg.offset(),
            "avroBytes": len(raw),
            "schemaId": self._wire_info(raw)["schemaId"],
        }

    def close(self) -> None:
        self._producer.flush(timeout=5)
