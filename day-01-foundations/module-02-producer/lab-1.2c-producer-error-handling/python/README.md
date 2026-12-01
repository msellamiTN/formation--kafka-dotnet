# LAB 1.2C (Python) : Producer Résilient — Retry, Circuit Breaker & DLQ

## ⏱️ Durée estimée : 45 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 1.2c — équivalent fonctionnel des versions .NET (`EBankingResilientProducerAPI`) et Java (`java/`).

## 🎯 Concepts

- **Retry avec backoff exponentiel** (1s → 2s → 4s) pour les erreurs **transitoires** : `Local_Transport`, `Local_TimedOut`, `NotEnoughReplicas`, `LeaderNotAvailable`, `RequestTimedOut`
- **Erreurs permanentes** → DLQ immédiate (`banking.transactions.dlq`) avec headers de diagnostic (`original-topic`, `error-code`, `error-message`, `transaction-id`, `error-timestamp`)
- **Circuit breaker** : ouvert après **5 échecs consécutifs**, les messages partent direct en DLQ ; fermeture automatique après **1 minute**
- **Fallback fichier local** (`fallback/failed-tx-*.json`) si la DLQ elle-même échoue
- Métriques temps réel : produits / échoués / DLQ / sauvés en fichier / taux de succès

## 🏗️ Structure

```
python/
├── app/
│   ├── models.py          # Transaction, TransactionResult, ProducerMetrics
│   ├── kafka_service.py   # ResilientKafkaProducerService (retry + CB + DLQ + fallback)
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
| `request.timeout.ms` | 10000 |
| `linger.ms` / `batch.size` | 10 / 16384 |
| `compression.type` | `snappy` |

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_DLQ_TOPIC` | `banking.transactions.dlq` |
| `KAFKA_CLIENT_ID` | `ebanking-resilient-producer` |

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
docker build -t ebanking-resilient-producer-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-resilient-producer-python
```

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactions` | Publier (201 publié / 202 DLQ / 500 échec) |
| `POST` | `/api/transactions/batch` | Lot avec compteurs success/DLQ/failed |
| `GET` | `/api/transactions/metrics` | Métriques : erreurs, DLQ, circuit breaker, success rate |
| `GET` | `/api/transactions/health` | Health (Degraded si circuit OPEN) |
| `GET` | `/api/transactions/{id}` | Statut (placeholder) |
| `POST` | `/api/transactions/simulate-failure?errorCode=Local_Transport` | Simuler une panne Kafka |
| `POST` | `/api/transactions/reset-circuit-breaker` | Réinitialiser le circuit breaker |

## 🧪 Scénarios de test

**1. Ouvrir le circuit breaker :**

```bash
# 5 échecs simulés → circuit OPEN
for i in 1 2 3 4 5; do
  curl -s -X POST "http://localhost:8080/api/transactions/simulate-failure?errorCode=Local_Transport" \
    -H "Content-Type: application/json" \
    -d '{"fromAccount":"FR7630001000123456789","toAccount":"FR7630001000987654321","amount":50,"type":1,"customerId":"CUST-TEST"}'
done
curl -s http://localhost:8080/api/transactions/health | jq .
# → "status": "Degraded", "circuitBreaker": "OPEN"
```

**2. Pendant que le circuit est ouvert**, les nouvelles transactions partent direct en DLQ :

```bash
curl -s -X POST http://localhost:8080/api/transactions \
  -H "Content-Type: application/json" \
  -d '{"fromAccount":"FR7630001000123456789","toAccount":"FR7630001000987654321","amount":75,"type":1,"customerId":"CUST-TEST"}'
# → HTTP 202, "status": "SentToDLQ"
```

**3. Reset et vérifier les métriques :**

```bash
curl -s -X POST http://localhost:8080/api/transactions/reset-circuit-breaker
curl -s http://localhost:8080/api/transactions/metrics | jq .
```

**4. Panne réelle** : stopper le broker (`docker stop kafka`) puis publier → observer retries (1s/2s/4s) puis DLQ, puis circuit OPEN au bout de 5 échecs.

## 🏋️ Exercices

1. **Circuit breaker** : appeler `POST /api/transactions/simulate-failure`, envoyer 5 transactions, observer le passage en `OPEN` puis le rejet immédiat des messages suivants.
2. **Fallback fichier** : pendant l'échec simulé, vérifier que les messages atterrissent dans le fichier de fallback (voir logs / réponse JSON `fallback`).
3. **DLQ** : consulter `GET /api/transactions/dlq` après des échecs — inspecter les headers d'erreur.

## 🔧 Dépannage

| Symptôme | Cause | Solution |
|----------|-------|----------|
| Circuit `OPEN` en permanence | Échec simulé actif ou broker down | `POST /api/transactions/reset-circuit-breaker` ou vérifier Kafka |
| Messages perdus | Fallback désactivé | Vérifier `FALLBACK_FILE_PATH` et le volume du conteneur |
| Retries infinis | `MAX_RETRIES` trop élevé | Réduire `MAX_RETRIES` (défaut 3) |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-resilient-producer-python
oc start-build ebanking-resilient-producer-python --from-dir=. --follow
oc new-app ebanking-resilient-producer-python
oc set env deployment/ebanking-resilient-producer-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_DLQ_TOPIC=banking.transactions.dlq
oc create route edge ebanking-resilient-producer-python-secure \
  --service=ebanking-resilient-producer-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
