# MODULE 08 (Python) : Observabilité — Tracing & Métriques

## ⏱️ Durée estimée : 45 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du module observability — équivalent fonctionnel de la version .NET (`dotnet/`).

## 🎯 Objectifs

Le consumer **DLT-retry du lab 2.3a**, instrumenté de bout en bout :

- **Tracing OpenTelemetry** : span `process_message` par message (attributs `kafka.topic`, `kafka.partition`, `kafka.offset`, `message.key`) + span enfant `send_to_dlt` (attributs `dlt.topic`, `original.*`, `error.reason`, `retry.attempts`)
- **Métriques Prometheus** : 4 counters exposés sur `/metrics` (format texte standard)
- **API REST identique** au lab 2.3a : stats, partitions, DLT

> 💡 Équivalences : `ActivitySource`/`Meter` (.NET) → `trace.get_tracer`/`prometheus_client` (Python). `UseOpenTelemetryPrometheusScrapingEndpoint()` → route `GET /metrics` renvoyant `generate_latest()`.

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # DltMessageInfo, ConsumerStats
│   ├── telemetry.py       # TracerProvider OTel + counters Prometheus
│   ├── kafka_service.py   # ObservableDltConsumerService (DLT-retry + spans + metrics)
│   └── main.py            # FastAPI + /metrics + /api/v1/*
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/telemetry.py` — la plomberie d'observabilité

```python
MESSAGES_PROCESSED = Counter("messages_processed", "...")
# ... 4 counters, mêmes noms que le Meter .NET "Ebanking.Metrics"

provider = TracerProvider(resource=Resource.create({
    "service.name": "Ebanking.Metrics",
    "deployment.environment": "openshift-sandbox",
    "service.instance.id": <hostname>,
}))
# + OTLPSpanExporter si OTEL_EXPORTER_OTLP_ENDPOINT est défini
```

### `app/kafka_service.py` — le consumer instrumenté

Chaque message est enveloppé dans un span :

```python
with self._tracer.start_as_current_span("process_message") as span:
    span.set_attribute("kafka.topic", msg.topic())
    span.set_attribute("kafka.partition", msg.partition())
    span.set_attribute("kafka.offset", msg.offset())
    span.set_attribute("message.key", key)
    success = self._process_with_retry(msg)
```

→ dans Jaeger/Tempo, chaque trace montre la chaîne `process_message → send_to_dlt` avec les offsets exacts — **le rêve d'un SRE pour tracer un message empoisonné**.

## ⚙️ Configuration

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_GROUP_ID` | `dlt-retry-consumer-group` |
| `KAFKA_DLT_TOPIC` | `banking.transactions.dlq` |
| `MAX_RETRIES` | `3` |
| `RETRY_BACKOFF_MS` | `1000` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | *(unset → tracing local uniquement)* |

## 🚀 Construire & lancer

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Docker :

```bash
docker build -t observability-consumer-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 observability-consumer-python
```

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/metrics` | **Scraping Prometheus** (format texte) |
| `GET` | `/health` | Liveness |
| `GET` | `/api/v1/stats` | Compteurs du consumer |
| `GET` | `/api/v1/partitions` | Partitions assignées |
| `GET` | `/api/v1/dlt/count` | Compteur DLT |
| `GET` | `/api/v1/dlt/messages` | Détail des messages DLT |

## 🧪 Scénarios de test

**1. Voir les métriques Prometheus :**

```bash
# Générer du trafic (lab 1.2a) puis scraper
curl -s http://localhost:8080/metrics | grep -E "messages_processed|messages_retried|messages_dlt|processing_errors"
```

**2. Scraping par le Prometheus du module :**

Le `docker-compose.module.yml` du module inclut Prometheus + Grafana. Ajouter la cible dans `prometheus/prometheus.yml` :

```yaml
- job_name: 'python-consumer'
  static_configs:
    - targets: ['host.docker.internal:8080']
```

**3. Traces :** avec `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318` (OTel Collector) ou Jaeger — chaque message empoisonné produit la trace `process_message → send_to_dlt` avec `error.reason`.

## 🏋️ Exercices

1. Ajouter un **Histogram** `processing_duration_seconds` autour de `_process_record` → visualiser p99 dans Grafana.
2. Ajouter un attribut `customer.id` au span `process_message` (extraire `customerId` du JSON) → filtrer les traces par client.
3. Créer un dashboard Grafana : `rate(messages_dlt[5m])` + `messages_retried` — définir une alerte si `rate(messages_dlt) > 0.1`.
4. Comparer les counters `/metrics` avec `/api/v1/stats` — pourquoi deux sources ? (Prometheus = séries temporelles, stats = état instantané)

## 🔧 Dépannage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| `/metrics` vide de nos counters | Aucun message traité encore | Générer du trafic |
| Pas de traces dans Jaeger | `OTEL_EXPORTER_OTLP_ENDPOINT` non défini ou mauvais port | OTLP/HTTP = port **4318** (pas 4317 gRPC) |
| Counters dupliqués | Double import du module | `prometheus_client` utilise un registry global — ne pas re-importer sous un autre nom |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=observability-consumer-python
oc start-build observability-consumer-python --from-dir=. --follow
oc new-app observability-consumer-python
oc set env deployment/observability-consumer-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_GROUP_ID=dlt-retry-consumer-group \
  KAFKA_DLT_TOPIC=banking.transactions.dlq \
  OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
oc create route edge observability-consumer-python-secure \
  --service=observability-consumer-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` — inclut les annotations `prometheus.io/scrape` pour le scraping automatique.
