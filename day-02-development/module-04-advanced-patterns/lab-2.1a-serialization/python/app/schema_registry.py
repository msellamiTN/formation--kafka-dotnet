import logging

import httpx

logger = logging.getLogger(__name__)


class SchemaRegistryService:
    """Client Schema Registry (Apicurio, API compatible Confluent).

    Gère les schémas Avro du sujet `ebanking.transactions-value` via les
    endpoints `/apis/ccompat/v7` — même surface REST qu'un Confluent
    Schema Registry standard.
    """

    def __init__(self, base_url: str, subject_prefix: str = "ebanking"):
        self._base_url = base_url.rstrip("/")
        self._compat_base = f"{self._base_url}/apis/ccompat/v7"
        self._subject_prefix = subject_prefix
        self._client = httpx.AsyncClient(timeout=10.0)

    @property
    def compat_base(self) -> str:
        return self._compat_base

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def subject_prefix(self) -> str:
        return self._subject_prefix

    async def register_transaction_schema(self, schema_json: str, version: str = "v1") -> int:
        """Enregistre un nouveau schéma pour le sujet transactions."""
        subject = f"{self._subject_prefix}.transactions-value"
        payload = {"schema": schema_json, "schemaType": "AVRO"}
        response = await self._client.post(
            f"{self._compat_base}/subjects/{subject}/versions", json=payload
        )
        response.raise_for_status()
        schema_id = response.json()["id"]
        logger.info(
            "Registered schema %s for subject %s version %s",
            schema_id,
            subject,
            version,
        )
        return schema_id

    async def get_latest_transaction_schema(self) -> str:
        subject = f"{self._subject_prefix}.transactions-value"
        response = await self._client.get(
            f"{self._compat_base}/subjects/{subject}/versions/latest"
        )
        response.raise_for_status()
        return response.json()["schema"]

    async def get_schema_by_id(self, schema_id: int) -> str:
        response = await self._client.get(f"{self._compat_base}/schemas/ids/{schema_id}")
        response.raise_for_status()
        return response.json()["schema"]

    async def list_subjects(self) -> list[str]:
        response = await self._client.get(f"{self._compat_base}/subjects")
        response.raise_for_status()
        return response.json()

    async def get_schema_versions(self, subject_name: str) -> list[int]:
        full_subject = f"{self._subject_prefix}.{subject_name}-value"
        response = await self._client.get(
            f"{self._compat_base}/subjects/{full_subject}/versions"
        )
        response.raise_for_status()
        return response.json()

    async def test_connection(self) -> bool:
        try:
            response = await self._client.get(f"{self._base_url}/health/ready")
            logger.info("Schema Registry health check: %s", response.status_code)
            return response.is_success
        except Exception:
            logger.error("Schema Registry connection failed", exc_info=True)
            return False

    async def get_config_info(self) -> dict:
        try:
            connected = await self.test_connection()
            subjects = await self.list_subjects() if connected else []
            return {
                "connected": connected,
                "registryType": "Apicurio Registry (Confluent-compatible)",
                "url": self._base_url,
                "compatApiUrl": self._compat_base,
                "subjectPrefix": self._subject_prefix,
                "totalSubjects": len(subjects),
                "subjects": [s for s in subjects if s.startswith(self._subject_prefix)],
            }
        except Exception as exc:
            logger.error("Failed to get config info", exc_info=True)
            return {"connected": False, "error": str(exc)}

    async def close(self) -> None:
        await self._client.aclose()
