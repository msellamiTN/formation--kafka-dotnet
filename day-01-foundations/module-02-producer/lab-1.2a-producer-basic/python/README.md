# LAB 1.2A (Python) : Producer Basique — API E-Banking Transactions

## ⏱️ Durée estimée : 30 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

## 🏦 Contexte E-Banking

Dans une banque, chaque transaction (virement, paiement, transfert) doit être **publiée sur Kafka** pour être consommée par d'autres services (fraude, audit, reporting). Ce lab implémente une API REST **FastAPI** qui produit des transactions sur le topic `banking.transactions`.

Cette version Python est l'équivalent fonctionnel des versions **.NET** (`EBankingProducerAPI`) et **Java** (`java/`) : mêmes endpoints, même configuration producer, même format JSON camelCase.

## 🎯 Objectifs

À la fin de ce lab, vous serez capable de :

1. Créer un **Producer Kafka** dans une API FastAPI
2. Configurer un `Producer` confluent-kafka (acks, idempotence, linger, batch)
3. Sérialiser des objets Pydantic en JSON camelCase pour Kafka
4. Envoyer des messages avec **headers** et **clé de partitionnement**
5. Exploiter les métadonnées de livraison (partition, offset, timestamp)
6. Exposer des endpoints REST documentés via Swagger UI (`/docs`)

---

## 📊 Architecture

```mermaid
flowchart LR
    subgraph API["🚀 FastAPI (Python)"]
        C["⚙️ POST /api/transactions"]
        S["📦 KafkaProducerService"]
        P["📋 confluent-kafka Producer"]
    end

    subgraph Kafka["🔥 Kafka"]
        T["📋 banking.transactions"]
    end

    subgraph Consumer["📥 Module 03 (plus tard)"]
        FD["🔍 Fraud Detection"]
        AU["📊 Audit"]
        BL["💰 Balance"]
    end

    C --> S
    S --> P
    P --> T
    T --> FD
    T --> AU
    T --> BL

    style API fill:#e8f5e8,stroke:#388e3c
    style Kafka fill:#fff3e0,stroke:#f57c00
    style Consumer fill:#e3f2fd,stroke:#1976d2
```

---

## 🏗️ Structure du Projet

```
python/
├── app/
│   ├── __init__.py
│   ├── models.py          # Transaction, TransactionType, TransactionStatus (Pydantic)
│   ├── kafka_service.py   # KafkaProducerService (confluent-kafka / librdkafka)
│   └── main.py            # Application FastAPI + routes
├── deployment/
│   └── openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
├── .dockerignore
└── README.md
```

---

## 📋 Prérequis

- Cluster Kafka démarré (voir `../../module-01-cluster/infra`) — par défaut `localhost:9092`
- Topic `banking.transactions` créé :

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 \
  --create --if-not-exists \
  --topic banking.transactions \
  --partitions 6 \
  --replication-factor 1
```

- **Python 3.12+** (local) ou Docker

---

## 📦 Dépendances (`requirements.txt`)

| Package | Rôle | Équivalent .NET |
|---------|------|-----------------|
| `fastapi` | Framework API REST + Swagger UI auto (`/docs`) | ASP.NET Core + Swashbuckle |
| `uvicorn[standard]` | Serveur ASGI | Kestrel |
| `confluent-kafka` | Client Kafka basé sur **librdkafka** (même moteur que `Confluent.Kafka`) | `Confluent.Kafka` |
| `pydantic` | Modèles + validation (équivalent DataAnnotations) | `System.ComponentModel.DataAnnotations` |

---

## ⚙️ Configuration Producer

Les paramètres sont identiques à la version .NET pour observer les mêmes comportements :

| Paramètre confluent-kafka | Équivalent .NET | Valeur | Impact |
|---------------------------|-----------------|--------|--------|
| `acks=all` | `Acks.All` | all | Attente de tous les ISR — transactions financières |
| `enable.idempotence` | `EnableIdempotence` | true | Déduplication côté broker |
| `retries` | `MessageSendMaxRetries` | 3 | Résilience |
| `retry.backoff.ms` | `RetryBackoffMs` | 1000 | Délai entre tentatives |
| `linger.ms` | `LingerMs` | 10 | Délai d'accumulation pour le batching |
| `batch.size` | `BatchSize` | 16384 | Taille max d'un batch par partition |
| `compression.type` | `CompressionType.Snappy` | snappy | Compression des batches |

Variables d'environnement :

| Variable | Défaut | Description |
|----------|--------|-------------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Adresse des brokers |
| `KAFKA_TOPIC` | `banking.transactions` | Topic cible |
| `KAFKA_CLIENT_ID` | `ebanking-producer-api` | Client ID du producer |
| `PORT` | `8080` | Port d'écoute (Dockerfile) |

---

## 🚀 Déploiement

### Développement Local

#### 1. Créer un environnement virtuel et installer les dépendances

```bash
cd python

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
```

#### 2. Démarrer l'application

```bash
uvicorn app.main:app --reload --port 8080
```

#### 3. Tester l'API

Swagger UI : **<http://localhost:8080/docs>**

```bash
# Health check
curl http://localhost:8080/api/transactions/health

# Créer une transaction
curl -X POST http://localhost:8080/api/transactions \
  -H "Content-Type: application/json" \
  -d '{
    "fromAccount": "FR7630001000123456789",
    "toAccount": "FR7630001000987654321",
    "amount": 1500.00,
    "currency": "EUR",
    "type": 1,
    "description": "Virement mensuel",
    "customerId": "CUST-001",
    "riskScore": 5
  }'
```

**Réponse attendue (201 Created)** :

```json
{
  "transactionId": "a1b2c3d4-...",
  "status": "Processing",
  "kafkaPartition": 3,
  "kafkaOffset": 0,
  "timestamp": "2026-02-08T22:00:00Z"
}
```

### Docker

```bash
cd python
docker build -t ebanking-producer-basic-python .

# Kafka sur la machine hôte (stack docker-compose infra)
docker run --rm -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=host.docker.internal:9092 \
  ebanking-producer-basic-python

# Ou dans le réseau du stack Kafka
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  ebanking-producer-basic-python
```

### Conteneur Python du stack infra

Le stack `module-01-cluster/infra` fournit un conteneur `python` prêt à l'emploi :

```bash
docker exec -it python bash
pip install fastapi uvicorn confluent-kafka
cd /app   # dossier monté : infra/python
```

### OpenShift Sandbox

#### 1. Build et déploiement (S2I binaire)

```bash
cd lab-1.2a-producer-basic/python

oc new-build python:3.12-ubi9 --binary=true --name=ebanking-producer-basic-python
oc start-build ebanking-producer-basic-python --from-dir=. --follow
oc new-app ebanking-producer-basic-python
```

#### 2. Variables d'environnement et route

```bash
oc set env deployment/ebanking-producer-basic-python \
  PORT=8080 \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions

oc create route edge ebanking-producer-basic-python-secure \
  --service=ebanking-producer-basic-python --port=8080-tcp
```

#### 3. Vérifier

```bash
URL=$(oc get route ebanking-producer-basic-python-secure -o jsonpath='{.spec.host}')

curl -k "https://$URL/api/transactions/health"
curl -k -X POST "https://$URL/api/transactions" \
  -H "Content-Type: application/json" \
  -d '{"fromAccount":"FR7630001000123456789","toAccount":"FR7630001000987654321","amount":1500.00,"currency":"EUR","type":1,"description":"Test","customerId":"CUST-001"}'
```

> Alternative : appliquer le manifeste `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).

---

## 🧪 Scénarios de Test

### Batch de transactions

```bash
curl -X POST http://localhost:8080/api/transactions/batch \
  -H "Content-Type: application/json" \
  -d '[
    {"fromAccount":"FR7630001000111111111","toAccount":"FR7630001000222222222","amount":50.00,"currency":"EUR","type":2,"description":"Abonnement Netflix","customerId":"CUST-001"},
    {"fromAccount":"FR7630001000333333333","toAccount":"FR7630001000444444444","amount":120.00,"currency":"EUR","type":2,"description":"Assurance auto","customerId":"CUST-001"},
    {"fromAccount":"FR7630001000555555555","toAccount":"GB29NWBK60161331926819","amount":5000.00,"currency":"EUR","type":6,"description":"Transfert international","customerId":"CUST-003","riskScore":75}
  ]'
```

**📖 Concepts observés** :
- La clé du message = `transactionId` → partitionnement **déterministe** (même clé → même partition)
- Chaque message reçoit un **offset séquentiel** dans sa partition
- Le batch n'est **pas atomique** : chaque message est produit indépendamment
- Les **headers** (`correlation-id`, `event-type`, `source`, `customer-id`, `transaction-type`) sont visibles dans Kafka UI

### Vérification dans Kafka

**Kafka UI** : <http://localhost:8080> → Topics → `banking.transactions` → Messages

**CLI** :

```bash
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic banking.transactions \
  --from-beginning \
  --max-messages 10
```

---

## 📋 Endpoints API

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactions` | Créer une transaction et la publier sur Kafka |
| `POST` | `/api/transactions/batch` | Publier un lot de transactions |
| `GET` | `/api/transactions/{id}` | Statut d'une transaction (placeholder) |
| `GET` | `/api/transactions/health` | Health check |
| `GET` | `/docs` | Swagger UI (OpenAPI) |

---

## 🔍 Différences .NET / Java / Python

| Aspect | .NET | Java | Python |
|--------|------|------|--------|
| Client Kafka | `Confluent.Kafka` | `spring-kafka` | `confluent-kafka` |
| Moteur sous-jacent | librdkafka | clients Java natifs | **librdkafka** (identique à .NET) |
| Envoi | `ProduceAsync()` | `KafkaTemplate.send()` | `produce()` + `flush()` (callback `on_delivery`) |
| Modèle | `DataAnnotations` | Bean Validation | `pydantic.Field` |
| Swagger | Swashbuckle | springdoc | **natif FastAPI** (`/docs`) |

> **Note** : `confluent-kafka-python` invoque les callbacks de livraison pendant `poll()`/`flush()`. Le service encapsule l'envoi dans un `ThreadPoolExecutor` + `threading.Event` pour offrir une API `async` compatible FastAPI, avec le comportement synchrone de `ProduceAsync` en .NET.

---

## 🚨 Troubleshooting

- **`Kafka delivery timeout` / `RuntimeError: Broker transport failure`** : vérifier que Kafka tourne (`docker ps`) et que `KAFKA_BOOTSTRAP_SERVERS` est correct (`localhost:9092` en local, `kafka:29092` dans le réseau Docker, `kafka-svc:9092` sur OpenShift).
- **`ModuleNotFoundError: confluent_kafka`** : `pip install -r requirements.txt` dans le venv.
- **Port 8080 occupé** : `uvicorn app.main:app --port 8081`.
- **Sandbox — `Coordinator load in progress`** : attendre quelques minutes ou mettre `"acks": "1"` et `"enable.idempotence": False` dans `kafka_service.py`.
