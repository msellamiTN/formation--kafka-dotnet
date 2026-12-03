# 📅 Day 01 — Fondations Kafka

> **Objectif de la journée** : comprendre l'architecture Kafka (brokers, topics, partitions, consumer groups), déployer un cluster KRaft local, puis produire et consommer ses premières transactions E-Banking dans **la piste de son choix** (🟣 .NET · ☕ Java · 🐍 Python).

## 🎯 Objectifs pédagogiques

- Expliquer les rôles des **brokers, topics, partitions, offsets, consumer groups**
- Distinguer **KRaft vs Zookeeper** (nouveauté Kafka 4.x)
- Configurer un producer : `acks`, `enable.idempotence`, `linger.ms`, `batch.size`, compression
- Configurer un consumer : `group.id`, `auto.offset.reset`, `enable.auto.commit`, `partition.assignment.strategy`
- Gérer les erreurs : retry, **dead-letter queue**, circuit breaker, fallback

## 📋 Prérequis

!!! warning "Avant toute chose"
    **[🚀 Mise en route — démarrage du cluster](../docs/DEMARRAGE.md)** : stack Docker up + kafka-ui `healthy` + URLs vérifiées. 5 minutes, une seule fois.

## 🗓️ Planning de la journée (7 h)

> 🧭 **Ordre strictement chronologique** — chaque lab suppose les précédents acquis.
> Aligné sur le programme M2i : *J1 matin = fondamentaux + installation/architecture,
> J1 après-midi = installation/configuration (TP) + Producers*.

```mermaid
flowchart LR
    subgraph MATIN["🌅 J1 matin — fondamentaux & installation"]
        T["📖 1.1 théorie<br/>architecture, KRaft,<br/>rétention, APIs"]
        A["🧪 1.1a configuration<br/>broker"]
        B["🧪 1.1b rétention<br/>& segments"]
        C["🧪 1.1c atelier<br/>cluster de zéro"]
        T --> A --> B --> C
    end
    subgraph MIDI["🌇 J1 après-midi — producers & consumers"]
        P1["🧪 1.2a→1.2c<br/>producer progressif"]
        P2["🧪 1.2d<br/>producer.properties"]
        C1["🧪 1.3a→1.3c<br/>consumer progressif"]
        C2["🧪 1.3d<br/>consumer.properties"]
        P1 --> P2 --> C1 --> C2
    end
    C --> P1
    style MATIN fill:#e1f5ff,stroke:#0288d1
    style MIDI fill:#fff3e0,stroke:#f57c00
```

| Bloc | Horaire M2i | Contenu | Durée | Labs dans l'ordre |
|------|-------------|---------|-------|-------------------|
| **1.1** | Matin | Introduction & architecture — théorie (fondamentaux, log, rétention, réplication, 5 APIs, KRaft, nouveautés 4.0) | 1 h 30 | [Module 01](module-01-cluster/) · [Bloc cours](../docs/COURS.md) |
| **1.1a** | Après-midi | 🧪 TP — installation & configuration du broker — *premier TP du programme* | 45 min | [lab-1.1a-broker-configuration](module-01-cluster/lab-1.1a-broker-configuration/) |
| **1.1b** | Après-midi | 🧪 TP — rétention & segments sur disque (théorie du matin mise en pratique) | 30 min | [lab-1.1b-retention-segments](module-01-cluster/lab-1.1b-retention-segments/) |
| **1.1c** | Après-midi | 🧪 Atelier — construire un cluster 3 nœuds de zéro (capstone) | 1 h 15 | [lab-1.1c-build-cluster-scratch](module-01-cluster/lab-1.1c-build-cluster-scratch/) |
| **1.1d** | Après-midi / autonomie | 🧪 Atelier — installation binaire Linux (KRaft à la main) | 45 min | [lab-1.1d-binary-install-linux](module-01-cluster/lab-1.1d-binary-install-linux/) |
| **1.2** | Après-midi | Producer — pratique progressive | 1 h 30 | [1.2a basique](module-02-producer/lab-1.2a-producer-basic/) → [1.2b clés](module-02-producer/lab-1.2b-producer-keyed/) → [1.2c erreurs & DLQ](module-02-producer/lab-1.2c-producer-error-handling/) |
| **1.2d** | Après-midi | 🧪 `producer.properties` personnalisé + batching | 30 min | [lab-1.2d-producer-properties](module-02-producer/lab-1.2d-producer-properties/) |
| **1.3** | Après-midi | Consumer — pratique progressive | 1 h 30 | [1.3a basique](module-03-consumer/lab-1.3a-consumer-basic/) → [1.3b groupes](module-03-consumer/lab-1.3b-consumer-group/) → [1.3c commit manuel](module-03-consumer/lab-1.3c-consumer-manual-commit/) |
| **1.3d** | Après-midi | 🧪 `consumer.properties` + reset d'offsets | 30 min | [lab-1.3d-consumer-properties](module-03-consumer/lab-1.3d-consumer-properties/) |
| **1.4** | Fin | Récapitulatif & Q&A | 30 min | [Bloc cours 1.4](../docs/COURS.md) |

> ⛓️ **Pourquoi cet ordre est incrémental** — la configuration broker (1.1a) enseigne
> où et comment Kafka écrit (`log.dirs`, segments, durabilité) ; la rétention (1.1b)
> explore ensuite ces segments sur disque en connaissant leur configuration ;
> le `producer.properties` (1.2d) généralise les réglages découverts un par un en
> 1.2a→c ; le `consumer.properties` (1.3d) réutilise les mêmes mécanismes côté lecture.
> Ne pas réordonner.

## 📚 Théorie ↔ pratique

Le cours théorique complet est dans [`docs/COURS.md`](../docs/COURS.md) (Blocs 1.1 → 1.4). Chaque lab affiche en tête son **lien vers le bloc théorique** correspondant :

```mermaid
flowchart LR
    T1["Bloc 1.1<br/>Théorie architecture"] --> M1["Module 01<br/>Cluster KRaft"]
    M1 --> L2["Labs 1.2<br/>Producer"]
    T2["Bloc 1.2<br/>Théorie producer"] --> L2
    L2 --> L3["Labs 1.3<br/>Consumer"]
    T3["Bloc 1.3<br/>Théorie consumer"] --> L3
```

## 📦 Modules de la journée

| Module | Contenu | Pistes |
|--------|---------|--------|
| [Module 01 — Cluster](module-01-cluster/) | Architecture, partie théorique complète, stacks Docker (single-node / 3 brokers), Kafdrop, OpenShift | — infra — |
| [Module 02 — Producer](module-02-producer/) | Producer basique → clé → erreurs/DLQ | 🟣 ☕ 🐍 |
| [Module 03 — Consumer](module-03-consumer/) | Consumer → groupe → commit manuel | 🟣 ☕ 🐍 |

## 🚀 Quick Start

```bash
# 1. Stack infra (5 min — voir docs/DEMARRAGE.md)
cd module-01-cluster/infra && docker compose -f docker-compose.single-node.yml up -d

# 2. Premier lab — piste Python
cd ../module-02-producer/lab-1.2a-producer-basic/python
pip install -r requirements.txt && uvicorn app.main:app --port 8080

# 3. Premier POST → http://localhost:8080/docs
```
