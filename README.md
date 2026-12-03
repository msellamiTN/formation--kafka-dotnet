# Formation Apache Kafka 4.x — .NET / Java / Python

[![Documentation](https://img.shields.io/badge/📖_Site_de_la_formation-GitHub_Pages-teal)](https://msellamitn.github.io/formation--kafka-dotnet/)
[![Docs](https://github.com/msellamiTN/formation--kafka-dotnet/actions/workflows/docs.yml/badge.svg)](https://github.com/msellamiTN/formation--kafka-dotnet/actions/workflows/docs.yml)

> 🌐 **Site web** : https://msellamitn.github.io/formation--kafka-dotnet/ — généré automatiquement (MkDocs Material) à chaque push sur `main`.
>
> **Programme officiel M2i BIG-KAFKA** : **2 jours (14 h)** — *« Ingestion de données avec Kafka 4.0 »* | **Scénario fil conducteur** : E-Banking 🏦
> **Certifié** : Python 74/74 ✅ · .NET 90/90 ✅ · Java 78/78 ✅ (harnais de tests automatisé — `scripts/labtest/`)

---

## 🧭 Comment naviguer dans ce repository

0. **Vous êtes formateur ou vous préparez la session** → [📋 README-M2I — déroulé officiel 2 jours](./README-M2I.md)
1. **Vous démarrez la formation** → suivez le parcours chronologique ci-dessous, lab par lab — chaque lab suppose les précédents acquis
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

## 📅 Parcours — le programme M2i officiel (2 jours / 14 h)

> 🎯 Référence **BIG-KAFKA** — *« Ingestion de données avec Kafka 4.0 »* — **2 jours**.
> Ordre strictement chronologique : chaque lab suppose les précédents acquis.
> Les modules hors programme (transactions, tests, observabilité) sont en
> [compléments](#-modules-complémentaires-hors-programme) — à faire après ou en autonomie.

### 🌅 Jour 1 — Matin : fondamentaux & architecture

| # | Contenu programme M2i | Type | Lien |
|---|-----------------------|------|------|
| 1.1 | Fondamentaux : log distribué, brokers/topics/partitions/segments, réplication, **les 5 APIs**, nouveautés 4.0, ZK→KRaft + migration · Installation : hardware, fichiers journaux, chemins écriture/lecture, alternatives & bonnes pratiques | 📖 cours | [Module 01](./day-01-foundations/module-01-cluster/README.md) |
| — | 🧪 TP programme : *« démonstration d'un pipeline temps réel »* | CLI | prise en main du [module 01](./day-01-foundations/module-01-cluster/README.md) (étapes 4-6) |

### 🌇 Jour 1 — Après-midi : installation/configuration + **Producers**

| # | Contenu programme M2i | Type | Lien |
|---|-----------------------|------|------|
| 1.1a | 🧪 TP — *« installation et configuration de Kafka 4.0 »* — premier TP du programme | CLI + fichiers | [lab-1.1a](./day-01-foundations/module-01-cluster/lab-1.1a-broker-configuration/README.md) |
| 1.1b | 🧪 TP — politiques de rétention, segments sur disque (enrichissement — théorie du matin mise en pratique) | CLI | [lab-1.1b](./day-01-foundations/module-01-cluster/lab-1.1b-retention-segments/README.md) |
| 1.1c | 🧪 **Atelier capstone** — construire un cluster 3 nœuds KRaft de zéro : properties + compose commentés ligne à ligne, quorum Raft, test de panne en direct | CLI + fichiers | [lab-1.1c](./day-01-foundations/module-01-cluster/lab-1.1c-build-cluster-scratch/README.md) |
| 1.1d | 🧪 Atelier — installation **binaire** sur Linux : les 3 gestes KRaft à la main (config, random-uuid, format), daemon, preuve end-to-end, systemd | shell | [lab-1.1d](./day-01-foundations/module-01-cluster/lab-1.1d-binary-install-linux/README.md) |
| 1.2a | Architecture producer, `acks` — *« utilisation de l'API Producer sur des exemples »* | 🔵☕🐍 | [lab-1.2a](./day-01-foundations/module-02-producer/lab-1.2a-producer-basic/README.md) |
| 1.2b | *« partitionnement basé sur les clés »* | 🔵☕🐍 | [lab-1.2b](./day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/README.md) |
| 1.2c | Gestion d'erreurs & DLQ (renforcement) | 🔵☕🐍 | [lab-1.2c](./day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/README.md) |
| 1.2d | *« créer un fichier producer.properties personnalisé »* + *« utilisation du batching »* | CLI | [lab-1.2d](./day-01-foundations/module-02-producer/lab-1.2d-producer-properties/README.md) |

### 🌅 Jour 2 — Matin : **Consumers** + schémas Avro

| # | Contenu programme M2i | Type | Lien |
|---|-----------------------|------|------|
| 1.3a | Consumer API — *« les partitions et leurs rôles dans l'évolutivité et la tolérance aux pannes »* | 🔵☕🐍 | [lab-1.3a](./day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/README.md) |
| 1.3b | Consumer groups, rebalancing, scalability | 🔵☕🐍 | [lab-1.3b](./day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/README.md) |
| 1.3c | *« utiliser l'API du consommateur pour gérer les décalages »* — commits manuels | 🔵☕🐍 | [lab-1.3c](./day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/README.md) |
| 1.3d | *« créer un fichier consumer.properties personnalisé »* + reset d'offsets | CLI | [lab-1.3d](./day-01-foundations/module-03-consumer/lab-1.3d-consumer-properties/README.md) |
| 2.1a | *« gestion des schémas : introduction à Avro, Schema Registry »* — 🧪 TP : *« définition d'un schéma Avro, enregistrement, production Avro »* | 🔵☕🐍 | [lab-2.1a](./day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/README.md) |

### 🌇 Jour 2 — Après-midi : **Kafka Streams + Kafka Connect**

| # | Contenu programme M2i | Type | Lien |
|---|-----------------------|------|------|
| 3.1 | *« motivations, fondamentaux, exploration d'une application »* — 🧪 TP : *« utilisation de l'API Streams »* + *« création d'une application de traitements temps réel »* | ☕🔵🐍 | [module-05](./day-03-integration/module-05-kafka-streams-ksqldb/README.md) |
| 3.2 | *« connecteurs couramment utilisés »* + *« différences mode autonome / distribué »* — 🧪 TP : *« configurer et utiliser Connect »* + *« développement d'un connecteur simple »* | Connect API | [module-06](./day-03-integration/module-06-kafka-connect/README.md) · [connecteur custom](./day-03-integration/module-06-kafka-connect/custom-connector/) |
| — | 🧪 TP final : *« produire des données à Kafka et les consommer en temps réel »* | intégration | pipeline complet Streams du module-05 (sales-events → enrichissement → agrégations) |

### 🎓 Modules complémentaires (hors programme)

> Contenus d'approfondissement présents dans le repo — pas exigés par BIG-KAFKA,
> précieux en autonomie ou en 3ᵉ journée éventuelle.

| Module | Contenu | Lien |
|--------|---------|------|
| Idempotence producer | `EnableIdempotence`, PID, séquences | [lab-2.2](./day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/README.md) |
| Transactions Kafka | exactly-once, atomicité multi-partitions | [lab-2.2b](./day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/README.md) |
| DLT & retry avancés | backoff exponentiel + jitter | [lab-2.3a](./day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/README.md) |
| Testing | tests unitaires + Testcontainers | [module-07](./day-03-integration/module-07-testing/README.md) |
| Observabilité | JMX, Prometheus/Grafana, consumer lag | [module-08](./day-03-integration/module-08-observability/README.md) |

> 📌 **Note structurelle** — les dossiers physiques `day-01/02/03` reflètent l'historique
> du repo (formation 3 jours enrichie). **Seules les tables ci-dessus font foi** pour
> le déroulé M2i 2 jours : J1 = fondamentaux + producers, J2 = consumers + Avro +
> Streams + Connect.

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
| **Durée** | 2 jours — 14 heures (programme M2i) |
| **Horaires** | 9h00 – 12h00 / 13h30 – 16h30 (7h/jour) |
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

# 2. Démarrer l'infrastructure (broker configuré par fichier monté — cf. lab 1.1a)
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
| `UnknownTopicOrPartition` | Topic non créé | `./scripts/bootstrap-topics.sh` — ou voulu si `auto.create.topics.enable=false` (lab 1.1a) |
| `cat: /mnt/shared/config/...: No such file` | conteneur antérieur au montage config | `docker compose down && up -d` complet |
| `Coordinator load in progress` | cluster froid | attendre ~1 min |
| `Rebalancing in progress` | consumer group instable | attendre la fin du rebalance |

## 🏗️ Structure du repository

```text
formation-kafka-dotnet/
├── day-01-foundations/
│   ├── module-01-cluster/          # 1.1 cours + infra + prise en main
│   │   ├── lab-1.1a-broker-configuration/     # 🧪 CLI + server.properties annoté
│   │   ├── lab-1.1b-retention-segments/       # 🧪 CLI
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
