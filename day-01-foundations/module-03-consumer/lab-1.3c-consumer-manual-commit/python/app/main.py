import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .kafka_service import AuditConsumerService
from .models import AuditMetrics, AuditRecord

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-audit-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "audit-compliance-service")
KAFKA_DLQ_TOPIC = os.getenv("KAFKA_DLQ_TOPIC", "banking.transactions.audit-dlq")

consumer_service: AuditConsumerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_service
    consumer_service = AuditConsumerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_GROUP_ID, KAFKA_TOPIC, KAFKA_DLQ_TOPIC
    )
    consumer_service.start()
    logger.info("=" * 40)
    logger.info("  E-Banking Audit & Compliance API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Topic      : %s | Group: %s", KAFKA_TOPIC, KAFKA_GROUP_ID)
    logger.info("  Commit     : MANUEL (batch 10 + revoke + shutdown)")
    logger.info("=" * 40)
    yield
    consumer_service.stop()


app = FastAPI(
    title="E-Banking Audit & Compliance API",
    version="v1",
    description=(
        "Consumer `audit-compliance-service` à **commit manuel** : journal d'audit "
        "idempotent, commits par batch de 10 + avant révocation + au shutdown, "
        "DLQ avec headers de diagnostic."
    ),
    lifespan=lifespan,
)


def _consumer() -> AuditConsumerService:
    assert consumer_service is not None
    return consumer_service


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


@app.get("/api/audit/log", tags=["Audit"])
async def get_audit_log():
    """Journal d'audit complet (toutes les transactions enregistrées)."""
    records = _consumer().get_audit_log()
    return {"count": len(records), "records": _enc(records)}


@app.get("/api/audit/log/{transaction_id}", response_model=AuditRecord, tags=["Audit"])
async def get_audit_record(transaction_id: str):
    """Rechercher un enregistrement d'audit par transactionId."""
    record = _consumer().get_audit_record(transaction_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Transaction {transaction_id} not found in audit log",
        )
    return record


@app.get("/api/audit/dlq", tags=["Audit"])
async def get_dlq_messages():
    """Messages envoyés en Dead Letter Queue (transactions en échec)."""
    messages = _consumer().get_dlq_messages()
    return {"count": len(messages), "messages": _enc(messages)}


@app.get("/api/audit/metrics", response_model=AuditMetrics, tags=["Monitoring"])
async def get_metrics():
    """Métriques : commits manuels, doublons évités, DLQ, offsets commités."""
    return _consumer().get_metrics()


@app.get("/api/audit/health", tags=["Monitoring"])
async def get_health():
    """Health check incluant le nombre de commits manuels."""
    metrics = _consumer().get_metrics()
    is_healthy = metrics.consumer_status in ("Consuming", "Running")
    # TimeSpan .NET → "HH:MM:SS.fffffff" (miroir de DateTime.UtcNow - StartedAt)
    delta = (
        datetime.now(timezone.utc) - metrics.started_at
        if metrics.started_at
        else None
    )
    uptime = (
        f"{int(delta.total_seconds() // 3600):02d}:"
        f"{int(delta.total_seconds() % 3600 // 60):02d}:"
        f"{int(delta.total_seconds() % 60):02d}.{delta.microseconds:06d}0"
        if delta
        else "00:00:00.0000000"
    )
    status = {
        "status": "Healthy" if is_healthy else "Degraded",
        "service": "E-Banking Audit & Compliance API",
        "consumerStatus": metrics.consumer_status,
        "messagesProcessed": metrics.messages_consumed,
        "auditRecords": metrics.audit_records_created,
        "manualCommits": metrics.manual_commits,
        "duplicatesSkipped": metrics.duplicates_skipped,
        "dlqMessages": metrics.messages_sent_to_dlq,
        "lastCommitAt": metrics.last_commit_at,
        "uptime": uptime,
    }
    return JSONResponse(status_code=200 if is_healthy else 503, content=_enc(status))
