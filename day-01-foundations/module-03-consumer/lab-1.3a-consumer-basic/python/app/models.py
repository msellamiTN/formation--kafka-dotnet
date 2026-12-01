from datetime import datetime, timezone
from enum import IntEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class TransactionType(IntEnum):
    TRANSFER = 1
    PAYMENT = 2
    DEPOSIT = 3
    WITHDRAWAL = 4
    CARD_PAYMENT = 5
    INTERNATIONAL_TRANSFER = 6
    BILL_PAYMENT = 7


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Transaction(CamelModel):
    """Message JSON consommé depuis banking.transactions (produit par les labs producer)."""

    transaction_id: str = Field(default_factory=lambda: str(uuid4()))
    from_account: str = ""
    to_account: str = ""
    amount: float = 0.0
    currency: str = "EUR"
    type: int = 1
    description: str | None = None
    customer_id: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    risk_score: int = 0
    status: int = 1


class FraudAlert(CamelModel):
    transaction_id: str = ""
    customer_id: str = ""
    amount: float = 0.0
    currency: str = "EUR"
    type: str = ""
    risk_score: int = 0
    risk_level: str = ""
    reason: str = ""
    kafka_partition: int = 0
    kafka_offset: int = 0
    detected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConsumerMetrics(CamelModel):
    messages_consumed: int = 0
    fraud_alerts_generated: int = 0
    processing_errors: int = 0
    average_risk_score: float = 0.0
    consumer_group_id: str = ""
    consumer_status: str = "Starting"
    partition_offsets: dict[int, int] = Field(default_factory=dict)
    started_at: datetime | None = None
    last_message_at: datetime | None = None
