import asyncio
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Producer

from .models import Transaction, TransactionalMetrics, TransactionResult

logger = logging.getLogger(__name__)


class TransactionalProducerService:
    """Producer Kafka transactionnel — sémantique **exactly-once**.

    `transactional.id` transforme le producer en producer transactionnel :
    `init_transactions` au démarrage, puis chaque batch s'exécute dans une
    transaction atomique `begin → produce×N → commit` (ou `abort` sur erreur).
    Les messages d'une transaction avortée ne sont **jamais visibles** pour
    les consumers en mode `read_committed`.
    """

    def __init__(self, bootstrap_servers: str, topic: str, transactional_id: str):
        self._topic = topic
        self._transactional_id = transactional_id

        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "client.id": "ebanking-transactional-producer",
                # ═══ CONFIG TRANSACTIONNELLE — la clé de l'exactly-once ═══
                "transactional.id": transactional_id,
                # Forcés par transactional.id : idempotence, acks=all,
                # max.in.flight<=5
                "enable.idempotence": True,
                "acks": "all",
                "max.in.flight.requests.per.connection": 5,
                # Tuning
                "linger.ms": 10,
                "batch.size": 16384,
                "compression.type": "snappy",
                "retry.backoff.ms": 100,
                # Timeout transaction : 60 secondes
                "transaction.timeout.ms": 60000,
                "error_cb": self._on_error,
            }
        )
        self._executor = ThreadPoolExecutor(max_workers=1)  # 1 txn à la fois
        self._txn_lock = threading.Lock()  # sérialise begin→commit

        self._lock = threading.Lock()
        self._transactions_produced = 0
        self._transactions_committed = 0
        self._transactions_aborted = 0
        self._active_transactions = 0
        self._last_transaction_at: datetime | None = None
        self._recent_transactions: list[TransactionResult] = []

        try:
            self._producer.init_transactions(30.0)
            logger.info(
                "✅ Transactions initialized. transactional.id: %s", transactional_id
            )
        except Exception:
            logger.error("Failed to initialize transactions", exc_info=True)
            raise

    @staticmethod
    def _on_error(err) -> None:
        logger.error(
            "Transactional producer error: %s - %s (Fatal=%s)",
            err.code(),
            err.str(),
            err.fatal(),
        )

    def _produce_sync(self, **kwargs):
        done = threading.Event()
        delivered: dict = {}

        def on_delivery(err, msg) -> None:
            delivered["err"] = err
            delivered["msg"] = msg
            done.set()

        self._producer.produce(on_delivery=on_delivery, **kwargs)
        # poll jusqu'au delivery report — flush() cloturerait la txn en cours
        deadline = time.time() + 10.0
        while not done.is_set():
            if time.time() > deadline:
                raise TimeoutError("Kafka delivery timeout")
            self._producer.poll(0.05)
        if delivered["err"] is not None:
            raise RuntimeError(delivered["err"].str())
        return delivered["msg"]

    async def send_batch(self, transactions: list[Transaction]) -> list[TransactionResult]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor, self._send_batch_sync, transactions
        )

    def _send_batch_sync(self, transactions: list[Transaction]) -> list[TransactionResult]:
        results: list[TransactionResult] = []

        with self._txn_lock:
            try:
                with self._lock:
                    self._active_transactions += 1
                    self._last_transaction_at = datetime.now(timezone.utc)

                # ── Début de transaction ──────────────────────────────
                self._producer.begin_transaction()
                logger.info(
                    "🔒 Transaction begun for %s transactions", len(transactions)
                )

                for tx in transactions:
                    payload = json.dumps(
                        tx.model_dump(mode="json", by_alias=True), ensure_ascii=False
                    )
                    msg = self._produce_sync(
                        topic=self._topic,
                        key=tx.customer_id,
                        value=payload,
                        headers=[
                            ("transaction-type", "atomic-batch"),
                            # .NET : Guid.NewGuid() par message (même comportement)
                            ("batch-id", str(uuid4())),
                            ("source", "ebanking-transactional-api"),
                            ("transactional-id", self._transactional_id),
                        ],
                        timestamp=int(tx.timestamp.timestamp() * 1000),
                    )

                    _, ts_ms = msg.timestamp()
                    result = TransactionResult(
                        transaction_id=tx.transaction_id,
                        status="Produced",
                        transactional_id=self._transactional_id,
                        partition=msg.partition(),
                        offset=msg.offset(),
                        timestamp=datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc),
                    )
                    results.append(result)
                    with self._lock:
                        self._transactions_produced += 1

                    logger.info(
                        "📤 Produced in transaction: %s → P%s:O%s",
                        tx.transaction_id,
                        msg.partition(),
                        msg.offset(),
                    )

                # ── Commit de la transaction ──────────────────────────
                self._producer.commit_transaction(30.0)
                with self._lock:
                    self._transactions_committed += 1
                    self._active_transactions -= 1
                    self._recent_transactions.extend(results)

                logger.info(
                    "✅ Transaction committed: %s transactions", len(transactions)
                )
                return results

            except Exception as exc:
                # ── Abort sur erreur : rien n'est visible côté consumer ──
                try:
                    self._producer.abort_transaction(30.0)
                    with self._lock:
                        self._transactions_aborted += 1
                        self._active_transactions -= 1
                    logger.error("❌ Transaction aborted: %s", exc)
                except Exception:
                    logger.error("Failed to abort transaction", exc_info=True)

                return [
                    TransactionResult(
                        transaction_id=tx.transaction_id,
                        status="Failed",
                        transactional_id=self._transactional_id,
                        error_message=str(exc),
                    )
                    for tx in transactions
                ]

    async def send_single(self, transaction: Transaction) -> TransactionResult:
        results = await self.send_batch([transaction])
        return results[0] if results else TransactionResult(
            transaction_id=transaction.transaction_id,
            status="Failed",
            transactional_id=self._transactional_id,
            error_message="No result returned",
        )

    def get_metrics(self) -> TransactionalMetrics:
        with self._lock:
            return TransactionalMetrics(
                transactional_id=self._transactional_id,
                transactions_produced=self._transactions_produced,
                transactions_committed=self._transactions_committed,
                transactions_aborted=self._transactions_aborted,
                active_transactions=self._active_transactions,
                producer_state="In Transaction" if self._active_transactions > 0 else "Ready",
                last_transaction_at=self._last_transaction_at,
                recent_transactions=sorted(
                    self._recent_transactions,
                    key=lambda t: t.timestamp or datetime.min.replace(tzinfo=timezone.utc),
                    reverse=True,
                )[:20],
            )

    def close(self) -> None:
        with self._lock:
            active = self._active_transactions
        if active > 0:
            logger.warning("Disposing producer with %s active transactions", active)
        self._producer.flush(10.0)
        self._executor.shutdown(wait=False)
        logger.info("Transactional producer disposed")
