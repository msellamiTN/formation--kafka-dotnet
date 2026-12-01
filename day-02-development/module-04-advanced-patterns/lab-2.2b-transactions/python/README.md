# LAB 2.2B (Python) : Transactions Kafka — Exactly-Once Semantics

## ⏱️ Durée estimée : 50 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 2.2b — équivalent fonctionnel des versions .NET (`dotnet/`) et Java (`java/`).

## 🎯 Objectifs

- **`transactional.id`** : transforme le producer en producer transactionnel — `init_transactions()` au démarrage, puis chaque batch s'exécute dans `begin → produce×N → commit` (ou `abort` sur erreur)
- **Atomicité** : les messages d'une transaction sont commités **ensemble** ou **invisibles** (abort) — jamais un état intermédiaire
- Prérequis forcés : `enable.idempotence=true`, `acks=all`, `max.in.flight ≤ 5`, `transaction.timeout.ms=60000`

> 💡 L'idempotence (lab 2.2a) déduplique les **retries** ; les transactions garantissent l'**atomicité multi-messages** — deux garanties complémentaires du exactly-once.

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # Transaction, TransactionRequest, TransactionResult, TransactionalMetrics
│   ├── kafka_service.py   # TransactionalProducerService (init/begin/commit/abort)
│   └── main.py            # FastAPI + routes
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/kafka_service.py` — le cycle transactionnel

```python
self._producer.init_transactions(30.0)   # au démarrage — enregistre le PID auprès du Transaction Coordinator

# par batch :
self._producer.begin_transaction()
self._producer.produce(...)              # N messages
self._producer.commit_transaction(30.0)  # tout ou rien
# except → self._producer.abort_transaction(30.0)
```

Points importants :
- `_txn_lock` sérialise `begin → commit` (une seule transaction active à la fois, comme un seul `IProducer` .NET)
- `_produce_sync` utilise `poll()` et **pas** `flush()` — `flush()` dans une transaction peut clôturer la txn de façon inattendue
- `ProducerState` dans les métriques : `"In Transaction"` / `"Ready"`

Équivalents .NET → Python :

| C# | Python |
|----|--------|
| `TransactionalId` | `"transactional.id"` |
| `InitTransactions(t)` | `init_transactions(t)` |
| `BeginTransaction()` | `begin_transaction()` |
| `CommitTransaction()` | `commit_transaction(t)` |
| `AbortTransaction()` | `abort_transaction(t)` |
| `TransactionTimeoutMs` | `"transaction.timeout.ms"` |

## ⚙️ Configuration

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_TRANSACTIONAL_ID` | `ebanking-payment-producer` |

## 🚀 Construire & lancer

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Docker :

```bash
docker build -t ebanking-transactional-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-transactional-python
```

Swagger UI : <http://localhost:8080/docs>

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactions/single` | Transaction atomique unique |
| `POST` | `/api/transactions/batch` | Batch atomique (`{"transactions": [...]}`) |
| `GET` | `/api/transactions/metrics` | Commits / aborts / état producer |
| `GET` | `/api/transactions/health` | Health check |

## 🧪 Scénarios de test

**1. Transaction atomique :**

```bash
curl -s -X POST http://localhost:8080/api/transactions/single \
  -H "Content-Type: application/json" \
  -d '{"fromAccount":"FR76...","toAccount":"FR77...","amount":250,"currency":"EUR","type":1,"customerId":"CUST-EOS"}'
# → 🔒 begun → 📤 produced → ✅ committed dans les logs
```

**2. Observer la transaction côté broker :**

```bash
# Consumer en mode read_committed : ne voit QUE les messages commités
docker exec kafka kafka-console-consumer --bootstrap-server kafka:29092 \
  --topic banking.transactions --from-beginning \
  --isolation-level read_committed
```

**3. Abort :** publier un batch avec un message qui échoue (topic inexistant ou broker down) → toute la transaction avorte → `transactions_aborted` augmente, aucun message n'apparaît pour un consumer `read_committed`.

## 🏋️ Exercices

1. Envoyer `/batch` avec 5 transactions → vérifier `transactionsCommitted=1`, `transactionsProduced=5` dans `/metrics`.
2. Modifier le code pour appeler `abort_transaction()` volontairement après les produces → les messages restent-ils visibles pour un consumer `read_uncommitted` ? Et `read_committed` ?
3. Diminuer `transaction.timeout.ms` à 1000 ms et insérer un `time.sleep(2)` dans la boucle → que se passe-t-il au commit ?

## 🔧 Dépannage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| Crash au démarrage `init_transactions` | Broker < 0.11 ou `transactional.id` déjà pris par un autre process | Kafka récent requis ; utiliser un `transactional.id` unique |
| `Failed` sur tous les envois | Timeout transaction (60s dépassé) | Réduire le batch ou augmenter `transaction.timeout.ms` |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-transactional-python
oc start-build ebanking-transactional-python --from-dir=. --follow
oc new-app ebanking-transactional-python
oc set env deployment/ebanking-transactional-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_TRANSACTIONAL_ID=ebanking-payment-producer
oc create route edge ebanking-transactional-python-secure \
  --service=ebanking-transactional-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
