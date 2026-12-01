import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from .kafka_service import ResilientKafkaProducerService
from .models import (
    BatchResilientResponse,
    ProducerMetrics,
    Transaction,
    TransactionResult,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-resilient-producer-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_DLQ_TOPIC = os.getenv("KAFKA_DLQ_TOPIC", "banking.transactions.dlq")
KAFKA_CLIENT_ID = os.getenv("KAFKA_CLIENT_ID", "ebanking-resilient-producer")

producer_service: ResilientKafkaProducerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global producer_service
    producer_service = ResilientKafkaProducerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC, KAFKA_DLQ_TOPIC, KAFKA_CLIENT_ID
    )
    logger.info("=" * 40)
    logger.info("  E-Banking Resilient Producer API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Topic      : %s", KAFKA_TOPIC)
    logger.info("  DLQ        : %s", KAFKA_DLQ_TOPIC)
    logger.info("=" * 40)
    yield
    producer_service.close()


app = FastAPI(
    title="E-Banking Resilient Producer API",
    version="v1",
    description=(
        "Producer Kafka résilient : retry avec backoff exponentiel, "
        "circuit breaker, DLQ et fallback fichier local."
    ),
    lifespan=lifespan,
)


def _producer() -> ResilientKafkaProducerService:
    assert producer_service is not None
    return producer_service


@app.post(
    "/api/transactions",
    response_model=TransactionResult,
    tags=["Transactions"],
)
async def create_transaction(transaction: Transaction):
    """Publier une transaction avec retry + DLQ + circuit breaker.

    201 si publiée, 202 si envoyée en DLQ, 500 sinon.
    """
    if not transaction.transaction_id:
        transaction.transaction_id = str(uuid4())
    result = await _producer().send_transaction(transaction)
    if result.status == "Processing":
        return JSONResponse(status_code=201, content=result.model_dump(mode="json", by_alias=True))
    if result.status == "SentToDLQ":
        return JSONResponse(status_code=202, content=result.model_dump(mode="json", by_alias=True))
    return JSONResponse(status_code=500, content=result.model_dump(mode="json", by_alias=True))


@app.post(
    "/api/transactions/batch",
    response_model=BatchResilientResponse,
    status_code=201,
    tags=["Transactions"],
)
async def create_batch(transactions: list[Transaction]):
    """Envoyer un lot de transactions avec gestion d'erreurs."""
    results: list[TransactionResult] = []
    for tx in transactions:
        if not tx.transaction_id:
            tx.transaction_id = str(uuid4())
        results.append(await _producer().send_transaction(tx))
    return BatchResilientResponse(
        total_count=len(results),
        success_count=sum(1 for r in results if r.status == "Processing"),
        dlq_count=sum(1 for r in results if r.status == "SentToDLQ"),
        failed_count=sum(1 for r in results if r.status == "Failed"),
        transactions=results,
    )


@app.get(
    "/api/transactions/metrics",
    response_model=ProducerMetrics,
    tags=["Monitoring"],
)
async def get_metrics():
    """Métriques du producer (erreurs, DLQ, circuit breaker, taux de succès)."""
    return _producer().get_metrics()


@app.get("/api/transactions/health", tags=["Monitoring"])
async def get_health():
    """Health check avec état du circuit breaker."""
    metrics = _producer().get_metrics()
    return {
        "status": "Degraded" if metrics.circuit_breaker_open else "Healthy",
        "service": "EBanking Resilient Producer API",
        "circuitBreaker": "OPEN" if metrics.circuit_breaker_open else "CLOSED",
        "consecutiveFailures": metrics.consecutive_failures,
        "successRate": f"{metrics.success_rate:.1f}%",
        "timestamp": datetime.now(timezone.utc),
    }


@app.post(
    "/api/transactions/simulate-failure",
    response_model=TransactionResult,
    status_code=202,
    tags=["Testing"],
)
async def simulate_failure(
    transaction: Transaction,
    error_code: str = Query(default="Local_Transport"),
):
    """Simuler une erreur Kafka pour tester le circuit breaker et la DLQ."""
    if not transaction.transaction_id:
        transaction.transaction_id = str(uuid4())
    return _producer().simulate_failure(transaction, error_code)


@app.post("/api/transactions/reset-circuit-breaker", tags=["Testing"])
async def reset_circuit_breaker():
    """Réinitialiser l'état du circuit breaker."""
    _producer().reset_circuit_breaker()
    return {"message": "Circuit breaker reset", "timestamp": datetime.now(timezone.utc)}


@app.get(
    "/api/transactions/{transaction_id}",
    response_model=TransactionResult,
    tags=["Transactions"],
)
async def get_transaction(transaction_id: str):
    """Obtenir le statut d'une transaction (placeholder)."""
    return TransactionResult(transaction_id=transaction_id, status="Processing")
