# LAB 2.1A (Python) : Sérialisation & Évolution de Schéma

## ⏱️ Durée estimée : 50 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 2.1a — équivalent fonctionnel des versions .NET (`dotnet/`) et Java (`java/`).

## 🎯 Objectifs

- **Serializer typé avec validation** : `TransactionJsonSerializer` valide AVANT l'envoi → les données invalides sont rejetées côté producer (HTTP 400), jamais poussées à Kafka
- **Évolution de schéma v1 → v2** : `TransactionV2` ajoute `riskScore` et `sourceChannel` (optionnels) → compatibilité **BACKWARD** (consumer v1 lit du v2 en ignorant les champs extra) et **FORWARD** (consumer v2 lit du v1 avec champs `null`)
- **Header `schema-version`** sur chaque message → le consumer sait quel schéma lire
- **Schema Registry (Apicurio)** : endpoints REST `/apis/ccompat/v7` pour enregistrer et consulter les schémas Avro

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # Transaction (v1), TransactionV2, DTOs
│   ├── serializers.py     # Serializer/Deserializer typés avec validation
│   ├── kafka_service.py   # SerializationProducerService (2 producers)
│   ├── schema_registry.py # Client REST Apicurio /apis/ccompat/v7
│   └── main.py            # FastAPI — Transactions + SchemaRegistry routes
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/serializers.py` — le cœur du lab

`TransactionJsonSerializer.serialize(tx)` reproduit `ISerializer<Transaction>.Serialize()` :

```python
TransactionJsonSerializer.validate(tx)   # ← rejette AVANT Kafka
payload = json.dumps(tx.model_dump(by_alias=True)).encode()
```

Règles validées (identiques au .NET) : `transactionId`, `customerId`, `fromAccount`, `toAccount` requis ; `amount > 0` ; `currency` = code ISO 3 lettres.

`TransactionJsonDeserializer` (v1) ne lit que les champs v1 → les champs extra d'un message v2 sont ignorés = **BACKWARD compatibility**. `TransactionV2JsonDeserializer` (v2) lit les deux → **FORWARD compatibility**.

### `app/kafka_service.py` — deux producers

| Producer | Usage | Header `schema-version` |
|----------|-------|------------------------|
| `_typed_producer` | v1 — sérialise via `TransactionJsonSerializer` (validation) | `"1"` |
| `_raw_producer` | v2 — JSON brut avec champs optionnels | `"2"` |

### `app/schema_registry.py` — client Apicurio

Enveloppe `httpx` sur les endpoints Confluent-compatibles :

| Endpoint REST | Route FastAPI |
|---------------|---------------|
| `GET /health/ready` | `GET /api/schemaregistry/health` |
| `GET /apis/ccompat/v7/subjects` | `GET /api/schemaregistry/subjects` |
| `POST .../subjects/{s}/versions` | `POST /api/schemaregistry/schemas/register` |

### `app/avro_service.py` — pipeline Avro réel (TP M2i)

`confluent_kafka.schema_registry.avro` — l'équivalent Python de `AvroSerializer<Transaction>` (.NET) / `KafkaAvroSerializer` (Java) :

```
[0x00 magic byte][schemaId — 4 octets big-endian][payload Avro binaire]
```

Le schéma `.avsc` est **auto-enregistré** sous le sujet `banking.transactions.avro-value` à la première sérialisation — conventions de nommage Confluent (`{topic}-value`).

## ⚙️ Configuration

| Paramètre Producer | Valeur |
|--------------------|--------|
| `acks` | `all` |
| `retries` / `retry.backoff.ms` | 3 / 1000 |

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `SCHEMA_REGISTRY_URL` | `http://localhost:8081` |
| `SCHEMA_REGISTRY_SUBJECT_PREFIX` | `ebanking` |
| `KAFKA_TOPIC_AVRO` | `banking.transactions.avro` |

## 🚀 Construire & lancer

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Docker :

```bash
docker build -t ebanking-serialization-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -e SCHEMA_REGISTRY_URL=http://schema-registry:8081 \
  -p 8080:8080 ebanking-serialization-python
```

Swagger UI : <http://localhost:8080/docs>

## 📋 Endpoints

**Transactions :**

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/api/transactions` | v1 avec validation typée (200/400/500) |
| `POST` | `/api/transactions/v2` | v2 avec `riskScore`/`sourceChannel` |
| `POST` | `/api/transactions/avro` | **Avro binaire** → topic `banking.transactions.avro` |
| `POST` | `/api/transactions/avro/roundtrip` | Sérialise/désérialise en mémoire — anatomie du frame + JSON vs Avro |
| `GET` | `/api/transactions/avro/schema` | Schéma `.avsc` v1 du sujet `…-value` |
| `GET` | `/api/transactions/schema-info` | Schémas, compatibilité, headers |
| `GET` | `/api/transactions/metrics` | Compteurs v1/v2/validation/sérialisation |
| `GET` | `/health` | Health check (miroir `MapGet("/health")` .NET) |

**Schema Registry :**

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/api/schemaregistry/health` | Connectivité (503 si déconnecté) |
| `GET` | `/api/schemaregistry/config` | Type, URL, sujets filtrés par préfixe |
| `GET` | `/api/schemaregistry/subjects` | Tous les sujets |
| `GET` | `/api/schemaregistry/schemas/transactions/latest` | Schéma transactions le plus récent |
| `GET` | `/api/schemaregistry/schemas/{id}` | Schéma par ID global |
| `GET` | `/api/schemaregistry/schemas/{subject}/versions` | Versions d'un sujet |
| `POST` | `/api/schemaregistry/schemas/register` | Enregistrer v1 ou v2 |
| `POST` | `/api/schemaregistry/schemas/register-custom` | Enregistrer un schéma brut |

## 🧪 Scénarios de test

**1. Validation — transaction invalide rejetée AVANT Kafka :**

```bash
curl -s -X POST http://localhost:8080/api/transactions \
  -H "Content-Type: application/json" \
  -d '{"customerId":"C1","fromAccount":"FR76","toAccount":"FR77","amount":-50,"currency":"EUR","type":1}'
# → HTTP 400, "status": "RejectedByValidation", errorMessage: "Amount must be > 0"
```

**2. Évolution de schéma — v2 accepté, v1 toujours lisible :**

```bash
# Enregistrer les 2 versions dans le registry
curl -s -X POST http://localhost:8080/api/schemaregistry/schemas/register -d '{"version":"v1"}'
curl -s -X POST http://localhost:8080/api/schemaregistry/schemas/register -d '{"version":"v2"}'

# Publier un message v2 (avec riskScore)
curl -s -X POST http://localhost:8080/api/transactions/v2 \
  -H "Content-Type: application/json" \
  -d '{"customerId":"C1","fromAccount":"FR76","toAccount":"FR77","amount":250,"currency":"EUR","type":1,"riskScore":0.85,"sourceChannel":"mobile"}'
```

**3. Compatibilité v1 ↔ v2 :**

Un consumer v1 (labs 1.3a/b/c) peut lire les messages v2 : les champs `riskScore`/`sourceChannel` sont **ignorés**. C'est la démonstration de la compatibilité BACKWARD.

**4. Avro réel — le TP M2i « gestion des schémas » :**

```bash
# Roundtrip : anatomie du frame Confluent + comparaison JSON vs Avro
curl -s -X POST http://localhost:8080/api/transactions/avro/roundtrip \
  -H "Content-Type: application/json" \
  -d '{"transactionId":"TX-AVRO-1","customerId":"C1","fromAccount":"FR76","toAccount":"FR77","amount":250,"currency":"EUR","type":1}'
# → { "jsonBytes": 260, "avroBytes": 127, "compressionRatio": "-51%",
#     "wireFormat": { "magicByte": "0x00", "schemaId": 1, "headerHex": "00 00 00 00 01" } }
```

```bash
# Produire un vrai message Avro binaire sur banking.transactions.avro
curl -s -X POST http://localhost:8080/api/transactions/avro \
  -H "Content-Type: application/json" \
  -d '{"customerId":"C1","fromAccount":"FR76","toAccount":"FR77","amount":250,"currency":"EUR","type":1}'

# Le schéma auto-enregistré apparaît dans le registry :
curl -s http://localhost:8080/api/schemaregistry/subjects
# → [..., "banking.transactions.avro-value"]
```

## 🏋️ Exercices

1. Ajouter un champ `ipAddress` au schéma v2 (dans `TRANSACTION_V2_SCHEMA` de `main.py`) et l'enregistrer → le consumer v1 le tolère-t-il ?
2. Ajouter `ipAddress` au schéma **Avro** (`TRANSACTION_AVRO_SCHEMA`) → vérifier que le roundtrip le transporte (compatibilité Avro native).
2. Rendre `riskScore` **obligatoire** (non-nullable) dans v2 → casser la compatibilité FORWARD. Observer l'erreur côté registry.
3. Modifier `TransactionJsonSerializer.validate()` pour rejeter les montants > 100 000 → tester un rejet.

## 🔧 Dépannage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| `503` sur `/api/schemaregistry/*` | Registry non démarré | `docker compose -f docker-compose.single-node.yml up -d schema-registry` |
| `RejectedByValidation` en boucle | Champ manquant/invalide | Lire `errorMessage` → corriger le JSON |
| `500` sur `/api/transactions` | Broker injoignable | Vérifier `KAFKA_BOOTSTRAP_SERVERS` |
| `502` sur `/api/transactions/avro` | Registry down ou schéma incompatible | `GET /api/schemaregistry/health` ; vérifier le sujet `…avro-value` |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-serialization-python
oc start-build ebanking-serialization-python --from-dir=. --follow
oc new-app ebanking-serialization-python
oc set env deployment/ebanking-serialization-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  SCHEMA_REGISTRY_URL=http://schema-registry-svc:8081
oc create route edge ebanking-serialization-python-secure \
  --service=ebanking-serialization-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
