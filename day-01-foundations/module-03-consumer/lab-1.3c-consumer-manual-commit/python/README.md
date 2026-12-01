# LAB 1.3C (Python) : Commit Manuel — Audit & Compliance

## ⏱️ Durée estimée : 45 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 1.3c — équivalent fonctionnel des versions .NET (`EBankingAuditAPI`) et Java (`java/`).

## 🎯 Objectifs

Ce lab démontre le **commit manuel des offsets** — indispensable quand un consumer ne doit **jamais perdre** un message (audit, compliance, paiements) :

- `enable.auto.commit=false` → **l'application décide** quand commiter
- `store_offsets()` après chaque message traité + `commit()` **toutes les 10 messages**
- Commit **avant révocation** de partitions (rebalance) et **au shutdown**
- Journal d'audit **idempotent** (clé = `transactionId`) → les doublons sont détectés, pas re-traités
- Échec après 3 tentatives → **DLQ** avec headers de diagnostic

> 💡 Différence clé avec l'auto-commit : un crash entre deux commits ne perd rien — les offsets non commités sont simplement **re-lus** au redémarrage, et l'idempotence absorbe les doublons.

## 📁 Anatomie du code

```
python/
├── app/
│   ├── models.py          # Modèles Pydantic
│   ├── kafka_service.py   # Le consumer — TOUT le cœur du lab est ici
│   └── main.py            # FastAPI + routes REST
├── deployment/openshift-deployment.yaml
├── requirements.txt
├── Dockerfile
└── README.md
```

### `app/models.py` — les modèles

| Classe | Rôle |
|--------|------|
| `Transaction` | Le message JSON produit par les labs producer (désérialisé depuis `msg.value()`) |
| `AuditRecord` | L'enregistrement d'audit persisté (partition, offset, groupe, tentatives) |
| `DlqMessage` | Métadonnées d'un message envoyé en DLQ |
| `AuditMetrics` | Compteurs exposés par `/api/audit/metrics` |

`CamelModel` génère les alias camelCase (`transactionId`, `fromAccount`…) → le JSON produit/consommé est **identique** aux versions .NET et Java.

### `app/kafka_service.py` — le consumer à commit manuel

```python
"enable.auto.commit": False,   # ★ LE point du lab : pas de commit automatique
```

La boucle de consommation (`_run`) fait, dans l'ordre :

1. `consumer.poll(1.0)` → lit un message
2. `_process_with_retry(msg)` → désérialise, vérifie l'idempotence, écrit l'audit (3 tentatives max, backoff 1s→2s)
3. `consumer.store_offsets(msg)` → mémorise l'offset **après** traitement réussi *ou* envoi en DLQ
4. `consumer.commit()` → toutes les **10 messages**, dans `on_revoke` (avant de perdre les partitions), et en `finally` (au shutdown)

Équivalents .NET → Python :

| C# `Confluent.Kafka` | Python `confluent_kafka` |
|---------------------|--------------------------|
| `EnableAutoCommit = false` | `"enable.auto.commit": False` |
| `consumer.StoreOffset(msg)` | `consumer.store_offsets(msg)` |
| `consumer.Commit()` | `consumer.commit()` |
| `SetPartitionsRevokedHandler` | `subscribe(..., on_revoke=fn)` |

### `app/main.py` — l'API REST

Le consumer tourne dans un **thread daemon** démarré par le `lifespan` FastAPI (équivalent du `BackgroundService` .NET).

## ⚙️ Configuration (miroir de la version .NET)

| Paramètre | Valeur |
|-----------|--------|
| `group.id` | `audit-compliance-service` |
| `enable.auto.commit` | **`false`** ← le lab |
| `auto.offset.reset` | `earliest` |
| `partition.assignment.strategy` | `cooperative-sticky` |
| Commit batch | **10 messages** |
| Producer DLQ | `acks=all` |

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_GROUP_ID` | `audit-compliance-service` |
| `KAFKA_DLQ_TOPIC` | `banking.transactions.audit-dlq` |

## 🚀 Construire & lancer

**Option A — venv local :**

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

**Option B — Docker :**

```bash
docker build -t ebanking-audit-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-audit-python
```

Swagger UI : <http://localhost:8080/docs>

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/api/audit/log` | Journal d'audit complet |
| `GET` | `/api/audit/log/{transactionId}` | Un enregistrement (404 si absent) |
| `GET` | `/api/audit/dlq` | Messages partis en DLQ |
| `GET` | `/api/audit/metrics` | Commits manuels, doublons, offsets commités |
| `GET` | `/api/audit/health` | Health (503 si consumer dégradé) |

## 🧪 Scénarios de test

**1. Produire 15 transactions → observer les commits par batch de 10**

Depuis le lab 1.2a (port 8090) :

```bash
for i in $(seq 1 15); do
  curl -s -X POST http://localhost:8090/api/transactions \
    -H "Content-Type: application/json" \
    -d "{\"fromAccount\":\"FR7630001000123456789\",\"toAccount\":\"FR7630001000987654321\",\"amount\":$((i*10)),\"type\":1,\"customerId\":\"CUST-AUDIT\"}"
done
```

```bash
curl -s http://localhost:8080/api/audit/metrics | jq '{manualCommits, messagesConsumed, auditRecordsCreated}'
# → manualCommits ≥ 1 après 10 messages, ≥ 2 après un rebalance ou un shutdown
```

**2. Vérifier les offsets commités côté broker**

```bash
docker exec kafka kafka-consumer-groups --bootstrap-server kafka:29092 \
  --group audit-compliance-service --describe
# La colonne CURRENT-OFFSET n'avance que par commits manuels
```

**3. Tester la re-lecture sans perte**

```bash
# Publier 5 messages (< batch de 10) puis arrêter l'API avec Ctrl+C
# → au shutdown : "🛑 Graceful shutdown: committing final offsets..."
# Redémarrer : aucun doublon dans /api/audit/log grâce à l'idempotence
```

## 🏋️ Exercices

1. **Changer `COMMIT_BATCH_SIZE` de 10 → 1** (commit après chaque message). Que devient `manualCommits` ? Quel impact latence/durabilité ?
2. **Commenter `consumer.store_offsets(msg)`** puis commiter — que risque-t-il d'arriver ?
3. **Kill brutal** (`kill -9` ou stop du container) après 7 messages non commités → redémarrer → compter les `duplicatesSkipped`. L'idempotence vous a sauvé : pourquoi ?
4. Produire un **message non-JSON** (`echo "garbage" | kafka-console-producer ...`) → observer les 3 tentatives puis l'entrée dans `/api/audit/dlq`.

## 🔧 Dépannage

| Symptôme | Cause probable | Fix |
|----------|---------------|-----|
| `consumer_status: Starting` en boucle | Broker injoignable | Vérifier `KAFKA_BOOTSTRAP_SERVERS` + `docker ps` |
| `manualCommits` reste à 0 | < 10 messages consommés | Normal — commit au prochain batch/shutdown |
| Beaucoup de `duplicatesSkipped` | Restart sans commit | Comportement attendu (at-least-once + idempotence) |
| `Processing attempt ... failed` | JSON invalide dans le topic | Vérifier `/api/audit/dlq` |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-audit-python
oc start-build ebanking-audit-python --from-dir=. --follow
oc new-app ebanking-audit-python
oc set env deployment/ebanking-audit-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_GROUP_ID=audit-compliance-service \
  KAFKA_DLQ_TOPIC=banking.transactions.audit-dlq
oc create route edge ebanking-audit-python-secure \
  --service=ebanking-audit-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml` (Deployment + Service + Route edge).
