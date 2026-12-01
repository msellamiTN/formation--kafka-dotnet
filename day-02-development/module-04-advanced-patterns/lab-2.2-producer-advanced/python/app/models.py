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


class BatchRequest(CamelModel):
    customer_id: str = "CUST-BATCH-001"
    count: int = Field(default=10, ge=1, le=500)


class ProduceResultDto(CamelModel):
    transaction_id: str = ""
    status: str = ""
    producer_type: str = ""
    partition: int = 0
    offset: int = 0
    enable_idempotence: bool = False
    acks_config: str = ""
    error_message: str | None = None


class ProduceRecord(CamelModel):
    transaction_id: str = ""
    partition: int = 0
    offset: int = 0
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    producer_type: str = ""


class ProducerMetrics(CamelModel):
    enable_idempotence: bool = False
    acks_config: str = ""
    max_in_flight: int = 0
    max_retries: str = ""
    messages_produced: int = 0
    messages_failed: int = 0
    duplicate_risk: str | None = None
    recent_messages: list[ProduceRecord] = Field(default_factory=list)
