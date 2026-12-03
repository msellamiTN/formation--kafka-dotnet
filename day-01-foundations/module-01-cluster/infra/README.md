# Options de Déploiement Kafka KRaft

Ce répertoire contient deux modes de déploiement KRaft (Kafka Raft) utilisant l'image officielle Apache Kafka.

## Mode Nœud Unique (Défaut)

- **Fichier** : `docker-compose.single-node.yml`
- **Image** : `apache/kafka:latest`
- **Cas d'usage** : Développement, tests, labs de formation
- **Ressources** : 1 broker Kafka (agit comme broker et contrôleur)
- **Ports** :
  - Kafka externe : 9092
  - Kafka interne Docker : 29092
  - Kafka UI : 8090
  - JupyterLab : 8888
  - Portainer : 9443 (HTTPS), 8000 (Edge Agents)
- **Démarrage** : `../scripts/up.sh` (ou depuis `module-01-cluster/` : `./scripts/up.sh`)
- **Arrêt** : `../scripts/down.sh`

## Mode Cluster

- **Fichier** : `docker-compose.cluster.yml`
- **Image** : `apache/kafka:latest`
- **Cas d'usage** : Tests de production, tests de tolérance de panne
- **Ressources** : 3 brokers Kafka (chaque broker agit comme broker et contrôleur)
- **Ports** :
  - kafka1 : 9092 (externe), 29092 (interne)
  - kafka2 : 9093 (externe), 29094 (interne)
  - kafka3 : 9094 (externe), 29096 (interne)
  - Kafka UI : 8090
  - JupyterLab : 8888
  - Portainer : 9443 (HTTPS), 8000 (Edge Agents)
- **Démarrage** : `../scripts/up.sh cluster`
- **Arrêt** : `../scripts/down.sh cluster`

## Démarrage Rapide

```bash
# Les scripts vivent au niveau module — depuis infra/ :
cd ..

# Nœud unique (défaut)
./scripts/up.sh

# Mode cluster (3 nœuds) — bascule automatique :
# si le single-node tourne, il est arrêté proprement d'abord
./scripts/up.sh cluster

# Arrêter
./scripts/down.sh           # single-node
./scripts/down.sh cluster   # cluster
```

> 🔀 **Bascule automatique** : les deux stacks publient les mêmes ports
> (9092/8090/8081) et ne peuvent pas cohabiter. `up.sh` détecte l'autre stack
> en cours et l'arrête proprement avant de démarrer celle demandée.
> ⚠️ Comme `down.sh`, la bascule **remet les données kafka à zéro** (clean slate
> volontaire de la formation — les topics se recréent dans chaque atelier).
> Le script attend que les services soient prêts et affiche les endpoints à la fin.

## Configuration KRaft

Les deux modes utilisent KRaft avec :

- **CLUSTER_ID** : Identifiant unique du cluster (requis pour KRaft)
- **Configuration broker** : de vrais fichiers `server.properties` montés dans `/mnt/shared/config` — voir `config/*.properties` (mécanisme « File input » de l'image `apache/kafka`). Éditez le fichier, recréez le conteneur, observez.
- **KAFKA_CONTROLLER_QUORUM_VOTERS** : Liste des contrôleurs pour le quorum
- **Healthcheck** : Vérification TCP sur le port 9092 avec `nc -z`

## Services Outils

Les trois stacks (`base`, `single-node`, `cluster`) incluent les services suivants :

| Service | Image | Port | Description |
|---------|-------|------|-------------|
| Python | `python:3.12` | - | Conteneur de dev Python (reste actif, usage via `docker exec -it python bash`). Scripts montés dans `./python` |
| JupyterLab | `jupyter/base-notebook:latest` | 8888 | Notebooks Jupyter, fichiers persistés dans `./notebooks`. Token d'accès fixe : `kafka-lab` (<http://localhost:8888/lab?token=kafka-lab>) |
| Portainer | `portainer/portainer-ce:lts` | 9443 | Interface d'administration Docker (https://localhost:9443). `setup_token` via `docker logs portainer 2>&1 \| grep -i setup_token` |
| Schema Registry | `quay.io/apicurio/apicurio-registry-mem:2.5.11.Final` | 8081 | Gestion des schémas Avro/JSON (lab 2.1a) — API compatible Confluent `ccompat/v7` |

> ⚠️ **Permissions des dossiers bind-mount** : `./notebooks` et `./python` sont créés par Docker en `root:root` à la première montée. `CHOWN_HOME=yes` re-chown `work/` côté Jupyter automatiquement. Sans sudo, via les conteneurs : `docker exec -u root jupyterlab chown -R jovyan:users /home/jovyan/work` et `docker exec -u root python chown -R 1000:100 /app`.

## Avantages KRaft

- **Pas de ZooKeeper** : Architecture simplifiée, moins de composants
- **Démarrage plus rapide** : Pas de service de coordination externe nécessaire
- **Meilleures performances** : Gestion des métadonnées directe dans Kafka
- **Opérations simplifiées** : Un seul processus à gérer par nœud
- **Image officielle** : Utilise `apache/kafka:latest` (Kafka 4.0.0+)

## Différences de Configuration

### Nœud Unique

- Configuration complète : `config/single-node.properties` (monté en lecture seule)
- Facteur de réplication : 1
- Min ISR : 1

### Cluster

- Configuration par broker : `config/cluster-broker-{1,2,3}.properties` — seuls `node.id` et `advertised.listeners` diffèrent
- Facteur de réplication : 3
- Min ISR : 2

## Labs de Formation

Tous les modules de formation fonctionnent avec les deux modes. Utilisez le mode nœud unique pour la simplicité et la rapidité, ou le mode cluster pour des scénarios distribués réalistes.

Les modules utilisent le réseau `bhf-kafka-network` créé par le stack de base.
