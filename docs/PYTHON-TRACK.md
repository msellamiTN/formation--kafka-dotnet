# 🐍 Piste Python — Guide Complet

Ce guide couvre la **version Python** de tous les labs de la formation Kafka E-Banking : installation de l'environnement, structure commune du code, exécution, tests et dépannage.

Chaque lab possède un dossier `python/` contenant une implémentation **FastAPI + confluent-kafka** qui reproduit à l'identique la surface API et les concepts Kafka de la version .NET.

---

## 📋 Table des matières

- [Les 12 labs Python](#-les-12-labs-python)
- [Pourquoi cette stack](#-pourquoi-cette-stack)
- [Prérequis](#-prérequis)
- [Démarrer l'infrastructure Kafka](#-démarrer-linfrastructure-kafka)
- [Trois façons d'exécuter un lab](#-trois-façons-dexécuter-un-lab)
- [Structure commune d'un lab Python](#-structure-commune-dun-lab-python)
- [Variables d'environnement](#-variables-denvironnement)
- [Correspondances .NET ↔ Python](#-correspondances-net--python)
- [JupyterLab & Portainer](#-jupyterlab--portainer)
- [Carte des ports](#-carte-des-ports)
- [Dépannage](#-dépannage)
- [Déploiement OpenShift](#-déploiement-openshift)

---

## 🧪 Les 12 labs Python

| Lab | Dossier | Concepts Kafka | Port suggéré |
|-----|---------|----------------|--------------|
| 1.2a | `day-01-foundations/module-02-producer/lab-1.2a-producer-basic/python/` | Producer de base, delivery callbacks | 8080 |
| 1.2b | `day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/python/` | Clé de partition, ordre par client | 8080 |
| 1.2c | `day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/python/` | Retry, circuit breaker, DLQ, fallback fichier | 8080 |
| 1.3a | `day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/python/` | Consumer group, auto-commit, scoring de risque | 8080 |
| 1.3b | `day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/python/` | Rebalancing, scaling, CooperativeSticky | 8080 |
| 1.3c | `day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/python/` | Commit manuel, idempotence, DLQ | 8080 |
| 2.1a | `day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/python/` | Serializers v1/v2, Schema Registry (Apicurio) | 8080 |
| 2.2a | `day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/python/` | Idempotence, PID, exactly-once | 8080 |
| 2.2b | `day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/python/` | `transactional.id`, begin/commit/abort | 8080 |
| 2.3a | `day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/python/` | DLT, backoff exponentiel, classification erreurs | 8080 |
| M05 | `day-03-integration/module-05-kafka-streams-ksqldb/python/` | ksqlDB REST, streams/tables, push/pull queries | 8080 |
| M08 | `day-03-integration/module-08-observability/python/` | OpenTelemetry, Prometheus `/metrics` | 8080 |

> 💡 **Astuce** : pour exécuter plusieurs labs en même temps, changez le port uvicorn (`--port 8081`, `8082`, …) — la même convention que les versions .NET/Java.

---

## 🛠️ Pourquoi cette stack

| Choix | Justification |
|-------|---------------|
| **confluent-kafka 2.8.0** | Basé sur **librdkafka** — le même moteur C que `Confluent.Kafka` (.NET). Les clés de configuration sont **identiques** (`acks`, `enable.idempotence`, `partition.assignment.strategy`, `transactional.id`…) : ce que vous apprenez en .NET s'applique tel quel. |
| **FastAPI + uvicorn** | Swagger UI auto-généré sur `/docs` — la même expérience que Swashbuckle (.NET) et SpringDoc (Java). |
| **Pydantic v2** | Validation déclarative des modèles — équivalent des `DataAnnotations` C# / Jakarta Validation. |
| **Python 3.12** | Version LTS côté image Docker (`python:3.12-slim`), compatible avec toutes les dépendances épinglées. |

---

## ✅ Prérequis

| Outil | Version | Vérification |
|-------|---------|--------------|
| Docker Desktop | récent | `docker --version` |
| Docker Compose | v2 | `docker compose version` |
| Python (optionnel*) | ≥ 3.11 | `python --version` |
| Git | — | `git --version` |

\* Optionnel : vous pouvez exécuter tout le code Python **dans le conteneur `python`** de la stack Docker, sans rien installer sur votre machine (voir [option 3](#option-3--dans-le-conteneur-python-de-la-stack)).

---

## 🔥 Démarrer l'infrastructure Kafka

Tous les labs Python utilisent la même stack que les versions .NET/Java :

```bash
cd day-01-foundations/module-01-cluster/infra

# Stack single-node (recommandée pour les labs)
docker compose -f docker-compose.single-node.yml up -d

# Vérifier
docker compose -f docker-compose.single-node.yml ps
docker exec kafka kafka-topics --bootstrap-server localhost:9092 --list
```

La stack inclut désormais trois services outils :

| Service | Image | Accès |
|---------|-------|-------|
| `python` | `python:3.12` | `docker exec -it python bash` — conteneur de dev keep-alive |
| `jupyterlab` | `jupyter/base-notebook:latest` | http://localhost:8888 (token : `kafka-lab`) |
| `portainer` | `portainer/portainer-ce:lts` | https://localhost:9443 |

Tous sont sur le réseau **`bhf-kafka-network`**. Depuis un conteneur de ce réseau, le bootstrap server est **`kafka:29092`** (single-node/base) ou **`kafka1:29092,kafka2:29092,kafka3:29092`** (cluster). Depuis votre machine hôte : **`localhost:9092`**.

---

## 🚀 Trois façons d'exécuter un lab

### Option 1 — Environnement virtuel local

```bash
cd <lab>/python

python -m venv .venv
# Linux/Mac :
source .venv/bin/activate
# Windows PowerShell :
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

# Démarrer l'API
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

→ Swagger : http://localhost:8080/docs

### Option 2 — Image Docker

```bash
cd <lab>/python

docker build -t <nom-lab>-python .

# Important : joindre le réseau de la stack et pointer sur kafka:29092
docker run -d --name <nom-lab>-python \
  --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 \
  <nom-lab>-python
```

### Option 3 — Dans le conteneur `python` de la stack

Aucune installation locale nécessaire. Le dossier `infra/python/` est monté sur `/app` :

```bash
# 1. Copier le code du lab dans le dossier partagé (une fois)
cp -r day-01-foundations/module-02-producer/lab-1.2a-producer-basic/python day-01-foundations/module-01-cluster/infra/python/lab-1.2a

# 2. Entrer dans le conteneur
docker exec -it python bash

# 3. Dans le conteneur :
cd /app/lab-1.2a
pip install -r requirements.txt
export KAFKA_BOOTSTRAP_SERVERS=kafka:29092
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

---

## 📁 Structure commune d'un lab Python

```
python/
├── app/
│   ├── __init__.py
│   ├── models.py          # Modèles Pydantic (JSON camelCase, comme les DTO .NET)
│   ├── kafka_service.py   # Producer/Consumer confluent-kafka + logique métier
│   └── main.py            # Application FastAPI : lifespan + routes
├── deployment/
│   └── openshift-deployment.yaml   # Manifest OpenShift (miroir de java/)
├── requirements.txt       # Dépendances épinglées
├── Dockerfile             # python:3.12-slim + uvicorn :8080
├── .dockerignore
└── README.md              # Guide pas-à-pas spécifique au lab
```

**`requirements.txt` standard :**

```txt
fastapi==0.115.6
uvicorn==0.32.1
confluent-kafka==2.8.0
pydantic==2.10.4
```

*(+ `httpx` pour le lab 2.1a / module-05 ; `opentelemetry-*` et `prometheus-client` pour module-08.)*

---

## 🔧 Variables d'environnement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Brokers Kafka (utiliser `kafka:29092` dans un conteneur du réseau) |
| `KAFKA_TOPIC` | `banking.transactions` | Topic principal |
| `KAFKA_CLIENT_ID` / `KAFKA_GROUP_ID` | dépend du lab | Identité producer / consumer group |
| `KAFKA_SCHEMA_REGISTRY_URL` | `http://localhost:8081` | (lab 2.1a) Apicurio Registry |
| `KSQLDB_URL` | `http://localhost:8088` | (module-05) endpoint ksqlDB |

---

## 🔀 Correspondances .NET ↔ Python

Le tableau ci-dessous vous permet de **comparer les deux implémentations ligne à ligne** :

| .NET (`Confluent.Kafka`) | Python (`confluent-kafka`) |
|--------------------------|----------------------------|
| `ProducerBuilder<TKey,TValue>` + `Build()` | `Producer({...})` |
| `ProduceAsync(topic, msg)` | `producer.produce(topic, key, value, headers, callback)` + `poll(0)` |
| `DeliveryResult` | objet `msg` du delivery callback |
| `Flush(timeout)` | `producer.flush(timeout)` |
| `ConsumerBuilder` + `Build()` | `Consumer({...})` |
| `Consume(ct)` | `consumer.poll(timeout)` |
| `Commit()` / `StoreOffset()` | `consumer.commit()` / `consumer.store_offsets(msg)` |
| `EnableAutoCommit = false` | `'enable.auto.commit': False` |
| `PartitionAssignmentStrategy.CooperativeSticky` | `'partition.assignment.strategy': 'cooperative-sticky'` |
| `EnableIdempotence = true` | `'enable.idempotence': True` |
| `InitTransactions/BeginTransaction/CommitTransaction` | `init_transactions()` / `begin_transaction()` / `commit_transaction()` |
| `IHostedService` / `BackgroundService` | boucle dans `asyncio.create_task(...)` au `lifespan` FastAPI |
| `Program.cs` + Controllers | `main.py` (app + routes) |
| DTO + DataAnnotations | modèle Pydantic + `Field(alias="camelCase")` |

---

## 📓 JupyterLab & Portainer

**JupyterLab** (http://localhost:8888) — idéal pour expérimenter les scripts Kafka en interactif :

```python
# Dans un notebook (le conteneur jupyterlab est sur bhf-kafka-network)
!pip install confluent-kafka
from confluent_kafka import Producer
p = Producer({"bootstrap.servers": "kafka:29092"})
p.produce("test", key="k1", value="hello")
p.flush()
```

- Token d'accès : `kafka-lab` (fixe dans le compose ; `docker logs jupyterlab` sinon)
- Notebooks persistés dans `day-01-foundations/module-01-cluster/infra/notebooks/`

**Portainer** (https://localhost:9443) — gestion visuelle des conteneurs (logs, stats, restart, shell in-container). Acceptez le certificat auto-signé au premier accès.

---

## 🗺️ Carte des ports

| Port | Service |
|------|---------|
| 9092 | Kafka (hôte, single-node) |
| 29092 | Kafka (interne réseau `bhf-kafka-network`) |
| 8080 | APIs des labs (.NET / Java / Python) |
| 8081 | Apicurio Schema Registry |
| 8088 | ksqlDB |
| 8888 | JupyterLab |
| 9090 | Prometheus (module-08) |
| 9443 | Portainer (HTTPS) |

---

## 🩺 Dépannage

| Symptôme | Cause probable | Solution |
|----------|----------------|----------|
| `KafkaError{code=TRANSPORT}` ou timeout | L'app pointe sur `localhost:9092` depuis un conteneur | `KAFKA_BOOTSTRAP_SERVERS=kafka:29092` dans un conteneur ; `localhost:9092` seulement depuis l'hôte |
| `pip install confluent-kafka` échoue | Python trop récent sans wheel (ex. 3.14) | Utiliser Python 3.12/3.13, ou l'option Docker |
| Consumer ne reçoit rien | Topic vide ou mauvais `group.id` | Vérifier `kafka-topics --list`, envoyer un message d'abord |
| `GroupCoordinatorNotAvailable` | Broker pas prêt | Attendre ~15s après `compose up`, vérifier `docker logs kafka` |
| `ModuleNotFoundError: app` | uvicorn lancé au mauvais endroit | Lancer depuis le dossier `python/` : `uvicorn app.main:app` |
| Port 8080 déjà utilisé | Un autre lab tourne | `uvicorn ... --port 8081` |
| Rebalancing infini | `poll()` trop lent / traitement > `max.poll.interval.ms` | Réduire la durée de traitement ou augmenter `max.poll.interval.ms` |

---

## ☸️ Déploiement OpenShift

Chaque `python/` contient `deployment/openshift-deployment.yaml` (miroir du manifest `java/`). Déploiement standard :

```bash
# Build depuis la source (Python 3.12 UBI)
oc new-build python:3.12-ubi8 --binary=true --name=<app-name>
oc start-build <app-name> --from-dir=./python --follow

# Déployer
oc apply -f python/deployment/openshift-deployment.yaml
oc expose svc/<app-name>
```

Les mêmes variables `KAFKA_*` s'appliquent — pointez sur le service Kafka du cluster OpenShift (ex. `kafka-svc:9092`).

---

## 📚 Lecture recommandée

1. **Lab 1.2a** → `python/README.md` : premier producer, delivery callbacks
2. **Lab 1.3a** → consumer + scoring de risque, le poll loop complet
3. **Lab 1.3c** → le lab de référence : commit manuel + DLQ (format de doc enrichi utilisé pour tous les labs suivants)
4. **Lab 2.2b** → transactions Kafka, exactly-once de bout en bout
