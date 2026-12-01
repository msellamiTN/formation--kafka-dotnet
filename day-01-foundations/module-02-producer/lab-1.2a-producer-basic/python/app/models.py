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

    @property
    def dotnet_name(self) -> str:
        # Équivalent de `Type.ToString()` en .NET : "Transfer", "CardPayment", …
        return self.name.title().replace("_", "")


class TransactionStatus(IntEnum):
    PENDING = 1
    PROCESSING = 2
    COMPLETED = 3
    FAILED = 4
    REJECTED = 5


class CamelModel(BaseModel):
    """Sérialisation camelCase pour correspondre au JSON produit par l'API .NET."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Transaction(CamelModel):
    transaction_id: str = Field(default_factory=lambda: str(uuid4()))
    from_account: str = Field(min_length=10, max_length=20)
    to_account: str = Field(min_length=10, max_length=20)
    amount: float = Field(ge=0.01, le=1_000_000)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    type: TransactionType
    description: str | None = Field(default=None, max_length=500)
    customer_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    risk_score: int = Field(default=0, ge=0, le=100)
    status: TransactionStatus = TransactionStatus.PENDING


class TransactionResponse(CamelModel):
    transaction_id: str = ""
    status: str = ""
    kafka_partition: int = 0
    kafka_offset: int = 0
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BatchResponse(CamelModel):
    processed_count: int = 0
    transactions: list[TransactionResponse] = Field(default_factory=list)
