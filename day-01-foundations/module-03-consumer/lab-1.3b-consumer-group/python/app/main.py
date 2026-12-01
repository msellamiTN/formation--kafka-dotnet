import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .kafka_service import BalanceConsumerService
from .models import ConsumerGroupMetrics, CustomerBalance

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-balance-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "balance-service")

consumer_service: BalanceConsumerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_service
    consumer_service = BalanceConsumerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_GROUP_ID, KAFKA_TOPIC
    )
    consumer_service.start()
    logger.info("=" * 40)
    logger.info("  E-Banking Balance API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Topic      : %s | Group: %s", KAFKA_TOPIC, KAFKA_GROUP_ID)
    logger.info("=" * 40)
    yield
    consumer_service.stop()


app = FastAPI(
    title="E-Banking Balance API",
    version="v1",
    description=(
        "Consumer group `balance-service` : calcule les soldes clients en "
        "mémoire et expose l'historique de rééquilibrage des partitions."
    ),
    lifespan=lifespan,
)


def _consumer() -> BalanceConsumerService:
    assert consumer_service is not None
    return consumer_service


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


@app.get("/api/balance/balances", tags=["Balances"])
async def get_all_balances():
    """Soldes de tous les clients, calculés depuis les transactions consommées."""
    balances = _consumer().get_all_balances()
    return {
        "count": len(balances),
        "balances": [
            b.model_dump(mode="json", by_alias=True)
            for b in sorted(balances.values(), key=lambda b: b.customer_id)
        ],
    }


@app.get("/api/balance/balances/{customer_id}", response_model=CustomerBalance, tags=["Balances"])
async def get_balance(customer_id: str):
    """Solde d'un client spécifique."""
    balance = _consumer().get_balance(customer_id)
    if balance is None:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    return balance


@app.get("/api/balance/metrics", response_model=ConsumerGroupMetrics, tags=["Monitoring"])
async def get_metrics():
    """Métriques du consumer group : partitions, offsets, historique de rebalancing."""
    return _consumer().get_metrics()


@app.get("/api/balance/rebalancing-history", tags=["Monitoring"])
async def get_rebalancing_history():
    """Historique des événements de rééquilibrage (assigned/revoked/lost)."""
    metrics = _consumer().get_metrics()
    return {
        "consumerId": metrics.consumer_id,
        "currentPartitions": metrics.assigned_partitions,
        "totalRebalancingEvents": len(metrics.rebalancing_history),
        "history": _enc(
            sorted(metrics.rebalancing_history, key=lambda e: e.timestamp, reverse=True)
        ),
    }


@app.get("/api/balance/health", tags=["Monitoring"])
async def get_health():
    """Health check incluant le statut du consumer (503 si dégradé)."""
    metrics = _consumer().get_metrics()
    is_healthy = metrics.status in ("Consuming", "Running")
    # TimeSpan .NET → format "HH:MM:SS.fffffff" (miroir de DateTime.UtcNow - StartedAt)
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
        "service": "E-Banking Balance API",
        "consumerId": metrics.consumer_id,
        "consumerStatus": metrics.status,
        "assignedPartitions": metrics.assigned_partitions,
        "messagesProcessed": metrics.messages_consumed,
        "lastMessageAt": metrics.last_message_at,
        "uptime": uptime,
    }
    return JSONResponse(status_code=200 if is_healthy else 503, content=_enc(status))
