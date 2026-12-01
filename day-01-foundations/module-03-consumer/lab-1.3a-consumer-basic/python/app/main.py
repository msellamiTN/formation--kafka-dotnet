import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .kafka_service import FraudDetectionConsumerService
from .models import ConsumerMetrics

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-fraud-detection-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "fraud-detection-service")

consumer_service: FraudDetectionConsumerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_service
    consumer_service = FraudDetectionConsumerService(
        KAFKA_BOOTSTRAP_SERVERS, KAFKA_GROUP_ID, KAFKA_TOPIC
    )
    consumer_service.start()
    logger.info("=" * 40)
    logger.info("  E-Banking Fraud Detection API (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Topic      : %s | Group: %s", KAFKA_TOPIC, KAFKA_GROUP_ID)
    logger.info("=" * 40)
    yield
    consumer_service.stop()


app = FastAPI(
    title="E-Banking Fraud Detection API",
    version="v1",
    description=(
        "Consumer Kafka de détection de fraude : consomme `banking.transactions`, "
        "calcule un score de risque par règles et génère des alertes."
    ),
    lifespan=lifespan,
)


def _consumer() -> FraudDetectionConsumerService:
    assert consumer_service is not None
    return consumer_service


@app.get("/api/frauddetection/alerts", tags=["Alerts"])
async def get_alerts():
    """Toutes les alertes fraude détectées (score >= 40)."""
    alerts = _consumer().get_alerts()
    return {"count": len(alerts), "alerts": [a.model_dump(mode="json", by_alias=True) for a in alerts]}


@app.get("/api/frauddetection/alerts/high-risk", tags=["Alerts"])
async def get_high_risk_alerts():
    """Alertes à haut risque (score >= 50), triées par score décroissant."""
    alerts = _consumer().get_high_risk_alerts()
    return {"count": len(alerts), "alerts": [a.model_dump(mode="json", by_alias=True) for a in alerts]}


@app.get("/api/frauddetection/metrics", response_model=ConsumerMetrics, tags=["Monitoring"])
async def get_metrics():
    """Métriques du consumer : messages, alertes, erreurs, offsets par partition."""
    return _consumer().get_metrics()


@app.get("/api/frauddetection/health", tags=["Monitoring"])
async def get_health():
    """Health check incluant le statut du consumer (503 si dégradé)."""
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
        "service": "E-Banking Fraud Detection API",
        "consumerStatus": metrics.consumer_status,
        "messagesProcessed": metrics.messages_consumed,
        "lastMessageAt": metrics.last_message_at,
        "uptime": uptime,
    }
    return JSONResponse(status_code=200 if is_healthy else 503, content=_jsonable(status))


def _jsonable(obj):
    import json as _json
    from fastapi.encoders import jsonable_encoder

    return _json.loads(_json.dumps(jsonable_encoder(obj)))
