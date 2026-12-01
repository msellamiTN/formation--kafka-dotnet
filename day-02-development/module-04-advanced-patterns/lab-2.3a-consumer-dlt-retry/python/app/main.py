import json
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder

from .kafka_service import DltRetryConsumerService
from .models import ConsumerStats

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("dlt-retry-consumer")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "dlt-retry-consumer-group")
KAFKA_AUTO_OFFSET_RESET = os.getenv("KAFKA_AUTO_OFFSET_RESET", "earliest")
KAFKA_DLT_TOPIC = os.getenv("KAFKA_DLT_TOPIC", "banking.transactions.dlq")
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_BACKOFF_MS = int(os.getenv("RETRY_BACKOFF_MS", "1000"))

consumer_service: DltRetryConsumerService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global consumer_service
    consumer_service = DltRetryConsumerService(
        KAFKA_BOOTSTRAP_SERVERS,
        KAFKA_TOPIC,
        KAFKA_GROUP_ID,
        KAFKA_DLT_TOPIC,
        KAFKA_AUTO_OFFSET_RESET,
        MAX_RETRIES,
        RETRY_BACKOFF_MS,
    )
    consumer_service.start()
    logger.info("=" * 40)
    logger.info("  DLT-Retry Consumer (Python)")
    logger.info("  Kafka   : %s → %s", KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC)
    logger.info("  Group   : %s | DLT: %s", KAFKA_GROUP_ID, KAFKA_DLT_TOPIC)
    logger.info("  Retries : %s × %sms (+jitter)", MAX_RETRIES, RETRY_BACKOFF_MS)
    logger.info("=" * 40)
    yield
    consumer_service.stop()


app = FastAPI(
    title="DLT-Retry Consumer",
    version="v1",
    description=(
        "Consumer Kafka avec retry (backoff exponentiel + jitter) et "
        "Dead Letter Topic — offsets commités uniquement après traitement."
    ),
    lifespan=lifespan,
)


def _consumer() -> DltRetryConsumerService:
    assert consumer_service is not None
    return consumer_service


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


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
