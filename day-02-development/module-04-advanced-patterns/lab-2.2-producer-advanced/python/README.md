# LAB 2.2A (Python) : Producer Idempotent — Déduplication Broker

## ⏱️ Durée estimée : 40 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 2.2a — équivalent fonctionnel des versions .NET (`dotnet/`) et Java (`java/`).

## 🎯 Objectifs

- **`enable.idempotence=true`** : le broker assigne un **PID** (Producer ID) unique et suit des **numéros de séquence** par partition → un message retenté est **dédupliqué silencieusement**
- Contraintes **imposées** par l'idempotence : `acks=all`, `max.in.flight ≤ 5`, retries infinis
- Comparaison côte à côte avec un producer non-idempotent (`acks=1`, retries=3) → **risque de doublon** quand l'ACK se perd après l'écriture broker

> 💡 Le scénario de doublon : le broker écrit le message, mais l'ACK réseau se perd → le producer retente → **sans idempotence**, le broker écrit une 2ᵉ copie. Avec l'idempotence, le broker reconnaît le couple `(PID, seq)` et refuse le doublon.

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # Transaction, BatchRequest, ProduceResultDto, ProducerMetrics
│   ├── kafka_service.py   # IdempotentProducerService + NonIdempotentProducerService
│   └── main.py            # FastAPI + routes de comparaison
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/kafka_service.py` — deux producers, une seule différence

| Réglage | Idempotent | Non-idempotent |
|---------|-----------|----------------|
| `enable.idempotence` | **`true`** | `false` |
| `acks` | `all` (forcé) | `1` (leader) |
| `max.in.flight.requests.per.connection` | 5 | 5 |
| `retries` | `2147483647` (forcé) | 3 |
| Risque de doublon | **NONE** | **YES** au retry |

Chaque envoi ajoute les headers `producer-type` et `enable-idempotence` au message pour traçabilité.

### `app/main.py` — l'API

| Route | Rôle |
|-------|------|
| `POST /api/transactions/idempotent` | Envoi via le producer idempotent |
| `POST /api/transactions/non-idempotent` | Envoi via le producer non-idempotent |
| `POST /api/transactions/batch` | N transactions via **les deux** → compteurs comparés |
| `GET /api/transactions/metrics` | Métriques des deux producers |
| `GET /api/transactions/compare` | Tableau de comparaison des configs |

## ⚙️ Configuration

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |

## 🚀 Construire & lancer

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Docker :

```bash
docker build -t ebanking-idempotent-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-idempotent-python
```

Swagger UI : <http://localhost:8080/docs>

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactions/idempotent` | Envoi idempotent (PID + séquence) |
| `POST` | `/api/transactions/non-idempotent` | Envoi non-idempotent |
| `POST` | `/api/transactions/batch` | Batch via les deux (`{count, customerId}`) |
| `GET` | `/api/transactions/metrics` | Compteurs + derniers messages |
| `GET` | `/api/transactions/compare` | Tableau comparatif des configs |
| `GET` | `/health` | Health check (miroir `MapGet("/health")` .NET) |

## 🧪 Scénarios de test

**1. Comparer les configs :**

```bash
curl -s http://localhost:8080/api/transactions/compare | jq .
```

**2. Batch côte à côte :**

```bash
curl -s -X POST http://localhost:8080/api/transactions/batch \
  -H "Content-Type: application/json" \
  -d '{"count":10,"customerId":"CUST-CMP"}' | jq '{idempotent: .idempotent.produced, nonIdempotent: .nonIdempotent.produced}'
```

**3. Observer le PID dans les logs** : au premier envoi, librdkafka log l'assignation du `ProducerId` — chercher `PID`/`ProducerId` dans la sortie du producer idempotent.

**4. Consommer le topic** et vérifier les headers `producer-type` :

```bash
docker exec kafka kafka-console-consumer --bootstrap-server kafka:29092 \
  --topic banking.transactions --from-beginning \
  --property print.headers=true --max-messages 4
```

## 🏋️ Exercices

1. Mettre `enable.idempotence=true` **sans** `acks=all` dans le producer non-idempotent → que dit librdkafka au démarrage ? (l'idempotence force les réglages)
2. Simuler une perte d'ACK : couper le réseau du container entre écriture et ACK → compter les doublons côté consumer pour chaque producer.
3. Comparer le débit : batch de 100 sur chaque endpoint → le surcoût de l'idempotence est-il visible ?

## 🔧 Dépannage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| `Failed` sur les 2 endpoints | Broker injoignable | Vérifier `KAFKA_BOOTSTRAP_SERVERS` |
| Erreur config au démarrage | Combinaison invalide (ex. idempotence + acks=0) | L'idempotence impose `acks=all`, `retries>0` |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-idempotent-python
oc start-build ebanking-idempotent-python --from-dir=. --follow
oc new-app ebanking-idempotent-python
oc set env deployment/ebanking-idempotent-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 KAFKA_TOPIC=banking.transactions
oc create route edge ebanking-idempotent-python-secure \
  --service=ebanking-idempotent-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
