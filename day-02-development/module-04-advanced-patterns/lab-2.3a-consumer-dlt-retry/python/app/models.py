from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class DltMessageInfo(CamelModel):
    key: str = ""
    original_partition: int = 0
    original_offset: int = 0
    error_reason: str = ""
    attempts: int = 0
    failed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConsumerStats(CamelModel):
    messages_processed: int = 0
    messages_retried: int = 0
    messages_sent_to_dlt: int = 0
    processing_errors: int = 0
    partitions_assigned: list[str] = Field(default_factory=list)
    rebalance_count: int = 0
    last_rebalance_time: str = "N/A"
