# MODULE 05 (Python) : ksqlDB — Stream Processing SQL

## ⏱️ Durée estimée : 60 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab ksqlDB — équivalent fonctionnel de la version .NET (`dotnet/BankingKsqlDBLab`).

> 💡 En Python, pas de client Kafka Streams natif fiable — mais **ksqlDB est agnostique au langage** : on pilote le moteur de stream-processing par son API REST (`/ksql`, `/query`), exactement comme le fait le client `ksqlDB.RestApi.Client` en .NET.

## 🎯 Objectifs

- **Streams ksqlDB** : `transactions` (source) → `verified_transactions` (scoring fraude par `CASE`) → `fraud_alerts` (filtrage `is_fraud=true`)
- **Tables matérialisées** : `account_balances` (SUM par compte), `hourly_stats` (fenêtre TUMBLING 1h)
- **Push queries** (`EMIT CHANGES`) : streaming temps réel en NDJSON via `POST /query`
- **Pull queries** : point-in-time lookup sur `account_balances`
- **Générateur de transactions** : produit des TXN réalistes (20 % gros montants, 10 % merchants casino/gambling)

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # Transaction, VerifiedTransaction, FraudAlert, AccountBalance
│   ├── ksql_service.py    # Client REST ksqlDB (statements + pull/push queries)
│   ├── producer.py        # TransactionProducer (générateur aléatoire)
│   └── main.py            # FastAPI + routes
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/ksql_service.py` — le client REST ksqlDB

| Appel | Endpoint | Usage |
|-------|----------|-------|
| `execute_statement(ksql)` | `POST /ksql` | DDL : CREATE/DROP STREAM/TABLE, SHOW STREAMS |
| `get_account_balance(id)` | `POST /query` | Pull query → réponse JSON (header + 1 ligne) |
| `run_push_query(ksql)` | `POST /query` (stream) | Push query → itère les `row.columns` ligne par ligne |

Le `Content-Type` est `application/vnd.ksql.v1+json` — la même version d'API que le client .NET. La réponse d'une push query est un tableau JSON **streamé** : 1ʳᵉ ligne = header (noms de colonnes), puis une ligne `{"row":{"columns":[...]}}` par événement.

### `app/producer.py` — le générateur

Miroir du `TransactionProducer` .NET : key = `account_id`, 60 % DEBIT / 40 % CREDIT, montants 10–5 010 (20 % de chance → 5 000–25 000), merchants incluant `CASINO_VEGAS` et `GAMBLING_ONLINE` (10 % forcés) → alimente les règles de détection.

## ⚙️ Configuration

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KSQLDB_URL` | `http://localhost:8088` |

## 🚀 Construire & lancer

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Docker :

```bash
docker build -t banking-ksqldb-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -e KSQLDB_URL=http://ksqldb-server:8088 \
  -p 8080:8080 banking-ksqldb-python
```

Swagger UI : <http://localhost:8080/docs>

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactionstream/initialize` | Créer les 5 streams/tables ksqlDB |
| `POST` | `/api/transactionstream/transactions` | Publier une transaction |
| `POST` | `/api/transactionstream/transactions/generate/{count}` | Générer N transactions (background, ≤500) |
| `GET` | `/api/transactionstream/verified/stream` | Push query verified_transactions (NDJSON) |
| `GET` | `/api/transactionstream/fraud/stream` | Push query fraud_alerts (NDJSON) |
| `GET` | `/api/transactionstream/account/{id}/balance` | Pull query solde d'un compte |
| `GET` | `/api/transactionstream/health` | Health check |

## 🧪 Scénarios de test

**1. Initialiser les streams :**

```bash
curl -s -X POST http://localhost:8080/api/transactionstream/initialize | jq .
# Observe les logs : DROP → CREATE transactions → verified_transactions →
# fraud_alerts → account_balances → hourly_stats (≈ 20 s)
```

**2. Générer 50 transactions et observer le stream :**

```bash
# Terminal 1 : écouter les fraudes en temps réel
curl -N http://localhost:8080/api/transactionstream/fraud/stream

# Terminal 2 : générer le trafic
curl -s -X POST http://localhost:8080/api/transactionstream/transactions/generate/50
```

**3. Pull query sur le solde :**

```bash
curl -s http://localhost:8080/api/transactionstream/account/ACC001/balance | jq .
# → {"account_id":"ACC001","balance":-1234.56,"transaction_count":7}
```

**4. Transaction frauduleuse ciblée :**

```bash
curl -s -X POST http://localhost:8080/api/transactionstream/transactions \
  -H "Content-Type: application/json" \
  -d '{"account_id":"ACC001","amount":15000,"type":"DEBIT","merchant":"CASINO_VEGAS","country":"FR","is_online":false}'
# → apparaît immédiatement dans /fraud/stream : "Large transaction detected"
```

## 🏋️ Exercices

1. Modifier le seuil `amount > 10000` → `> 5000` dans `verified_transactions` (dans `ksql_service.initialize_streams`) → re-initialize → comparer le volume de `fraud_alerts`.
2. Ajouter une colonne `is_online` au SELECT de `verified_transactions` → que faut-il changer côté modèle `VerifiedTransaction` ?
3. Requête ad-hoc : `docker exec ksqldb-server ksql http://localhost:8088` puis `SELECT * FROM hourly_stats EMIT CHANGES;` — comparer avec l'appel REST.
4. Pourquoi `account_balances` est une **TABLE** et `verified_transactions` un **STREAM** ? (clé de partition, changelog vs append-only)

## 🔧 Dépannage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| `400` sur `/initialize` | ksqlDB down ou topic absent | `docker ps | grep ksqldb`, vérifier `KSQLDB_URL` |
| Push query vide | Streams non créés ou pas de trafic | `/initialize` puis `/transactions/generate/50` |
| Balance `404` | Aucune TXN pour ce compte | Générer ou cibler ACC001–ACC005 |
| `ERR_SPDY` / coupure NDJSON | Proxy qui bufferise | `curl -N` direct, ou augmenter les timeouts |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=banking-ksqldb-python
oc start-build banking-ksqldb-python --from-dir=. --follow
oc new-app banking-ksqldb-python
oc set env deployment/banking-ksqldb-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KSQLDB_URL=http://ksqldb-svc:8088
oc create route edge banking-ksqldb-python-secure \
  --service=banking-ksqldb-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge). Le manifest `ksqldb-deployment.yaml` du module déploie le serveur ksqlDB.
