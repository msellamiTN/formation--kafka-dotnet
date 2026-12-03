# Formation Apache Kafka 4.x — .NET / Java / Python

[![Documentation](https://img.shields.io/badge/📖_Site_de_la_formation-GitHub_Pages-teal)](https://msellamitn.github.io/formation--kafka-dotnet/)
[![Docs](https://github.com/msellamiTN/formation--kafka-dotnet/actions/workflows/docs.yml/badge.svg)](https://github.com/msellamiTN/formation--kafka-dotnet/actions/workflows/docs.yml)

> 🌐 **Site web** : https://msellamitn.github.io/formation--kafka-dotnet/ — généré automatiquement (MkDocs Material) à chaque push sur `main`.
>
> **Programme** : 3 jours — aligné sur le programme officiel M2i « Apache Kafka » | **Scénario fil conducteur** : E-Banking 🏦
> **Certifié** : Python 74/74 ✅ · .NET 90/90 ✅ · Java 78/78 ✅ (harnais de tests automatisé — `scripts/labtest/`)

---

## 🧭 Comment naviguer dans ce repository

1. **Vous démarrez la formation** → suivez le [parcours chronologique](#-parcours-chronologique-complet) lab par lab, dans l'ordre — chaque lab suppose les précédents acquis
2. **Vous cherchez un lab précis** → table de navigation ci-dessous : cliquez le lab, puis choisissez votre track `dotnet/` · `java/` · `python/` à l'intérieur
3. **Vous cherchez la théorie** → chaque journée a son README de cours : [Jour 1](./day-01-foundations/README.md) · [Jour 2](./day-02-development/README.md) · [Jour 3](./day-03-integration/README.md)
4. **Vous installez l'environnement** → [Quick Start](#-quick-start)

> 🔀 **Trois langages, mêmes labs** — chaque lab applicatif propose trois implémentations
> équivalentes : mêmes endpoints REST, même configuration Kafka, mêmes concepts.
> Choisissez votre track une fois et gardez-la — ou comparez les trois, c'est formateur.

| Track | Stack | Démarrage typique |
|-------|-------|-------------------|
| 🔵 `dotnet/` (ou projet `EBanking*` à la racine du lab) | ASP.NET Core 8 + `Confluent.Kafka` | `dotnet run` → `/swagger` |
| ☕ `java/` | Spring Boot 3 + `spring-kafka` (Java 17) | `mvn spring-boot:run` |
| 🐍 `python/` | FastAPI + `confluent-kafka` (librdkafka) | `uvicorn app.main:app --port 8080` → `/docs` |

---

## 📅 Parcours chronologique complet

> Ordre strictement incrémental — aligné sur le découpage M2i (matin/après-midi).

### 🌅 Jour 1 — Fondamentaux, installation, producers & consumers

**Matin — fondamentaux & architecture** · [README Jour 1](./day-01-foundations/README.md)

| # | Lab | Type | Contenu |
|---|-----|------|---------|
| 1.1 | 📖 [Module 01 — Architecture & KRaft](./day-01-foundations/module-01-cluster/README.md) | cours + prise en main | Log distribué, brokers/topics/partitions, réplication, 5 APIs, nouveautés 4.0, migration ZK→KRaft, hardware, alternatives architecturales, bonnes pratiques |
| 1.1a | 🧪 [Rétention & segments](./day-01-foundations/module-01-cluster/lab-1.1a-retention-segments/README.md) | CLI | Segments sur disque, rotation, `retention.ms` en action, compaction, tombstones |

**Après-midi — installation/configuration (TP) puis producers & consumers**

| # | Lab | Type | Contenu |
|---|-----|------|---------|
| 1.1b | 🧪 [Configuration du broker](./day-01-foundations/module-01-cluster/lab-1.1b-broker-configuration/README.md) | CLI + fichiers | `server.properties` réel monté, reconfiguration à chaud, `auto.create.topics`, durabilité/scalabilité |
| 1.2a | 🧪 [Producer basique](./day-01-foundations/module-02-producer/lab-1.2a-producer-basic/README.md) | 🔵☕🐍 | `ProduceAsync`, `acks`, `DeliveryResult`, partitionnement round-robin |
| 1.2b | 🧪 [Producer avec clé](./day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/README.md) | 🔵☕🐍 | Partitionnement par clé, ordering guarantee, hot partitions |
| 1.2c | 🧪 [Producer — erreurs & DLQ](./day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/README.md) | 🔵☕🐍 | Retry, circuit breaker, Dead Letter Queue |
| 1.2d | 🧪 [`producer.properties` personnalisé](./day-01-foundations/module-02-producer/lab-1.2d-producer-properties/README.md) | CLI | Fichier properties annoté, batching (`linger.ms`/`batch.size`), compression — *exigence explicite du programme* |
| 1.3a | 🧪 [Consumer basique](./day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/README.md) | 🔵☕🐍 | Auto-commit, offsets, détection de fraude |
| 1.3b | 🧪 [Consumer groups](./day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/README.md) | 🔵☕🐍 | Groupes, répartition des partitions, rebalancing CooperativeSticky |
| 1.3c | 🧪 [Commit manuel](./day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/README.md) | 🔵☕🐍 | `EnableAutoCommit=false`, idempotence, audit |
| 1.3d | 🧪 [`consumer.properties` + offsets](./day-01-foundations/module-03-consumer/lab-1.3d-consumer-properties/README.md) | CLI | Fichier properties, `--reset-offsets --dry-run`, `--describe` et LAG |

### 📗 Jour 2 — Sérialisation, patterns avancés

[README Jour 2](./day-02-development/README.md) · module-04-advanced-patterns

| # | Lab | Type | Contenu |
|---|-----|------|---------|
| 2.1a | 🧪 [Sérialisation & Avro](./day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/README.md) | 🔵☕🐍 | JSON typé, validation, évolution de schéma, **pipeline Avro complet** : schéma v1, Schema Registry (Apicurio `ccompat`), wire format `[0x00][schemaId][payload]`, roundtrip |
| 2.2 | 🧪 [Producer avancé](./day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/README.md) | 🔵☕🐍 | Idempotence, PID + sequence numbers, comparaison côte à côte |
| 2.2b | 🧪 [Transactions Kafka](./day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/README.md) | 🔵☕🐍 | Exactly-once, `sendOffsetsToTransaction`, atomicité multi-partitions |
| 2.3a | 🧪 [DLT & retry](./day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/README.md) | 🔵☕🐍 | Dead Letter Topic, backoff exponentiel + jitter |

### 📘 Jour 3 — Streams, Connect, tests, observabilité

[README Jour 3](./day-03-integration/README.md)

| # | Module / lab | Type | Contenu |
|---|--------------|------|---------|
| 3.1 | 🧪 [Kafka Streams & ksqlDB](./day-03-integration/module-05-kafka-streams-ksqldb/README.md) | ☕🔵🐍 | KStream/KTable, agrégations, windowing, jointures — [tutoriel Java](./day-03-integration/module-05-kafka-streams-ksqldb/TUTORIAL-JAVA.md) |
| 3.2 | 🧪 [Kafka Connect](./day-03-integration/module-06-kafka-connect/README.md) | Connect API | Standalone vs distribué, REST API, [SQL Server CDC](./day-03-integration/module-06-kafka-connect/SQLSERVER-CDC-EXAMPLES.md), **[connecteur custom Java `BankingTransactionSourceConnector`](./day-03-integration/module-06-kafka-connect/custom-connector/)** — *« développement d'un connecteur simple » du programme* |
| 3.3 | 🧪 [Testing Kafka](./day-03-integration/module-07-testing/README.md) | 🔵☕ | Tests unitaires + Testcontainers — tutoriels [.NET](./day-03-integration/module-07-testing/TUTORIAL-DOTNET.md) · [Java](./day-03-integration/module-07-testing/TUTORIAL.md) |
| 3.4 | 🧪 [Observabilité](./day-03-integration/module-08-observability/README.md) | Prometheus/Grafana | Métriques JMX, consumer lag, tracing distribué |

---

## 🏦 Le scénario fil conducteur

Des transactions bancaires (virements, paiements, retraits) sont produites vers Kafka,
puis consommées par des services de **détection de fraude**, **calcul de solde** et
**audit réglementaire** — le même domaine du premier producer au connecteur custom.

```mermaid
flowchart LR
    subgraph Clients["🏦 Clients"]
        Web["🌐 Web Banking"]
        Mobile["📱 Mobile App"]
    end

    subgraph Producers["📤 Producers"]
        P1["Basic Producer"]
        P2["Keyed Producer"]
        P3["Resilient Producer"]
    end

    subgraph Kafka["🔥 Apache Kafka"]
        T["banking.transactions<br/>(3 partitions)"]
        DLQ["banking.transactions.dlq"]
    end

    subgraph Consumers["📥 Consumers"]
        C1["🔍 Fraud Detection"]
        C2["💰 Balance Service"]
        C3["📋 Audit Service"]
    end

    Clients --> Producers --> T
    T --> Consumers
    P3 --> DLQ
    C3 --> DLQ

    style Kafka fill:#fff3e0,stroke:#f57c00
    style Producers fill:#e8f5e9,stroke:#388e3c
    style Consumers fill:#e3f2fd,stroke:#1976d2
```

---

## 📅 Informations pratiques

|   |   |
| --- | --- |
| **Dates** | 10 – 12 février 2026 |
| **Horaires** | 9h00 – 12h00 / 13h30 – 16h30 (6h/jour) |
| **Formateur** | M. Mokhtar Sellami |
| **Lieu** | En présentiel — locaux du client |

| Créneau | Durée | Contenu |
| ------- | ----- | ------- |
| 09h00 – 10h30 | 1h30 | Théorie + démo live |
| 10h45 – 12h00 | 1h15 | Lab pratique guidé |
| 13h30 – 15h00 | 1h30 | Lab pratique autonome |
| 15h15 – 16h30 | 1h15 | Lab avancé + Q&A |

## 📋 Prérequis

- **.NET 8 SDK** et/ou **JDK 17 + Maven** et/ou **Python 3.12+** — selon votre track
- **Docker Desktop 4.x+** (ou accès OpenShift Sandbox)
- **IDE** : Visual Studio 2022 / VS Code / Rider / IntelliJ / PyCharm

---

## 🚀 Quick Start

```bash
# 1. Cloner
git clone https://github.com/msellamiTN/formation--kafka-dotnet.git
cd formation--kafka-dotnet

# 2. Démarrer l'infrastructure (broker configuré par fichier monté — cf. lab 1.1b)
cd day-01-foundations/module-01-cluster
./scripts/up.sh

# 3. Créer tous les topics de la formation
./scripts/bootstrap-topics.sh

# 4. Vérifier — kafka healthy, kafka-ui sur http://localhost:8090
docker ps

# 5. Premier lab — choisissez votre track dans lab-1.2a-producer-basic/
cd ../module-02-producer/lab-1.2a-producer-basic
```

<details>
<summary>☁️ Alternative OpenShift Sandbox</summary>

```bash
oc login --token=<TOKEN> --server=<SERVER>
cd day-01-foundations/module-01-cluster/infra/scripts
./08-install-kafka-sandbox.sh
```

</details>

---

## 📊 URLs des services (Docker)

| Service | URL | Description |
| ------- | --- | ----------- |
| Kafka | `localhost:9092` | Bootstrap servers |
| Kafka UI | <http://localhost:8090> | Interface web de gestion |
| Schema Registry (Apicurio) | <http://localhost:8081> | Schémas Avro — API `ccompat/v7` |
| JupyterLab | <http://localhost:8888> | Notebooks Python (token : `kafka-lab`) |
| Portainer | <https://localhost:9443> | Administration des conteneurs |

## ⚠️ Troubleshooting

| Erreur | Cause | Solution |
| ------ | ----- | -------- |
| `Broker transport failure` | Kafka non démarré | `docker ps` puis `./scripts/up.sh` |
| `Connection refused :9092` juste après un recreate | `Started` ≠ prêt — le broker met 5-10 s | attendre `(healthy)` dans `docker ps` |
| Le console-producer quitte sans rien afficher | `docker exec` sans `-it` | toujours `docker exec -it` pour les outils interactifs |
| `UnknownTopicOrPartition` | Topic non créé | `./scripts/bootstrap-topics.sh` — ou voulu si `auto.create.topics.enable=false` (lab 1.1b) |
| `cat: /mnt/shared/config/...: No such file` | conteneur antérieur au montage config | `docker compose down && up -d` complet |
| `Coordinator load in progress` | cluster froid | attendre ~1 min |
| `Rebalancing in progress` | consumer group instable | attendre la fin du rebalance |

## 🏗️ Structure du repository

```text
formation-kafka-dotnet/
├── day-01-foundations/
│   ├── module-01-cluster/          # 1.1 cours + infra + prise en main
│   │   ├── lab-1.1a-retention-segments/       # 🧪 CLI
│   │   ├── lab-1.1b-broker-configuration/     # 🧪 CLI + server.properties annoté
│   │   ├── infra/                  # composes + config/ (fichiers montés)
│   │   └── scripts/                # up/down/validate/bootstrap-topics
│   ├── module-02-producer/         # 1.2a → 1.2d (tri-langage + CLI)
│   └── module-03-consumer/         # 1.3a → 1.3d (tri-langage + CLI)
├── day-02-development/
│   └── module-04-advanced-patterns/   # 2.1a sérialisation/Avro → 2.3a DLT
├── day-03-integration/
│   ├── module-05-kafka-streams-ksqldb/
│   ├── module-06-kafka-connect/       # + custom-connector/ (Java)
│   ├── module-07-testing/
│   └── module-08-observability/
├── scripts/labtest/                # harnais de certification automatisé
└── docs/                           # rapports de certification + curriculum
```

---

## 📜 Licence

Formation interne — Usage pédagogique uniquement.
