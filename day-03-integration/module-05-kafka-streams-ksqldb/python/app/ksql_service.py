import asyncio
import json
import logging
from collections.abc import AsyncIterator

import httpx

from .models import AccountBalance

logger = logging.getLogger(__name__)

KSQL_CONTENT_TYPE = "application/vnd.ksql.v1+json"


class KsqlDbService:
    """Client REST ksqlDB (httpx) — mêmes appels que le client .NET du lab :

    - `POST /ksql` (vnd.ksql.v1+json) pour les DDL : CREATE STREAM/TABLE, DROP
    - `POST /ksql` avec `SHOW STREAMS;` pour vérifier la création
    - `POST /query` pour les pull queries (réponse JSON complète)
    - `POST /query` en streaming pour les push queries (EMIT CHANGES) —
      le serveur envoie un tableau JSON ligne à ligne {"row":{"columns":[...]}}
    """

    def __init__(self, ksqldb_url: str):
        self._url = ksqldb_url.rstrip("/")

    # ------------------------------------------------------------ statements
    async def execute_statement(self, ksql: str) -> None:
        async with httpx.AsyncClient(base_url=self._url, timeout=30.0) as client:
            response = await client.post(
                "/ksql",
                content=json.dumps({"ksql": ksql}),
                headers={"Content-Type": KSQL_CONTENT_TYPE},
            )
            if response.status_code >= 400:
                logger.warning(
                    "ksqlDB statement failed: %s - %s",
                    response.status_code,
                    response.text[:500],
                )

    async def _drop_stream(self, name: str) -> None:
        try:
            await self.execute_statement(f"DROP STREAM IF EXISTS {name};")
        except Exception:
            pass

    async def _drop_table(self, name: str) -> None:
        try:
            await self.execute_statement(f"DROP TABLE IF EXISTS {name};")
        except Exception:
            pass

    async def _wait_for_stream(self, stream_name: str, max_retries: int = 10) -> None:
        for attempt in range(max_retries):
            await asyncio.sleep(2)
            try:
                async with httpx.AsyncClient(base_url=self._url, timeout=10.0) as client:
                    response = await client.post(
                        "/ksql",
                        content=json.dumps({"ksql": "SHOW STREAMS;"}),
                        headers={"Content-Type": KSQL_CONTENT_TYPE},
                    )
                    if stream_name.lower() in response.text.lower():
                        logger.info(
                            "Verified stream %s exists (attempt %s)",
                            stream_name,
                            attempt + 1,
                        )
                        return
            except Exception:
                pass
            logger.info(
                "Waiting for stream %s... (attempt %s/%s)",
                stream_name,
                attempt + 1,
                max_retries,
            )
        logger.warning("Stream %s not found after %s retries", stream_name, max_retries)

    # --------------------------------------------------------- initialisation
    async def initialize_streams(self) -> None:
        logger.info("Initializing ksqlDB streams...")

        # Nettoyage (ordre inverse des dépendances)
        await self._drop_stream("fraud_alerts")
        await self._drop_stream("verified_transactions")
        await self._drop_table("hourly_stats")
        await self._drop_table("account_balances")
        await self._drop_stream("transactions")
        await asyncio.sleep(3)

        # 1. Stream source : transactions
        await self.execute_statement("""
            CREATE STREAM IF NOT EXISTS transactions (
                transaction_id VARCHAR,
                account_id VARCHAR,
                amount DECIMAL(10,2),
                transaction_time BIGINT,
                type VARCHAR,
                merchant VARCHAR,
                country VARCHAR,
                is_online BOOLEAN
            ) WITH (
                kafka_topic='transactions',
                value_format='json',
                timestamp='transaction_time'
            );""")
        logger.info("Stream created: transactions")
        await self._wait_for_stream("TRANSACTIONS")

        # 2. Stream de vérification + scoring fraude
        await self.execute_statement("""
            CREATE STREAM IF NOT EXISTS verified_transactions WITH (
                kafka_topic='verified_transactions',
                value_format='json'
            ) AS
            SELECT
                transaction_id,
                account_id,
                amount,
                type,
                country,
                CASE
                    WHEN amount > 10000 THEN 0.8
                    WHEN amount > 5000 AND is_online = false THEN 0.6
                    WHEN merchant LIKE '%CASINO%' THEN 0.7
                    WHEN merchant LIKE '%GAMBLING%' THEN 0.75
                    WHEN is_online = false AND amount > 2000 THEN 0.4
                    ELSE 0.0
                END AS risk_score,
                CASE
                    WHEN amount > 10000 THEN true
                    WHEN merchant LIKE '%CASINO%' THEN true
                    WHEN merchant LIKE '%GAMBLING%' THEN true
                    ELSE false
                END AS is_fraud
            FROM transactions
            WHERE amount > 0
            EMIT CHANGES;""")
        logger.info("Stream created: verified_transactions")
        await self._wait_for_stream("VERIFIED_TRANSACTIONS")

        # 3. Stream d'alertes fraude
        await self.execute_statement("""
            CREATE STREAM IF NOT EXISTS fraud_alerts WITH (
                kafka_topic='fraud_alerts',
                value_format='json'
            ) AS
            SELECT
                transaction_id,
                account_id,
                amount,
                CASE
                    WHEN amount > 10000 THEN 'Large transaction detected'
                    WHEN merchant LIKE '%CASINO%' THEN 'Casino transaction flagged'
                    WHEN merchant LIKE '%GAMBLING%' THEN 'Gambling merchant flagged'
                    ELSE 'Suspicious activity'
                END AS reason,
                risk_score
            FROM verified_transactions
            WHERE is_fraud = true
            EMIT CHANGES;""")
        logger.info("Stream created: fraud_alerts")
        await asyncio.sleep(2)

        # 4. Table matérialisée : soldes par compte
        await self.execute_statement("""
            CREATE TABLE IF NOT EXISTS account_balances WITH (
                kafka_topic='account_balances',
                value_format='json'
            ) AS
            SELECT
                account_id,
                SUM(CASE WHEN type='CREDIT' THEN amount ELSE -amount END) AS balance,
                COUNT(*) AS transaction_count
            FROM transactions
            GROUP BY account_id
            EMIT CHANGES;""")
        logger.info("Table created: account_balances")
        await asyncio.sleep(2)

        # 5. Table fenêtrée : stats horaires (TUMBLING 1h)
        await self.execute_statement("""
            CREATE TABLE IF NOT EXISTS hourly_stats WITH (
                kafka_topic='hourly_stats',
                value_format='json'
            ) AS
            SELECT
                account_id,
                WINDOWSTART AS window_start,
                WINDOWEND AS window_end,
                SUM(CASE WHEN type='DEBIT' THEN amount ELSE 0 END) AS total_debits,
                SUM(CASE WHEN type='CREDIT' THEN amount ELSE 0 END) AS total_credits,
                COUNT(*) AS transaction_count
            FROM transactions
            WINDOW TUMBLING (SIZE 1 HOUR)
            GROUP BY account_id
            EMIT CHANGES;""")
        logger.info("Table created: hourly_stats (windowed)")
        logger.info("Initialization complete!")

    # -------------------------------------------------------------- pull query
    async def get_account_balance(self, account_id: str) -> AccountBalance | None:
        try:
            async with httpx.AsyncClient(base_url=self._url, timeout=15.0) as client:
                response = await client.post(
                    "/query",
                    content=json.dumps(
                        {"ksql": f"SELECT * FROM account_balances WHERE account_id = '{account_id}';"}
                    ),
                    headers={"Content-Type": KSQL_CONTENT_TYPE},
                )
            rows = response.json()
            if not isinstance(rows, list) or len(rows) < 2:
                return None

            row = rows[1]
            columns = row.get("row", {}).get("columns", [])
            if len(columns) < 3:
                return None
            return AccountBalance(
                account_id=columns[0] or account_id,
                balance=columns[1],
                transaction_count=columns[2],
            )
        except Exception:
            logger.warning("Error querying balance for %s", account_id, exc_info=True)
            return None

    # -------------------------------------------------------------- push query
    async def run_push_query(self, ksql: str) -> AsyncIterator[list]:
        """Push query générique — yield les `row.columns` au fil de l'eau.

        La réponse /query est un tableau JSON streamé : après la ligne
        d'en-tête (noms de colonnes), chaque ligne ressemble à
        `{"row":{"columns":[...]}}` suivie éventuellement d'une virgule.
        """
        payload = json.dumps({"ksql": ksql, "streamsProperties": {}})
        async with httpx.AsyncClient(
            base_url=self._url, timeout=httpx.Timeout(3600.0, connect=10.0)
        ) as client:
            async with client.stream(
                "POST",
                "/query",
                content=payload,
                headers={"Content-Type": KSQL_CONTENT_TYPE},
            ) as response:
                first = True
                async for line in response.aiter_lines():
                    if first:
                        first = False  # ligne d'en-tête (noms de colonnes)
                        continue
                    cleaned = line.strip().rstrip(",")
                    if not cleaned or cleaned.startswith("["):
                        continue
                    if '"row"' not in cleaned:
                        continue
                    try:
                        parsed = json.loads(cleaned)
                        columns = parsed.get("row", {}).get("columns")
                        if columns is not None:
                            yield columns
                    except json.JSONDecodeError:
                        logger.warning("Error parsing push query row: %s", line)
