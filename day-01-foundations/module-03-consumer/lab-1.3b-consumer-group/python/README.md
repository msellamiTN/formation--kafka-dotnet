# LAB 1.3B (Python) : Consumer Group — Calcul des Soldes Clients

## ⏱️ Durée estimée : 40 minutes

> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

Version **Python/FastAPI** du lab 1.3b — équivalent fonctionnel des versions .NET (`EBankingBalanceAPI`) et Java (`java/`).

## 🎯 Concepts

- **Consumer group** `balance-service` : lancer plusieurs instances répartit les partitions
- **`cooperative-sticky`** : rééquilibrage incrémental — les partitions stables continuent d'être consommées pendant le rebalance
- **Historique de rebalancing** : chaque événement `Assigned` / `Revoked` / `Lost` est consigné (`/api/balance/rebalancing-history`)
- **Agrégation en mémoire** : solde par `customerId` (clé de partition → même client toujours traité par le même consumer)

Règle métier (identique à la version .NET) :

| Type | Opération |
|------|-----------|
| 1 (TRANSFER), 3 (DEPOSIT) | `+amount` (crédit) |
| 4 (WITHDRAWAL), 5 (CARD_PAYMENT), 7 (BILL_PAYMENT) | `-amount` (débit) |

## 🏗️ Structure

```
python/
├── app/
│   ├── models.py          # Transaction, CustomerBalance, RebalancingEvent, ConsumerGroupMetrics
│   ├── kafka_service.py   # BalanceConsumerService (thread + balances + rebalancing)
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
| `client.id` | `balance-worker-<hostname>-<uuid8>` |

| Variable d'env | Défaut |
|----------------|--------|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` |
| `KAFKA_TOPIC` | `banking.transactions` |
| `KAFKA_GROUP_ID` | `balance-service` |

## 🚀 Démarrage

```bash
cd python
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080
```

Swagger UI : <http://localhost:8080/docs>

**Tester le rebalancing** — lancer une 2ᵉ instance sur un autre port :

```bash
uvicorn app.main:app --port 8081
# → les partitions se répartissent entre les 2 membres du groupe
# → observer les événements dans /api/balance/rebalancing-history
```

Docker :

```bash
docker build -t ebanking-balance-python .
docker run --rm --network bhf-kafka-network \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  -p 8080:8080 ebanking-balance-python
```

## 📋 Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/api/balance/balances` | Tous les soldes clients |
| `GET` | `/api/balance/balances/{customerId}` | Solde d'un client (404 si inconnu) |
| `GET` | `/api/balance/metrics` | ConsumerId, partitions assignées, offsets, historique |
| `GET` | `/api/balance/rebalancing-history` | Événements de rééquilibrage triés (plus récent d'abord) |
| `GET` | `/api/balance/health` | Health (503 si consumer dégradé) |

## 🧪 Scénario de rebalancing

```bash
# 1. Instance A démarre seule → reçoit toutes les partitions
uvicorn app.main:app --port 8080

# 2. Publier des transactions (producer du lab 1.2a sur un autre port :
#    dans son dossier python/, lancer `uvicorn app.main:app --port 8090`)
# 3. Démarrer instance B → rebalance cooperative-sticky
uvicorn app.main:app --port 8081

# 4. Observer la redistribution
curl -s http://localhost:8080/api/balance/rebalancing-history | jq .
curl -s http://localhost:8080/api/balance/metrics | jq .assignedPartitions
curl -s http://localhost:8081/api/balance/metrics | jq .assignedPartitions
```

## 🏋️ Exercices

1. **Rebalancing** : lancer 2 instances (ports 8080/8081) avec le même `KAFKA_GROUP_ID` — observer `GET /api/balance/rebalancing-history` sur les deux.
2. **Sur-capacité** : lancer un 4e consumer pour un topic à 3 partitions — vérifier qu'il reste idle (0 partition assignée).
3. **CooperativeSticky** : comparer les événements de révocation avec `partition.assignment.strategy=cooperative-sticky` vs `range`.

## 🔧 Dépannage

| Symptôme | Cause | Solution |
|----------|-------|----------|
| Consumer idle | Plus de consumers que de partitions | Normal — réduire les instances ou ajouter des partitions |
| Soldes incorrects | Ordre non garanti sans clé | S'assurer que le producer (1.2b) envoie `customerId` en clé |
| `rebalancing-history` vide | Instances dans des groupes différents | Même `KAFKA_GROUP_ID` requis |

## ☁️ OpenShift

```bash
oc new-build python:3.12-ubi9 --binary=true --name=ebanking-balance-python
oc start-build ebanking-balance-python --from-dir=. --follow
oc new-app ebanking-balance-python
oc set env deployment/ebanking-balance-python \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions \
  KAFKA_GROUP_ID=balance-service
oc create route edge ebanking-balance-python-secure \
  --service=ebanking-balance-python --port=8080-tcp
```

> Ou appliquer `deployment/openshift-deployment.yaml`. Augmenter `replicas` à 2+ pour observer le rebalancing en cluster.
