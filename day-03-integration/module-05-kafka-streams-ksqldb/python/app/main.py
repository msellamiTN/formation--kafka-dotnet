import asyncio
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from .ksql_service import KsqlDbService
from .models import AccountBalance, FraudAlert, Transaction, VerifiedTransaction
from .producer import TransactionProducer

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("banking-ksqldb-lab")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KSQLDB_URL = os.getenv("KSQLDB_URL", "http://localhost:8088")

ksql_service: KsqlDbService | None = None
producer: TransactionProducer | None = None
_generator_stop = threading.Event()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ksql_service, producer
    ksql_service = KsqlDbService(KSQLDB_URL)
    producer = TransactionProducer(KAFKA_BOOTSTRAP_SERVERS)
    logger.info("=" * 40)
    logger.info("  Banking ksqlDB Lab (Python)")
    logger.info("  Swagger UI : http://localhost:8080/docs")
    logger.info("  Kafka      : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  ksqlDB     : %s", KSQLDB_URL)
    logger.info("=" * 40)
    yield
    _generator_stop.set()
    producer.close()


app = FastAPI(
    title="Banking ksqlDB Lab",
    version="v1",
    description=(
        "Stream processing via ksqlDB REST : streams verified_transactions / "
        "fraud_alerts, tables account_balances / hourly_stats."
    ),
    lifespan=lifespan,
)


def _ksql() -> KsqlDbService:
    assert ksql_service is not None
    return ksql_service


def _producer() -> TransactionProducer:
    assert producer is not None
    return producer


@app.post("/api/transactionstream/initialize", tags=["ksqlDB"])
async def initialize_streams():
    """Créer les streams et tables ksqlDB du lab."""
    try:
        await _ksql().initialize_streams()
        return {
            "message": "Streams initialized successfully",
            "timestamp": datetime.now(timezone.utc),
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.post("/api/transactionstream/transactions", tags=["Producer"])
async def produce_transaction(transaction: Transaction):
    """Publier une transaction dans le topic `transactions`."""
    try:
        if not transaction.transaction_id or not transaction.transaction_id.strip():
            transaction.transaction_id = f"TXN-{uuid4().hex[:8]}"
        if transaction.transaction_time == 0:
            transaction.transaction_time = int(datetime.now(timezone.utc).timestamp() * 1000)

        msg = await _producer().produce_single(transaction)
        return {
            "status": "ACCEPTED",
            "transactionId": transaction.transaction_id,
            "partition": msg.partition(),
            "offset": msg.offset(),
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.post("/api/transactionstream/transactions/generate/{count}", status_code=202, tags=["Producer"])
async def generate_transactions(count: int):
    """Générer N transactions aléatoires en arrière-plan."""
    if count < 1 or count > 500:
        return JSONResponse(
            status_code=400, content={"error": "Count must be between 1 and 500"}
        )

    async def _run():
        try:
            await _producer().produce_transactions(count, _generator_stop)
        except Exception:
            logger.error("Error generating transactions", exc_info=True)

    asyncio.create_task(_run())
    return {
        "message": f"Generating {count} transactions in background",
        "timestamp": datetime.now(timezone.utc),
    }


@app.get("/api/transactionstream/verified/stream", tags=["Push Queries"])
async def stream_verified_transactions():
    """Push query : verified_transactions en temps réel (NDJSON stream)."""

    async def gen():
        async for columns in _ksql().run_push_query(
            "SELECT * FROM verified_transactions EMIT CHANGES;"
        ):
            # Colonnes du stream : id, account, amount, type, country, risk_score, is_fraud
            # (type et country non exposés — miroir du DTO .NET VerifiedTransaction)
            item = VerifiedTransaction(
                transaction_id=columns[0] if len(columns) > 0 else None,
                account_id=columns[1] if len(columns) > 1 else None,
                amount=columns[2] if len(columns) > 2 else None,
                is_fraud=columns[6] if len(columns) > 6 else None,
                risk_score=columns[5] if len(columns) > 5 else None,
            )
            yield item.model_dump_json(by_alias=True) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.get("/api/transactionstream/fraud/stream", tags=["Push Queries"])
async def stream_fraud_alerts():
    """Push query : fraud_alerts en temps réel (NDJSON stream)."""

    async def gen():
        async for columns in _ksql().run_push_query(
            "SELECT * FROM fraud_alerts EMIT CHANGES;"
        ):
            # Colonnes : id, account, amount, reason, risk_score
            # (amount non exposé — miroir du DTO .NET FraudAlert)
            item = FraudAlert(
                transaction_id=columns[0] if len(columns) > 0 else None,
                account_id=columns[1] if len(columns) > 1 else None,
                reason=columns[3] if len(columns) > 3 else None,
                risk_score=columns[4] if len(columns) > 4 else None,
            )
            yield item.model_dump_json(by_alias=True) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.get("/api/transactionstream/account/{account_id}/balance", response_model=AccountBalance, tags=["Pull Queries"])
async def get_account_balance(account_id: str):
    """Pull query : solde courant d'un compte (table account_balances)."""
    try:
        balance = await _ksql().get_account_balance(account_id)
        if balance is None:
            raise HTTPException(
                status_code=404, detail=f"No data for account {account_id}"
            )
        return balance
    except HTTPException:
        raise
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.get("/api/transactionstream/health", tags=["Monitoring"])
async def health():
    return {"status": "Healthy", "timestamp": datetime.now(timezone.utc)}
