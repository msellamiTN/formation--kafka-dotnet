import json
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.encoders import jsonable_encoder
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .kafka_service import ObservableDltConsumerService
from .models import ConsumerStats
from .telemetry import configure_tracing

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("observability-consumer")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "dlt-retry-consumer-group")
KAFKA_AUTO_OFFSET_RESET = os.getenv("KAFKA_AUTO_OFFSET_RESET", "earliest")
KAFKA_DLT_TOPIC = os.getenv("KAFKA_DLT_TOPIC", "banking.transactions.dlq")
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_BACKOFF_MS = int(os.getenv("RETRY_BACKOFF_MS", "1000"))

consumer_service: ObservableDltConsumerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_service
    tracer = configure_tracing()
    consumer_service = ObservableDltConsumerService(
        KAFKA_BOOTSTRAP_SERVERS,
        KAFKA_TOPIC,
        KAFKA_GROUP_ID,
        KAFKA_DLT_TOPIC,
        KAFKA_AUTO_OFFSET_RESET,
        MAX_RETRIES,
        RETRY_BACKOFF_MS,
        tracer,
    )
    consumer_service.start()
    logger.info("=" * 40)
    logger.info("  Observability Consumer (Python)")
    logger.info("  Kafka      : %s → %s", KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC)
    logger.info("  Prometheus : http://localhost:8080/metrics")
    logger.info("  Tracing    : OTLP=%s", os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "off"))
    logger.info("=" * 40)
    yield
    consumer_service.stop()


app = FastAPI(
    title="Observability DLT-Retry Consumer",
    version="v1",
    description=(
        "Consumer DLT-retry instrumenté : OpenTelemetry (spans process_message / "
        "send_to_dlt) + métriques Prometheus sur /metrics."
    ),
    lifespan=lifespan,
)


def _consumer() -> ObservableDltConsumerService:
    assert consumer_service is not None
    return consumer_service


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics():
    """Endpoint de scraping Prometheus (format texte)."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
async def health():
    return {"status": "UP"}


@app.get("/api/v1/stats", response_model=ConsumerStats)
async def get_stats():
    return _consumer().get_stats()


@app.get("/api/v1/partitions")
async def get_partitions():
    partitions = _consumer().get_partitions()
    return {"partitions": partitions, "count": len(partitions)}


@app.get("/api/v1/dlt/count")
async def get_dlt_count():
    return {
        "dltTopic": _consumer().dlt_topic,
        "count": _consumer().messages_sent_to_dlt,
    }


@app.get("/api/v1/dlt/messages")
async def get_dlt_messages():
    messages = _consumer().get_dlt_messages()
    return {"count": len(messages), "messages": _enc(messages)}
