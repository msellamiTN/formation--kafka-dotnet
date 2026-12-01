import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI, HTTPException

from .kafka_service import KafkaProducerService
from .models import BatchResponse, Transaction, TransactionResponse

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-producer-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_CLIENT_ID = os.getenv("KAFKA_CLIENT_ID", "ebanking-producer-api")

producer_service: KafkaProducerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global producer_service
    producer_service = KafkaProducerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC, KAFKA_CLIENT_ID
    )
    logger.info("=" * 40)
    logger.info("  E-Banking Producer API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Topic      : %s", KAFKA_TOPIC)
    logger.info("=" * 40)
    yield
    producer_service.close()


app = FastAPI(
    title="E-Banking Producer API",
    version="v1",
    description=(
        "API de traitement de transactions bancaires avec Apache Kafka.\n\n"
        "**Endpoints disponibles :**\n"
        "- `POST /api/transactions` — Créer une transaction\n"
        "- `POST /api/transactions/batch` — Envoyer un lot\n"
        "- `GET /api/transactions/{id}` — Statut d'une transaction\n"
        "- `GET /api/transactions/health` — Health check"
    ),
    lifespan=lifespan,
)


def _producer() -> KafkaProducerService:
    assert producer_service is not None
    return producer_service


def _to_response(transaction: Transaction, msg) -> TransactionResponse:
    _, ts_ms = msg.timestamp()
    return TransactionResponse(
        transaction_id=transaction.transaction_id,
        status="Processing",
        kafka_partition=msg.partition(),
        kafka_offset=msg.offset(),
        timestamp=datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc),
    )


@app.post(
    "/api/transactions",
    response_model=TransactionResponse,
    status_code=201,
    tags=["Transactions"],
)
async def create_transaction(transaction: Transaction):
    """Créer une transaction bancaire et l'envoyer à Kafka."""
    if not transaction.transaction_id:
        transaction.transaction_id = str(uuid4())
    try:
        msg = await _producer().send_transaction(transaction)
    except Exception as exc:
        logger.error("Kafka produce failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return _to_response(transaction, msg)


@app.post(
    "/api/transactions/batch",
    response_model=BatchResponse,
    status_code=201,
    tags=["Transactions"],
)
async def create_batch(transactions: list[Transaction]):
    """Envoyer un lot de transactions bancaires."""
    results: list[TransactionResponse] = []
    for tx in transactions:
        if not tx.transaction_id:
            tx.transaction_id = str(uuid4())
        try:
            msg = await _producer().send_transaction(tx)
        except Exception as exc:
            logger.error("Kafka produce failed: %s", exc)
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        results.append(_to_response(tx, msg))
    return BatchResponse(processed_count=len(results), transactions=results)


@app.get("/api/transactions/health", tags=["Monitoring"])
async def get_health():
    """Health check du service."""
    return {
        "status": "Healthy",
        "service": "EBanking Producer API",
        "timestamp": datetime.now(timezone.utc),
    }


@app.get(
    "/api/transactions/{transaction_id}",
    response_model=TransactionResponse,
    tags=["Transactions"],
)
async def get_transaction(transaction_id: str):
    """Obtenir le statut d'une transaction (placeholder)."""
    return TransactionResponse(transaction_id=transaction_id, status="Processing")
