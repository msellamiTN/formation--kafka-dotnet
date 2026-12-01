import asyncio
import json
import logging
import random
import threading
import time
from uuid import uuid4

from confluent_kafka import Producer

from .models import Transaction

logger = logging.getLogger(__name__)

MERCHANTS = [
    "WALMART", "AMAZON", "SHELL", "CASINO_VEGAS", "STARBUCKS",
    "APPLE_STORE", "GAMBLING_ONLINE", "BOOKING_COM", "NETFLIX",
]
COUNTRIES = ["FR", "US", "UK", "DE", "ES", "IT", "CA", "JP"]
ACCOUNT_IDS = ["ACC001", "ACC002", "ACC003", "ACC004", "ACC005"]

TOPIC = "transactions"


class TransactionProducer:
    """Producer Kafka générant des transactions aléatoires (miroir .NET).

    - key = `account_id` (cohérent avec le group by ksqlDB)
    - 20 % de transactions "suspectes" (montant 5 000–25 000)
    - 10 % de merchants frauduleux forcés (CASINO_VEGAS / GAMBLING_ONLINE)
    """

    def __init__(self, bootstrap_servers: str):
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "acks": "all",
                "retries": 3,
            }
        )
        self._random = random.Random()

    def _produce_sync(self, transaction: Transaction):
        done = threading.Event()
        delivered: dict = {}

        def on_delivery(err, msg):
            delivered["err"] = err
            delivered["msg"] = msg
            done.set()

        payload = json.dumps(
            transaction.model_dump(mode="json"), ensure_ascii=False
        )
        self._producer.produce(
            TOPIC,
            key=transaction.account_id,
            value=payload,
            on_delivery=on_delivery,
        )
        self._producer.flush(10.0)
        done.wait(10.0)
        if delivered.get("err") is not None:
            raise RuntimeError(delivered["err"].str())
        return delivered["msg"]

    async def produce_single(self, transaction: Transaction):
        return await asyncio.get_running_loop().run_in_executor(
            None, self._produce_sync, transaction
        )

    async def produce_transactions(self, count: int, stop: threading.Event) -> None:
        """Génère `count` transactions en arrière-plan (300 ms d'intervalle)."""
        logger.info("Producing %s transactions...", count)
        for i in range(count):
            if stop.is_set():
                break
            tx = self.generate_transaction()
            try:
                await self.produce_single(tx)
                logger.info(
                    "TXN %s: %s | %s | $%.2f | %s",
                    i + 1,
                    tx.transaction_id,
                    tx.account_id,
                    tx.amount,
                    tx.type,
                )
            except Exception:
                logger.error("Error producing transaction", exc_info=True)
            await asyncio.sleep(0.3)
        logger.info("Production complete!")

    def generate_transaction(self) -> Transaction:
        account_id = self._random.choice(ACCOUNT_IDS)
        tx_type = "DEBIT" if self._random.random() > 0.4 else "CREDIT"
        amount = self._random.random() * 5000 + 10

        # Occasionnellement une transaction suspecte (gros montant)
        if self._random.random() < 0.2:
            amount = self._random.random() * 20000 + 5000

        merchant = self._random.choice(MERCHANTS)

        # Merchant suspect forcé
        if self._random.random() < 0.1:
            merchant = (
                "CASINO_VEGAS" if self._random.random() > 0.5 else "GAMBLING_ONLINE"
            )

        return Transaction(
            transaction_id=f"TXN-{uuid4().hex[:8]}",
            account_id=account_id,
            amount=round(amount, 2),
            transaction_time=int(time.time() * 1000),
            type=tx_type,
            merchant=merchant,
            country=self._random.choice(COUNTRIES),
            is_online=self._random.random() > 0.2,
        )

    def close(self) -> None:
        self._producer.flush(10.0)
