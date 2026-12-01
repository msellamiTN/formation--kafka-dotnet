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
    REFUND = 5
    INTERNATIONAL = 6


class TransactionStatus(IntEnum):
    PENDING = 0
    PROCESSING = 1
    COMPLETED = 2
    FAILED = 3
    REJECTED = 4


class CamelModel(BaseModel):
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


class TransactionResult(CamelModel):
    transaction_id: str = ""
    status: str = ""
    kafka_partition: int = 0
    kafka_offset: int = 0
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    attempts: int = 0
    error_message: str | None = None


class BatchResilientResponse(CamelModel):
    total_count: int = 0
    success_count: int = 0
    dlq_count: int = 0
    failed_count: int = 0
    transactions: list[TransactionResult] = Field(default_factory=list)


class ProducerMetrics(CamelModel):
    messages_produced: int = 0
    messages_failed: int = 0
    messages_sent_to_dlq: int = 0
    messages_saved_to_file: int = 0
    circuit_breaker_open: bool = False
    consecutive_failures: int = 0
    error_counts: dict[str, int] = Field(default_factory=dict)
    success_rate: float = 100.0
