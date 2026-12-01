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


class AuditRecord(CamelModel):
    audit_id: str = Field(default_factory=lambda: str(uuid4()))
    transaction_id: str = ""
    customer_id: str = ""
    amount: float = 0.0
    currency: str = "EUR"
    type: int = 0
    from_account: str = ""
    to_account: str = ""
    transaction_timestamp: datetime | None = None
    audit_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "Recorded"  # Recorded | Failed | DLQ
    kafka_partition: int = 0
    kafka_offset: int = 0
    consumer_group_id: str = ""
    processing_attempts: int = 1
    error_details: str | None = None


class DlqMessage(CamelModel):
    transaction_id: str = ""
    original_message: str = ""
    error_reason: str = ""
    attempts: int = 0
    original_partition: int = 0
    original_offset: int = 0
    failed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AuditMetrics(CamelModel):
    messages_consumed: int = 0
    audit_records_created: int = 0
    duplicates_skipped: int = 0
    processing_errors: int = 0
    messages_sent_to_dlq: int = 0
    manual_commits: int = 0
    consumer_status: str = "Starting"
    group_id: str = ""
    committed_offsets: dict[int, int] = Field(default_factory=dict)
    started_at: datetime | None = None
    last_commit_at: datetime | None = None
    last_message_at: datetime | None = None
