import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .avro_service import TRANSACTION_AVRO_SCHEMA, AvroSerializationService
from .kafka_service import SerializationProducerService
from .models import (
    ProduceResultDto,
    RegisterCustomSchemaRequest,
    RegisterSchemaRequest,
    Transaction,
    TransactionV2,
)
from .schema_registry import SchemaRegistryService

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s"
)
logger = logging.getLogger("ebanking-serialization-api")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "banking.transactions")
SCHEMA_REGISTRY_URL = os.getenv("SCHEMA_REGISTRY_URL", "http://localhost:8081")
SCHEMA_REGISTRY_SUBJECT_PREFIX = os.getenv("SCHEMA_REGISTRY_SUBJECT_PREFIX", "ebanking")
KAFKA_TOPIC_AVRO = os.getenv("KAFKA_TOPIC_AVRO", "banking.transactions.avro")

producer_service: SerializationProducerService | None = None
avro_service: AvroSerializationService | None = None
schema_registry: SchemaRegistryService | None = None

TRANSACTION_V1_SCHEMA = json.dumps(
    {
        "type": "record",
        "name": "Transaction",
        "namespace": "ebanking",
        "fields": [
            {"name": "transactionId", "type": "string"},
            {"name": "customerId", "type": "string"},
            {"name": "fromAccount", "type": "string"},
            {"name": "toAccount", "type": "string"},
            {"name": "amount", "type": "double"},
            {"name": "currency", "type": "string"},
            {"name": "type", "type": "int"},
            {"name": "description", "type": ["null", "string"], "default": None},
            {"name": "timestamp", "type": "string"},
        ],
    }
)

TRANSACTION_V2_SCHEMA = json.dumps(
    {
        "type": "record",
        "name": "TransactionV2",
        "namespace": "ebanking",
        "fields": [
            {"name": "transactionId", "type": "string"},
            {"name": "customerId", "type": "string"},
            {"name": "fromAccount", "type": "string"},
            {"name": "toAccount", "type": "string"},
            {"name": "amount", "type": "double"},
            {"name": "currency", "type": "string"},
            {"name": "type", "type": "int"},
            {"name": "description", "type": ["null", "string"], "default": None},
            {"name": "timestamp", "type": "string"},
            {"name": "riskScore", "type": ["null", "double"], "default": None},
            {"name": "sourceChannel", "type": ["null", "string"], "default": None},
        ],
    }
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global producer_service, avro_service, schema_registry
    producer_service = SerializationProducerService(KAFKA_BOOTSTRAP_SERVERS, KAFKA_TOPIC)
    avro_service = AvroSerializationService(
        KAFKA_BOOTSTRAP_SERVERS, SCHEMA_REGISTRY_URL, KAFKA_TOPIC_AVRO
    )
    schema_registry = SchemaRegistryService(SCHEMA_REGISTRY_URL, SCHEMA_REGISTRY_SUBJECT_PREFIX)
    logger.info("=" * 40)
    logger.info("  E-Banking Serialization API (Python)")
    logger.info("  Swagger UI      : http://localhost:8080/docs")
    logger.info("  Kafka           : %s", KAFKA_BOOTSTRAP_SERVERS)
    logger.info("  Schema Registry : %s", SCHEMA_REGISTRY_URL)
    logger.info("  Topic Avro      : %s", KAFKA_TOPIC_AVRO)
    logger.info("=" * 40)
    yield
    producer_service.close()
    avro_service.close()
    await schema_registry.close()


app = FastAPI(
    title="E-Banking Serialization API",
    version="v1",
    description=(
        "Sérialisation typée avec validation + évolution de schéma v1→v2 + "
        "gestion du Schema Registry (Apicurio, API ccompat/v7)."
    ),
    lifespan=lifespan,
)


def _producer() -> SerializationProducerService:
    assert producer_service is not None
    return producer_service


def _registry() -> SchemaRegistryService:
    assert schema_registry is not None
    return schema_registry


def _avro() -> AvroSerializationService:
    assert avro_service is not None
    return avro_service


def _enc(obj):
    return json.loads(json.dumps(jsonable_encoder(obj)))


def _status_response(result: ProduceResultDto) -> JSONResponse:
    code = {"Produced": 200, "RejectedByValidation": 400}.get(result.status, 500)
    return JSONResponse(status_code=code, content=_enc(result))


# ---------------------------------------------------------------------------
# Health (minimal API, miroir de Program.cs)
# ---------------------------------------------------------------------------


@app.get("/health", tags=["Health"])
async def health():
    return {
        "status": "healthy",
        "service": "ebanking-serialization-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# TransactionsController
# ---------------------------------------------------------------------------


@app.post("/api/transactions", tags=["Transactions"])
async def send_transaction_v1(tx: Transaction):
    """v1 : serializer typé avec validation — rejet AVANT Kafka si invalide."""
    if not tx.transaction_id or not tx.transaction_id.strip():
        tx.transaction_id = f"TX-{uuid4().hex[:8]}"
    tx.timestamp = datetime.now(timezone.utc)
    return _status_response(await _producer().send_transaction_v1(tx))


@app.post("/api/transactions/v2", tags=["Transactions"])
async def send_transaction_v2(tx: TransactionV2):
    """v2 : champs optionnels riskScore/sourceChannel (évolution de schéma)."""
    if not tx.transaction_id or not tx.transaction_id.strip():
        tx.transaction_id = f"TX-V2-{uuid4().hex[:8]}"
    tx.timestamp = datetime.now(timezone.utc)
    return _status_response(await _producer().send_transaction_v2(tx))


# ---------------------------------------------------------------------------
# Avro — vrai pipeline Schema Registry (TP M2i : gestion des schémas)
# ---------------------------------------------------------------------------


@app.post("/api/transactions/avro", tags=["Avro — Schema Registry"])
async def send_transaction_avro(tx: Transaction):
    """Produit une transaction encodée en **Avro binaire** via le Schema Registry.

    Wire format Confluent : `[magic 0x00][schemaId 4B][payload Avro]` — le schéma
    est auto-enregistré sous le sujet `{topic}-value` à la première production.
    """
    if not tx.transaction_id or not tx.transaction_id.strip():
        tx.transaction_id = f"TX-AVRO-{uuid4().hex[:8]}"
    tx.timestamp = datetime.now(timezone.utc)
    try:
        delivery = await asyncio.to_thread(_avro().produce, tx)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"status": "RejectedByValidation", "errorMessage": str(exc)})
    except Exception as exc:
        return JSONResponse(status_code=502, content={"status": "SerializationError", "errorMessage": str(exc)})
    return _enc({"status": "Produced", "transactionId": tx.transaction_id, **delivery})


@app.post("/api/transactions/avro/roundtrip", tags=["Avro — Schema Registry"])
async def avro_roundtrip(tx: Transaction):
    """Sérialise puis désérialise en mémoire — démontre le format wire Avro
    (magic byte + schema id + payload binaire) et compare les tailles JSON/Avro."""
    if not tx.transaction_id or not tx.transaction_id.strip():
        tx.transaction_id = f"TX-RT-{uuid4().hex[:8]}"
    tx.timestamp = datetime.now(timezone.utc)
    try:
        result = await asyncio.to_thread(_avro().roundtrip, tx)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"status": "RejectedByValidation", "errorMessage": str(exc)})
    except Exception as exc:
        return JSONResponse(status_code=502, content={"status": "SerializationError", "errorMessage": str(exc)})
    return _enc(result)


@app.get("/api/transactions/avro/schema", tags=["Avro — Schema Registry"])
async def avro_schema():
    """Le schéma Avro v1 utilisé par le pipeline (enregistré sous `{topic}-value`)."""
    return _enc({"subject": f"{KAFKA_TOPIC_AVRO}-value", "schema": json.loads(TRANSACTION_AVRO_SCHEMA)})


@app.get("/api/transactions/schema-info", tags=["Transactions"])
async def get_schema_info():
    """Informations sur les versions de schéma et la compatibilité."""
    return {
        "schemas": [
            {
                "version": 1,
                "type": "Transaction",
                "fields": [
                    "transactionId", "customerId", "fromAccount", "toAccount",
                    "amount", "currency", "type", "description", "timestamp",
                ],
                "serializer": "TransactionJsonSerializer (ISerializer<Transaction>)",
                "deserializer": "TransactionJsonDeserializer (IDeserializer<Transaction>)",
                "validation": "amount > 0, currency 3-letter ISO, required: transactionId, customerId, fromAccount, toAccount",
            },
            {
                "version": 2,
                "type": "TransactionV2 (extends Transaction)",
                "fields": [
                    "transactionId", "customerId", "fromAccount", "toAccount",
                    "amount", "currency", "type", "description", "timestamp",
                    "riskScore (NEW)", "sourceChannel (NEW)",
                ],
                "serializer": "JsonSerializer (raw, v2 fields included)",
                "deserializer": "TransactionV2JsonDeserializer (IDeserializer<TransactionV2>)",
                "validation": "same as v1 + riskScore must be 0.0-1.0 if present",
            },
        ],
        "compatibility": {
            "backward": "v1 consumer can read v2 messages (extra fields ignored) ✅",
            "forward": "v2 consumer can read v1 messages (riskScore = null) ✅",
            "full": "Both directions supported ✅",
        },
        "kafkaHeaders": {
            "schemaVersion": "header 'schema-version' added to each message (1 or 2)",
            "serializer": "header 'serializer' identifies the serializer used",
            "source": "header 'source' identifies the producing application",
        },
    }


@app.get("/api/transactions/metrics", tags=["Transactions"])
async def get_metrics():
    """Métriques de sérialisation et d'évolution de schéma."""
    return {
        "producer": _enc(_producer().get_metrics()),
        "consumer": {"status": "Consumer disabled for deployment"},
    }


# ---------------------------------------------------------------------------
# SchemaRegistryController
# ---------------------------------------------------------------------------


@app.get("/api/schemaregistry/health", tags=["Schema Registry"])
async def registry_health():
    """Tester la connectivité au Schema Registry."""
    connected = await _registry().test_connection()
    body = {
        "status": "connected" if connected else "disconnected",
        "service": "schema-registry",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if not connected:
        body["message"] = "Cannot reach Schema Registry"
    return JSONResponse(status_code=200 if connected else 503, content=body)


@app.get("/api/schemaregistry/config", tags=["Schema Registry"])
async def registry_config():
    """Configuration et statut du Schema Registry."""
    try:
        return await _registry().get_config_info()
    except Exception as exc:
        logger.error("Failed to get Schema Registry config", exc_info=True)
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.get("/api/schemaregistry/subjects", tags=["Schema Registry"])
async def list_subjects():
    """Lister tous les sujets enregistrés."""
    try:
        subjects = await _registry().list_subjects()
        return {"count": len(subjects), "subjects": subjects}
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.get("/api/schemaregistry/schemas/transactions/latest", tags=["Schema Registry"])
async def get_latest_transaction_schema():
    """Schéma le plus récent du sujet transactions."""
    try:
        schema = await _registry().get_latest_transaction_schema()
        return {"subject": "ebanking.transactions-value", "schema": schema}
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.get("/api/schemaregistry/schemas/{subject_name}/versions", tags=["Schema Registry"])
async def get_schema_versions(subject_name: str):
    """Versions d'un sujet (ex: transactions)."""
    try:
        versions = await _registry().get_schema_versions(subject_name)
        return {"subject": subject_name, "count": len(versions), "versions": versions}
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.get("/api/schemaregistry/schemas/{schema_id}", tags=["Schema Registry"])
async def get_schema_by_id(schema_id: int):
    """Schéma par ID global."""
    try:
        schema = await _registry().get_schema_by_id(schema_id)
        return {"schemaId": schema_id, "schema": schema}
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.post("/api/schemaregistry/schemas/register", tags=["Schema Registry"])
async def register_schema(request: RegisterSchemaRequest):
    """Enregistrer le schéma transaction v1 ou v2."""
    try:
        schema_json = (
            TRANSACTION_V2_SCHEMA if request.version == "v2" else TRANSACTION_V1_SCHEMA
        )
        schema_id = await _registry().register_transaction_schema(
            schema_json, request.version
        )
        return {
            "schemaId": schema_id,
            "version": request.version,
            "subject": "ebanking.transactions-value",
            "status": "registered",
        }
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.post("/api/schemaregistry/schemas/register-custom", tags=["Schema Registry"])
async def register_custom_schema(request: RegisterCustomSchemaRequest):
    """Enregistrer un schéma personnalisé (JSON brut)."""
    try:
        schema_id = await _registry().register_transaction_schema(
            request.schema_json, request.version or "custom"
        )
        return {
            "schemaId": schema_id,
            "version": request.version,
            "subject": "ebanking.transactions-value",
            "status": "registered",
        }
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})
