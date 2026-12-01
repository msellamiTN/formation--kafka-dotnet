# LAB 1.3A (Python) : Consumer Basique — Détection de Fraude

## ⏱️ Durée estimée : 30 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 1.3a — équivalent fonctionnel des versions .NET (`EBankingFraudDetectionAPI`) et Java (`java/`).

## 🎯 Concepts

- **Consumer group** `fraud-detection-service` avec `partition.assignment.strategy=cooperative-sticky`
- **Auto-commit** des offsets toutes les 5 s (`enable.auto.commit=true`)
- Callbacks de rééquilibrage : `on_assign` / `on_revoke` / `on_lost` (observables dans les logs et le statut)
- **Scoring de risque par règles** identique à la version .NET :

| Règle | Points |
|-------|--------|
| `amount > 10000` | +40 |
| `amount > 5000` | +20 |
| `type == 2` (PAYMENT) | +30 |
| Transaction nocturne (`hour < 6 || hour > 22`) | +15 |
| `riskScore` d'origine > 50 | +20 |

Score plafonné à 100. **Alerte si ≥ 40** ; niveaux : Low (<25), Medium (≥25), High (≥50), Critical (≥75).

## 🏗️ Structure

```
python/
├── app/
│   ├── models.py          # Transaction (consommée), FraudAlert, ConsumerMetrics
│   ├── kafka_service.py   # FraudDetectionConsumerService (thread + scoring)
│   └── main.py            # FastAPI + routes
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

## ⚙️ Configuration Consumer (miroir de la version .NET)

| Paramètre | Valeur |
|-----------|--------|
| `auto.offset.reset` | `earliest` |
| `enable.auto.commit` / `auto.commit.interval.ms` | `true` / 5000 |
| `session.timeout.ms` / `heartbeat.interval.ms` | 10000 / 3000 |
| `max.poll.interval.ms` | 300000 |
| `partition.assignment.strategy` | `cooperative-sticky` |

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_GROUP_ID` | `fraud-detection-service` |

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
docker build -t ebanking-fraud-detection-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-fraud-detection-python
```

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/api/frauddetection/alerts` | Toutes les alertes (score ≥ 40) |
| `GET` | `/api/frauddetection/alerts/high-risk` | Alertes à haut risque (score ≥ 50) |
| `GET` | `/api/frauddetection/metrics` | Messages consommés, erreurs, offsets par partition |
| `GET` | `/api/frauddetection/health` | Health (503 si consumer dégradé) |

## 🧪 Test

Produire une transaction à risque depuis le lab 1.2a (montant > 10000 → score ≥ 40) :

```bash
curl -s -X POST http://localhost:8090/api/transactions \
  -H "Content-Type: application/json" \
  -d '{"fromAccount":"FR7630001000123456789","toAccount":"FR7630001000987654321","amount":25000,"currency":"EUR","type":2,"customerId":"CUST-RISKY","riskScore":60}'

# Vérifier l'alerte côté consumer
curl -s http://localhost:8080/api/frauddetection/alerts | jq .
curl -s http://localhost:8080/api/frauddetection/metrics | jq .
```

## 🏋️ Exercices

1. **Déclencher des alertes** : envoyer des transactions > 10000€ via le lab 1.2a — vérifier `GET /api/frauddetection/alerts/high-risk`.
2. **Scoring** : modifier une règle de risque (ex. seuil de montant) dans `kafka_service.py`, relancer, comparer les résultats.
3. **Lag** : arrêter le consumer, envoyer 50 messages, relancer — observer `metrics` (lag puis rattrapage).

## 🔧 Dépannage

| Symptôme | Cause | Solution |
|----------|-------|----------|
| Aucune alerte | Topic vide ou seuil trop haut | Envoyer des transactions via le lab producer ; vérifier `metrics` |
| `GroupCoordinatorNotAvailable` | Broker pas prêt | Attendre ~15s après `compose up` |
| Rebalancing en boucle | Traitement > `max.poll.interval.ms` | Traitement rapide requis dans le poll loop |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-fraud-detection-python
oc start-build ebanking-fraud-detection-python --from-dir=. --follow
oc new-app ebanking-fraud-detection-python
oc set env deployment/ebanking-fraud-detection-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_GROUP_ID=fraud-detection-service
oc create route edge ebanking-fraud-detection-python-secure \
  --service=ebanking-fraud-detection-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
