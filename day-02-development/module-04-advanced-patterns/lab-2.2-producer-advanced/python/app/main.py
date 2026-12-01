import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .kafka_service import IdempotentProducerService, NonIdempotentProducerService
from .models import BatchRequest, Transaction

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-idempotent-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")

idempotent_service: IdempotentProducerService | None = None
non_idempotent_service: NonIdempotentProducerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global idempotent_service, non_idempotent_service
    idempotent_service = IdempotentProducerService(KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC)
    non_idempotent_service = NonIdempotentProducerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC
    )
    logger.info("=" * 40)
    logger.info("  E-Banking Idempotent Producer API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s → %s", KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC)
    logger.info("=" * 40)
    yield
    idempotent_service.close()
    non_idempotent_service.close()


app = FastAPI(
    title="E-Banking Idempotent Producer API",
    version="v1",
    description=(
        "Comparaison côte à côte : producer idempotent (PID + séquence, "
        "déduplication broker) vs non-idempotent (risque de doublon au retry)."
    ),
    lifespan=lifespan,
)


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


def _idem() -> IdempotentProducerService:
    assert idempotent_service is not None
    return idempotent_service


def _noid() -> NonIdempotentProducerService:
    assert non_idempotent_service is not None
    return non_idempotent_service


@app.post("/api/transactions/idempotent", tags=["Transactions"])
async def send_idempotent(tx: Transaction):
    """Envoyer via le producer IDEMPOTENT (dedup PID + séquence)."""
    if not tx.transaction_id or not tx.transaction_id.strip():
        tx.transaction_id = f"TX-IDEM-{uuid4().hex[:8]}"
    tx.timestamp = datetime.now(timezone.utc)
    result = await _idem().send(tx)
    code = 200 if result.status == "Produced" else 500
    return JSONResponse(status_code=code, content=_enc(result))


@app.post("/api/transactions/non-idempotent", tags=["Transactions"])
async def send_non_idempotent(tx: Transaction):
    """Envoyer via le producer NON-IDEMPOTENT (doublon possible au retry)."""
    if not tx.transaction_id or not tx.transaction_id.strip():
        tx.transaction_id = f"TX-NOID-{uuid4().hex[:8]}"
    tx.timestamp = datetime.now(timezone.utc)
    result = await _noid().send(tx)
    code = 200 if result.status == "Produced" else 500
    return JSONResponse(status_code=code, content=_enc(result))


@app.post("/api/transactions/batch", tags=["Transactions"])
async def send_batch(request: BatchRequest):
    """Envoyer N transactions via LES DEUX producers pour comparer."""
    count = min(request.count, 100)
    idem_results = []
    noid_results = []

    for i in range(1, count + 1):
        base = {
            "customerId": request.customer_id,
            "fromAccount": "FR7630001000123456789",
            "toAccount": "FR7630001000987654321",
            "amount": 100 + i * 10,
            "currency": "EUR",
            "type": 1,
        }

        ts = datetime.now(timezone.utc).isoformat()
        idem_tx = Transaction.model_validate(
            {**base, "transactionId": f"TX-BATCH-IDEM-{i:03d}", "timestamp": ts}
        )
        idem_results.append(await _idem().send(idem_tx))

        noid_tx = Transaction.model_validate(
            {**base, "transactionId": f"TX-BATCH-NOID-{i:03d}", "timestamp": ts}
        )
        noid_results.append(await _noid().send(noid_tx))

    return {
        "batchSize": count,
        "idempotent": {
            "produced": sum(1 for r in idem_results if r.status == "Produced"),
            "failed": sum(1 for r in idem_results if r.status == "Failed"),
            "config": "enable.idempotence=true, acks=all",
            "duplicateRisk": "NONE — PID + sequence numbers prevent duplicates",
            "results": _enc(idem_results),
        },
        "nonIdempotent": {
            "produced": sum(1 for r in noid_results if r.status == "Produced"),
            "failed": sum(1 for r in noid_results if r.status == "Failed"),
            "config": "enable.idempotence=false, acks=1(leader)",
            "duplicateRisk": "YES — retries after lost ACK create duplicates",
            "results": _enc(noid_results),
        },
    }


@app.get("/api/transactions/metrics", tags=["Monitoring"])
async def get_metrics():
    """Métriques des deux producers (compteurs, config, derniers messages)."""
    return {
        "idempotentProducer": _enc(_idem().get_metrics()),
        "nonIdempotentProducer": _enc(_noid().get_metrics()),
    }


@app.get("/api/transactions/compare", tags=["Monitoring"])
async def compare():
    """Comparaison côte à côte des configurations des deux producers."""
    return {
        "comparison": [
            {"setting": "enable.idempotence", "idempotent": "true", "nonIdempotent": "false", "impact": "PID + sequence numbers for deduplication"},
            {"setting": "acks", "idempotent": "all (forced)", "nonIdempotent": "1 (leader)", "impact": "All ISR replicas must ACK vs only leader"},
            {"setting": "max.in.flight", "idempotent": "5 (max with idempotence)", "nonIdempotent": "5", "impact": "Limits in-flight requests for ordering"},
            {"setting": "retries", "idempotent": "int.MaxValue (forced)", "nonIdempotent": "3", "impact": "Infinite retries vs limited"},
            {"setting": "Duplicate risk", "idempotent": "NONE", "nonIdempotent": "YES on retry", "impact": "Critical for banking transactions"},
            {"setting": "Performance overhead", "idempotent": "~negligible", "nonIdempotent": "baseline", "impact": "No reason NOT to enable idempotence"},
        ],
        "recommendation": (
            "ALWAYS enable enable.idempotence=true in production. "
            "The overhead is negligible and it prevents duplicates."
        ),
    }


@app.get("/health", tags=["Monitoring"])
async def get_health():
    # Miroir de `app.MapGet("/health", ...)` dans Program.cs (.NET)
    return {
        "status": "healthy",
        "service": "ebanking-idempotent-producer-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
