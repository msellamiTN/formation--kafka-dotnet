import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI, HTTPException

from .kafka_service import KeyedKafkaProducerService
from .models import (
    BatchKeyedResponse,
    KeyedTransactionResponse,
    PartitionStatsResponse,
    Transaction,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-keyed-producer-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_CLIENT_ID = os.getenv("KAFKA_CLIENT_ID", "ebanking-keyed-producer-api")

producer_service: KeyedKafkaProducerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global producer_service
    producer_service = KeyedKafkaProducerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC, KAFKA_CLIENT_ID
    )
    logger.info("=" * 40)
    logger.info("  E-Banking Keyed Producer API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Topic      : %s (key = customerId)", KAFKA_TOPIC)
    logger.info("=" * 40)
    yield
    producer_service.close()


app = FastAPI(
    title="E-Banking Keyed Producer API",
    version="v1",
    description=(
        "Producer Kafka avec partitionnement par clé (`customerId`).\n\n"
        "Toutes les transactions d'un client vont sur la même partition → "
        "ordre garanti par client."
    ),
    lifespan=lifespan,
)


def _producer() -> KeyedKafkaProducerService:
    assert producer_service is not None
    return producer_service


def _to_response(tx: Transaction, msg) -> KeyedTransactionResponse:
    _, ts_ms = msg.timestamp()
    return KeyedTransactionResponse(
        transaction_id=tx.transaction_id,
        customer_id=tx.customer_id,
        status="Processing",
        kafka_partition=msg.partition(),
        kafka_offset=msg.offset(),
        timestamp=datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc),
    )


@app.post(
    "/api/transactions",
    response_model=KeyedTransactionResponse,
    status_code=201,
    tags=["Transactions"],
)
async def create_transaction(transaction: Transaction):
    """Publier une transaction (clé = customerId → même partition par client)."""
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
    response_model=BatchKeyedResponse,
    status_code=201,
    tags=["Transactions"],
)
async def create_batch(transactions: list[Transaction]):
    """Publier un lot de transactions (idéal pour comparer les partitions par client)."""
    results: list[KeyedTransactionResponse] = []
    for tx in transactions:
        if not tx.transaction_id:
            tx.transaction_id = str(uuid4())
        try:
            msg = await _producer().send_transaction(tx)
        except Exception as exc:
            logger.error("Kafka produce failed: %s", exc)
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        results.append(_to_response(tx, msg))
    return BatchKeyedResponse(processed_count=len(results), transactions=results)


@app.get(
    "/api/transactions/stats/partitions",
    response_model=PartitionStatsResponse,
    tags=["Monitoring"],
)
async def get_partition_stats():
    """Distribution des messages par partition + mapping customerId → partition."""
    stats = _producer().get_partition_stats()
    return PartitionStatsResponse(
        partition_distribution=stats,
        customer_partition_map=_producer().get_customer_partition_map(),
        total_messages=sum(stats.values()),
    )


@app.get("/api/transactions/health", tags=["Monitoring"])
async def get_health():
    return {
        "status": "Healthy",
        "service": "EBanking Keyed Producer API",
        "timestamp": datetime.now(timezone.utc),
    }


@app.get(
    "/api/transactions/{transaction_id}",
    response_model=KeyedTransactionResponse,
    tags=["Transactions"],
)
async def get_transaction(transaction_id: str):
    """Obtenir le statut d'une transaction (placeholder)."""
    return KeyedTransactionResponse(
        transaction_id=transaction_id, status="Processing"
    )
