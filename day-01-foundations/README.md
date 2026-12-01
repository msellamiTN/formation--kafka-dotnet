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

| Bloc | Contenu | Durée | Module / Lab |
|------|---------|-------|--------------|
| **1.1** | Introduction & architecture — théorie | 1 h 30 | [Module 01 — Cluster](module-01-cluster/) · [Bloc cours](../docs/COURS.md) |
| **1.2** | Premier Producer — pratique | 2 h | [Module 02](module-02-producer/) : [1.2a](module-02-producer/lab-1.2a-producer-basic/) → [1.2b](module-02-producer/lab-1.2b-producer-keyed/) → [1.2c](module-02-producer/lab-1.2c-producer-error-handling/) |
| **1.3** | Premier Consumer — pratique | 2 h 30 | [Module 03](module-03-consumer/) : [1.3a](module-03-consumer/lab-1.3a-consumer-basic/) → [1.3b](module-03-consumer/lab-1.3b-consumer-group/) → [1.3c](module-03-consumer/lab-1.3c-consumer-manual-commit/) |
| **1.4** | Récapitulatif & Q&A | 1 h | [Bloc cours 1.4](../docs/COURS.md) |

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
