import json
import logging

from .models import Transaction, TransactionV2

logger = logging.getLogger(__name__)


class TransactionJsonSerializer:
    """Serializer JSON typé pour les objets Transaction.

    Valide la transaction AVANT de sérialiser : les données invalides sont
    rejetées côté producer (jamais envoyées à Kafka), plutôt que de faire
    échouer le consumer — équivalent de `ISerializer<Transaction>` en .NET.
    """

    @staticmethod
    def validate(tx: Transaction) -> None:
        if not tx.transaction_id or not tx.transaction_id.strip():
            raise ValueError("TransactionId is required")
        if not tx.customer_id or not tx.customer_id.strip():
            raise ValueError("CustomerId is required")
        if tx.amount <= 0:
            raise ValueError(f"Amount must be > 0 (got {tx.amount})")
        if not tx.currency or len(tx.currency) != 3:
            raise ValueError(
                f"Currency must be a 3-letter ISO code (got '{tx.currency}')"
            )
        if not tx.from_account or not tx.from_account.strip():
            raise ValueError("FromAccount is required")
        if not tx.to_account or not tx.to_account.strip():
            raise ValueError("ToAccount is required")

    @staticmethod
    def serialize(tx: Transaction) -> bytes:
        if tx is None:
            raise ValueError("data cannot be None")

        TransactionJsonSerializer.validate(tx)
        payload = json.dumps(
            tx.model_dump(mode="json", by_alias=True), ensure_ascii=False
        ).encode("utf-8")

        logger.info(
            "[SERIALIZER] ✅ Transaction %s serialized (%s bytes)",
            tx.transaction_id,
            len(payload),
        )
        return payload


class TransactionJsonDeserializer:
    """Deserializer v1 — lit UNIQUEMENT les champs v1.

    Démontre la compatibilité BACKWARD : un message v2 (avec riskScore /
    sourceChannel) est lu sans erreur — les champs extra sont ignorés par
    le schéma v1.
    """

    @staticmethod
    def deserialize(raw: bytes) -> Transaction:
        data = json.loads(raw.decode("utf-8"))
        return Transaction.model_validate(data)


class TransactionV2JsonDeserializer:
    """Deserializer v2 — comprend les champs v2 optionnels.

    Démontre la compatibilité FORWARD : un message v1 est lu avec
    riskScore/sourceChannel = None.
    """

    @staticmethod
    def deserialize(raw: bytes) -> TransactionV2:
        data = json.loads(raw.decode("utf-8"))
        return TransactionV2.model_validate(data)
