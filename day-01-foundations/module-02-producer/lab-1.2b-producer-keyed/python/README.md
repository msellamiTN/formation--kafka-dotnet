# LAB 1.2B (Python) : Producer avec Clé — E-Banking Transactions

## ⏱️ Durée estimée : 30 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 1.2b — équivalent fonctionnel des versions .NET (`EBankingKeyedProducerAPI`) et Java (`java/`).

## 🎯 Concepts

- **Clé de message = `customerId`** : le partitionneur Kafka hash la clé → toutes les transactions d'un client arrivent sur la **même partition** → **ordre garanti par client**
- Observation de la distribution via l'endpoint `/api/transactions/stats/partitions` (compteur par partition + mapping `customerId → partition`)
- Détection de "hot partition" quand un client domine le trafic

## 🏗️ Structure

```
python/
├── app/
│   ├── models.py          # Transaction, KeyedTransactionResponse, PartitionStatsResponse
│   ├── kafka_service.py   # KeyedKafkaProducerService (confluent-kafka)
│   └── main.py            # FastAPI + routes
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

## ⚙️ Configuration Producer (miroir de la version .NET)

| Paramètre | Valeur |
|-----------|--------|
| `acks` | `1` (Leader — stabilité Sandbox) |
| `enable.idempotence` | `false` |
| `retries` / `retry.backoff.ms` | 3 / 1000 |
| `linger.ms` / `batch.size` | 10 / 16384 |
| `compression.type` | `snappy` |

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_CLIENT_ID` | `ebanking-keyed-producer-api` |

## 🚀 Démarrage

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Swagger UI : <http://localhost:8080/docs>

Docker :

```bash
docker build -t ebanking-keyed-producer-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-keyed-producer-python
```

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactions` | Publier une transaction (clé = `customerId`) |
| `POST` | `/api/transactions/batch` | Publier un lot (comparer les partitions par client) |
| `GET` | `/api/transactions/stats/partitions` | Distribution par partition + mapping `customerId → partition` |
| `GET` | `/api/transactions/{id}` | Statut (placeholder) |
| `GET` | `/api/transactions/health` | Health check |

## 🧪 Test du partitionnement par clé

```bash
# Envoyer 5 transactions avec le MÊME customerId → même partition
for i in 1 2 3 4 5; do
  curl -s -X POST http://localhost:8080/api/transactions \
    -H "Content-Type: application/json" \
    -d "{\"fromAccount\":\"FR7630001000123456789\",\"toAccount\":\"FR7630001000987654321\",\"amount\":100.00,\"currency\":\"EUR\",\"type\":1,\"description\":\"Test $i\",\"customerId\":\"CUST-SAME\"}"
done

# Vérifier la distribution
curl -s http://localhost:8080/api/transactions/stats/partitions | jq .
# → customerPartitionMap: {"CUST-SAME": <partition>} — toutes les tx sur la même partition
```

## 🏋️ Exercices

1. **Modifier la clé** : envoyer 10 transactions pour `CUST-001` puis 10 pour `CUST-002` — vérifier via `/api/transactions/stats/partitions` que chaque client reste sur **sa** partition.
2. **Sans clé vs avec clé** : comparer la distribution d'un batch sans `customerId`-key vs avec — observer le round-robin vs le hash.
3. **Changer le nombre de partitions** : recréer le topic avec 6 partitions, rejouer les tests, observer la redistribution.

## 🔧 Dépannage

| Symptôme | Cause | Solution |
|----------|-------|----------|
| Toutes les clés sur une partition | Topic à 1 partition | Recréer `banking.transactions` avec ≥ 3 partitions |
| `KafkaError TRANSPORT` | Bootstrap incorrect | `localhost:9092` depuis l'hôte, `kafka:29092` depuis un conteneur |
| Partition stats vides | Aucun message envoyé | POSTer quelques transactions d'abord |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-keyed-producer-python
oc start-build ebanking-keyed-producer-python --from-dir=. --follow
oc new-app ebanking-keyed-producer-python
oc set env deployment/ebanking-keyed-producer-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 KAFKA_TOPIC=banking.transactions
oc create route edge ebanking-keyed-producer-python-secure \
  --service=ebanking-keyed-producer-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
