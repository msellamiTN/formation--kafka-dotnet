from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Transaction(CamelModel):
    """Schéma v1 — les champs communs à toutes les versions."""

    transaction_id: str = ""
    customer_id: str = ""
    from_account: str = ""
    to_account: str = ""
    amount: float = 0.0
    currency: str = "EUR"
    type: int = 1
    description: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TransactionV2(Transaction):
    """Schéma v2 — évolution du schéma v1 (ajout de champs optionnels).

    BACKWARD : un consumer v1 lit un message v2 en ignorant les champs extra.
    FORWARD : un consumer v2 lit un message v1 (riskScore/sourceChannel = null).
    """

    risk_score: float | None = None
    source_channel: str | None = None


class ProduceResultDto(CamelModel):
    transaction_id: str = ""
    status: str = ""
    schema_version: int = 0
    partition: int = 0
    offset: int = 0
    error_message: str | None = None
    serializer_used: str | None = None


class ProducedMessageInfo(CamelModel):
    transaction_id: str = ""
    schema_version: int = 0
    partition: int = 0
    offset: int = 0
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    has_risk_score: bool = False


class SerializationMetrics(CamelModel):
    v1_messages_produced: int = 0
    v2_messages_produced: int = 0
    validation_errors: int = 0
    serialization_errors: int = 0
    recent_messages: list[ProducedMessageInfo] = Field(default_factory=list)


class RegisterSchemaRequest(BaseModel):
    version: str = "v1"


class RegisterCustomSchemaRequest(CamelModel):
    schema_json: str = ""
    version: str | None = None
