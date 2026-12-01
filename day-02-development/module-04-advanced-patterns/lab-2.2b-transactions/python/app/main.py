import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .kafka_service import TransactionalProducerService
from .models import Transaction, TransactionRequest

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-transactional-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_TRANSACTIONAL_ID = os.getenv("KAFKA_TRANSACTIONAL_ID", "ebanking-payment-producer")

producer_service: TransactionalProducerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global producer_service
    producer_service = TransactionalProducerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC, KAFKA_TRANSACTIONAL_ID
    )
    logger.info("=" * 40)
    logger.info("  E-Banking Transactional Producer API (Python)")
    logger.info("  Swagger UI      : http://localhost:8080/docs")
    logger.info("  Kafka           : %s → %s", KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC)
    logger.info("  transactional.id: %s", KAFKA_TRANSACTIONAL_ID)
    logger.info("=" * 40)
    yield
    producer_service.close()


app = FastAPI(
    title="E-Banking Transactional Producer API",
    version="v1",
    description=(
        "Producer Kafka transactionnel — exactly-once : chaque envoi s'exécute "
        "dans une transaction atomique begin → produce → commit/abort."
    ),
    lifespan=lifespan,
)


def _producer() -> TransactionalProducerService:
    assert producer_service is not None
    return producer_service


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


@app.post("/api/transactions/single", tags=["Transactions"])
async def send_single(transaction: Transaction):
    """Envoyer une transaction unique en exactly-once."""
    if not transaction.transaction_id or not transaction.transaction_id.strip():
        transaction.transaction_id = f"TX-EOS-{uuid4().hex[:8]}"
    transaction.timestamp = datetime.now(timezone.utc)
    result = await _producer().send_single(transaction)
    code = 200 if result.status == "Produced" else 500
    return JSONResponse(status_code=code, content=_enc(result))


@app.post("/api/transactions/batch", tags=["Transactions"])
async def send_batch(request: TransactionRequest):
    """Batch atomique : tout est commité ou tout est avorté."""
    if not request.transactions:
        return JSONResponse(status_code=400, content={"error": "No transactions provided"})

    for tx in request.transactions:
        if not tx.transaction_id or not tx.transaction_id.strip():
            tx.transaction_id = f"TX-EOS-{uuid4().hex[:8]}"
        tx.timestamp = datetime.now(timezone.utc)

    results = await _producer().send_batch(request.transactions)
    return {
        "totalCount": len(results),
        "successCount": sum(1 for r in results if r.status == "Produced"),
        "failureCount": sum(1 for r in results if r.status == "Failed"),
        "transactionalId": results[0].transactional_id if results else None,
        "results": _enc(results),
    }


@app.get("/api/transactions/metrics", tags=["Monitoring"])
async def get_metrics():
    """Métriques du producer transactionnel (commits, aborts, état)."""
    return _producer().get_metrics()


@app.get("/api/transactions/health", tags=["Monitoring"])
async def get_health():
    metrics = _producer().get_metrics()
    is_healthy = metrics.producer_state != "Error"
    return {
        "status": "Healthy" if is_healthy else "Unhealthy",
        "service": "EBanking Transactional Producer API",
        "transactionalId": metrics.transactional_id,
        "producerState": metrics.producer_state,
        "activeTransactions": metrics.active_transactions,
        "timestamp": datetime.now(timezone.utc),
    }
