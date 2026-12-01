from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Transaction(CamelModel):
    transaction_id: str = ""
    customer_id: str = ""
    from_account: str = ""
    to_account: str = ""
    amount: float = 0.0
    currency: str = "EUR"
    type: int = 1
    description: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TransactionRequest(CamelModel):
    transactions: list[Transaction] = Field(default_factory=list)


class TransactionResult(CamelModel):
    transaction_id: str = ""
    status: str = ""
    transactional_id: str = ""
    partition: int = 0
    offset: int = 0
    timestamp: datetime | None = None
    error_message: str | None = None


class TransactionalMetrics(CamelModel):
    transactional_id: str = ""
    transactions_produced: int = 0
    transactions_committed: int = 0
    transactions_aborted: int = 0
    active_transactions: int = 0
    producer_state: str = "Ready"
    last_transaction_at: datetime | None = None
    recent_transactions: list[TransactionResult] = Field(default_factory=list)
