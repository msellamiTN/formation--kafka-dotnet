from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Transaction(CamelModel):
    """Message JSON consommé depuis banking.transactions."""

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


class CustomerBalance(CamelModel):
    customer_id: str = ""
    balance: float = 0.0
    transaction_count: int = 0
    last_updated: datetime | None = None
    last_transaction_id: str = ""


class RebalancingEvent(CamelModel):
    event_type: str = ""
    partitions: list[int] = Field(default_factory=list)
    details: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConsumerGroupMetrics(CamelModel):
    consumer_id: str = ""
    group_id: str = ""
    status: str = "Starting"
    assigned_partitions: list[int] = Field(default_factory=list)
    messages_consumed: int = 0
    balance_updates: int = 0
    processing_errors: int = 0
    partition_offsets: dict[int, int] = Field(default_factory=dict)
    rebalancing_history: list[RebalancingEvent] = Field(default_factory=list)
    started_at: datetime | None = None
    last_message_at: datetime | None = None
