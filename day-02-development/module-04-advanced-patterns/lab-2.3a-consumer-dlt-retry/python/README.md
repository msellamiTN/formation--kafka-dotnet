# LAB 2.3A (Python) : Consumer DLT + Retry — Résilience de Consommation

## ⏱️ Durée estimée : 45 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 2.3a — équivalent fonctionnel des versions .NET (`dotnet/`) et Java (`java/`).

## 🎯 Objectifs

- **Classification des erreurs** : transiente → retry ; permanente → **DLT immédiat** (pas de retry inutile)
- **Backoff exponentiel + jitter** : 1s → 2s → 4s (×`RETRY_BACKOFF_MS`) + jitter 20 % pour éviter le thundering herd
- **`enable.auto.offset.store=false`** : `store_offsets()` appelé **uniquement après traitement** (succès ou DLT) → aucun message perdu, aucun message sauté
- **DLT** (`banking.transactions.dlq`) avec headers de diagnostic complets

> 💡 C'est le pendant "consumer" du lab 1.2c : le producer résilient retente l'envoi ; le consumer résilient retente le **traitement**, puis isole les messages vraiment empoisonnés en DLT.

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # DltMessageInfo, ConsumerStats
│   ├── kafka_service.py   # DltRetryConsumerService — tout le lab est ici
│   └── main.py            # FastAPI + routes /api/v1/*
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/kafka_service.py` — la boucle retry/DLT

```
poll → _process_with_retry
  ├─ succès                → store_offsets + commit
  ├─ erreur transiente     → backoff exponentiel + jitter, nouvelle tentative (max 3)
  ├─ erreur NON-transiente → DLT immédiat + commit (on passe au suivant)
  └─ retries épuisés       → DLT "Max retries exceeded" + commit
```

Classification (`_is_transient`) :

| Erreur | Classe | Comportement |
|--------|--------|--------------|
| `TimeoutError` | transiente | retry |
| `KafkaException` non fatale | transiente | retry |
| `NonTransientError` (JSON invalide, montant négatif, valeur vide) | permanente | **DLT immédiat** |
| Erreur Kafka fatale | permanente | DLT |

La "règle métier" (`_process_record`) simule la version .NET : valeur vide → DLT ; JSON invalide → DLT ; `amount < 0` → DLT. Pour tester le retry, injectez une exception transiente (exercice 2).

Headers DLT : `original-topic`, `original-partition`, `original-offset`, `error-reason`, `retry-count`, `consumer-group`, `failed-at`.

## ⚙️ Configuration (tout par variables d'env — comme la version .NET)

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_GROUP_ID` | `dlt-retry-consumer-group` |
| `KAFKA_AUTO_OFFSET_RESET` | `earliest` |
| `KAFKA_DLT_TOPIC` | `banking.transactions.dlq` |
| `MAX_RETRIES` | `3` |
| `RETRY_BACKOFF_MS` | `1000` |

Consumer : `enable.auto.commit=false`, `enable.auto.offset.store=false`, `session.timeout.ms=45000`, `heartbeat.interval.ms=15000`, `cooperative-sticky`.

## 🚀 Construire & lancer

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Docker :

```bash
docker build -t dlt-retry-consumer-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 dlt-retry-consumer-python
```

Swagger UI : <http://localhost:8080/docs>

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/health` | Liveness |
| `GET` | `/api/v1/stats` | Compteurs processed/retried/DLT + rebalance |
| `GET` | `/api/v1/partitions` | Partitions actuellement assignées |
| `GET` | `/api/v1/dlt/count` | Nombre de messages en DLT |
| `GET` | `/api/v1/dlt/messages` | Détail des messages en DLT |

## 🧪 Scénarios de test

**1. Message sain → traité et commité :**

```bash
curl -s -X POST http://localhost:8090/api/transactions ...   # lab 1.2a
curl -s http://localhost:8080/api/v1/stats | jq .
```

**2. Message empoisonné → DLT immédiat (montant négatif) :**

```bash
printf '{"transactionId":"TX-POISON","customerId":"C1","amount":-50,"type":1}' \
  | docker exec -i kafka kafka-console-producer \
      --bootstrap-server kafka:29092 --topic banking.transactions \
      --property parse.key=true --property key.separator=: <<< 'C1:{"transactionId":"TX-POISON","customerId":"C1","amount":-50,"type":1}'

curl -s http://localhost:8080/api/v1/dlt/messages | jq .
# → errorReason: "Validation failed: negative amount (-50.0)"
```

**3. JSON invalide → DLT :**

```bash
echo 'garbage{{{' | docker exec -i kafka kafka-console-producer \
  --bootstrap-server kafka:29092 --topic banking.transactions
# → /api/v1/dlt/messages : "Invalid JSON: ..."
```

## 🏋️ Exercices

1. Passer `MAX_RETRIES=5` et `RETRY_BACKOFF_MS=500` → observer le rythme des tentatives dans les logs.
2. Ajouter dans `_process_record` un `raise TimeoutError("db slow")` aléatoire (ex. 50 %) → observer `messagesRetried` monter puis le traitement réussir.
3. Consulter le DLT côté broker : `kafka-console-consumer --topic banking.transactions.dlq --property print.headers=true` — vérifier les 7 headers.
4. Envoyer 3 messages empoisonnés à la suite → le consumer avance-t-il ou bloque-t-il ? Pourquoi le commit se fait-il même après envoi DLT ?

## 🔧 Dépannage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| `partitions_assigned` vide | Pas de rebalance encore / broker down | Attendre l'assignation, vérifier Kafka |
| Tout part en DLT | Le producer envoie un format différent | Comparer le JSON avec `models.Transaction` des labs producer |
| Retries infinis | Erreur classée transiente à tort | Vérifier `_is_transient` — une vraie erreur métier doit lever `NonTransientError` |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=dlt-retry-consumer-python
oc start-build dlt-retry-consumer-python --from-dir=. --follow
oc new-app dlt-retry-consumer-python
oc set env deployment/dlt-retry-consumer-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_GROUP_ID=dlt-retry-consumer-group \
  KAFKA_DLT_TOPIC=banking.transactions.dlq \
  MAX_RETRIES=3 RETRY_BACKOFF_MS=1000
oc create route edge dlt-retry-consumer-python-secure \
  --service=dlt-retry-consumer-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
