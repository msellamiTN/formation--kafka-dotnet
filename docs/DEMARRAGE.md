# 🚀 Mise en route — Démarrage du cluster & premier lab

> **Le point d'entrée unique de la formation.** Suivre ces étapes une seule fois — ensuite chaque lab fonctionne de la même manière.

---

## Étape 0 — Récupérer le code

```bash
git clone https://github.com/msellamiTN/formation--kafka-dotnet.git
cd formation--kafka-dotnet
```

## Étape 1 — Prérequis machine

| Outil | Vérification | Minimum |
|-------|--------------|---------|
| Docker + Compose v2 | `docker --version && docker compose version` | Docker 20.10+ |
| *(piste 🟣)* .NET SDK | `dotnet --version` | 8.0+ |
| *(piste ☕)* JDK + Maven | `java -version && mvn -version` | 17+ |
| *(piste 🐍)* Python | `python --version` | 3.12+ |

## Étape 2 — Lancer la stack Kafka

```bash
cd day-01-foundations/module-01-cluster/infra
docker compose -f docker-compose.single-node.yml up -d
```

!!! tip "Quelle stack choisir ?"
    | Fichier | Usage |
    |---------|-------|
    | `docker-compose.single-node.yml` | **Tous les labs** — 1 broker KRaft + kafka-ui + schema-registry + outils |
    | `docker-compose.cluster.yml` | Module 01 uniquement — cluster 3 brokers (réplication, ISR) |
    | `docker-compose.base.yml` | Base commune — outils seuls |

## Étape 3 — Vérifier que tout est `healthy`

```bash
docker ps --format "table {{.Names}}\t{{.Status}}"
```

Attendu :

```
kafka              Up X minutes (healthy)
kafka-ui           Up X minutes (healthy)
schema-registry    Up X minutes
jupyterlab         Up X minutes (healthy)
python             Up X minutes
portainer          Up X minutes
```

## Étape 4 — Les URLs de la plateforme

| Service | URL | Usage |
|---------|-----|-------|
| **Kafka UI** | <http://localhost:8090> | Topics, messages, consumer groups — *l'œil sur le cluster* |
| **Schema Registry** | <http://localhost:8081> | Sujets/schemas — `GET /apis/ccompat/v7/subjects` (lab 2.1a) |
| **JupyterLab** | <http://localhost:8888> | Notebooks Python — token fixe `kafka-lab` |
| **Portainer** | <https://localhost:9443> | Administration Docker |
| Broker (hôte) | `localhost:9092` | APIs lancées en venv/IDE sur la machine |
| Broker (conteneurs) | `kafka:29092` | APIs lancées en Docker (`--network bhf-kafka-network`) |

!!! warning "Conflit de port"
    Le port **8080** est réservé aux **APIs des labs** (uvicorn/dotnet/java). Kafka UI a été déplacé sur **:8090** pour éviter la collision.

### 🔑 Récupération des tokens d'accès

```bash
# Portainer — setup_token à coller dans l'écran d'init (premier démarrage)
docker logs portainer 2>&1 | grep -i "setup_token"

# JupyterLab — token fixe kafka-lab (ou celui des logs si non défini)
docker logs jupyterlab 2>&1 | grep -i token
```

| Service | Accès |
|---------|-------|
| Portainer <https://localhost:9443> | `setup_token` des logs (ou créer l'admin à la 1re ouverture) |
| JupyterLab <http://localhost:8888> | Token fixe : `kafka-lab` (<http://localhost:8888/lab?token=kafka-lab>) |

## Étape 5 — Choisir son premier lab

→ **[Parcours des labs](LABS.md)** : commencer par **LAB 1.2a — Producer basique**, dans la piste de son choix (🟣 .NET · ☕ Java · 🐍 Python).

---

## 🔁 Cycle de vie de l'environnement

Depuis `day-01-foundations/module-01-cluster/` :

```bash
./scripts/up.sh            # démarrer (single-node par défaut, ou "cluster")
./scripts/down.sh          # arrêter + vider les données Kafka (portainer_data conservé)
./scripts/clean.sh         # teardown complet : TOUS les conteneurs formation,
                           # volumes Kafka, réseau — confirmation demandée
./scripts/clean.sh --hard  # reset usine : efface aussi portainer_data
                           # et les bases postgres/sqlserver/grafana des modules
./scripts/bootstrap-topics.sh   # recréer les topics des labs après un clean
```

!!! tip "Quand utiliser quoi ?"
    - **Pause / fin de journée** → `down.sh` (les topics repartent à zéro au prochain `up.sh`, c'est voulu pour la formation)
    - **Environnement cassé, comportement bizarre** → `clean.sh` puis `up.sh`
    - **Repenser tout depuis zéro** → `clean.sh --hard`

Les topics sont créés **automatiquement** à la première production (`auto.create.topics.enable`). Pour les créer manuellement :

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh --create \
  --bootstrap-server localhost:9092 --topic banking.transactions --partitions 3

# Topics utilisés par les labs : banking.transactions (+ .dlq / .audit / .avro), ebanking.transactions
```

---

## 🔧 Dépannage du démarrage

| Symptôme | Cause | Fix |
|----------|-------|-----|
| `kafka` redémarre en boucle | Mémoire Docker insuffisante | Docker Desktop → Settings → ≥ 4 Go RAM |
| `kafka-ui` unhealthy | kafka pas encore healthy | Attendre 30 s — `depends_on` le relance |
| `8080 already in use` | Une API de lab tourne déjà | `docker ps` → stopper l'API ou utiliser `--port 8082` |
| `8081 already in use` | Ancien registry local | `docker rm -f schema-registry` |
| API : `NoBrokersAvailable` | Mauvais bootstrap | Hôte → `localhost:9092` · Conteneur → `kafka:29092` |
| API : `SchemaRegistry 503` | Registry pas démarré | `docker compose ... up -d schema-registry` |
| JupyterLab : `Permission denied` dans `work/` | `./notebooks` créé en `root:root` par Docker | `docker exec -u root jupyterlab chown -R jovyan:users /home/jovyan/work` (sans sudo — ou `CHOWN_HOME=yes` au recreate) |
| Impossible d'écrire dans `infra/python/` depuis l'hôte | Idem — dossier `root:root` | `docker exec -u root python chown -R 1000:100 /app` (sans sudo) |
| `jupyter/base-notebook:python-3.12: not found` | Tag inexistant (ancienne version) | `git pull` — corrigé en `:latest` |

!!! success "Checkpoint avant de continuer"
    `curl http://localhost:8090` répond + `docker exec kafka /opt/kafka/bin/kafka-topics.sh --list --bootstrap-server localhost:9092` fonctionne → **le cluster est prêt**, direction les labs.
