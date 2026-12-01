# 🧪 Parcours des labs — Catalogue

> **14 ateliers pratiques** progressifs, chacun disponible en **3 pistes de langage** — mêmes endpoints REST, même configuration Kafka, même scénario **E-Banking**. Seul le langage change.

| Légende | |
|---------|---|
| 🟣 | .NET 8 — ASP.NET Core + `Confluent.Kafka` (piste principale) |
| ☕ | Java 17 — Spring Boot + `spring-kafka` |
| 🐍 | Python 3.12 — FastAPI + `confluent-kafka` |

!!! info "Comment choisir sa piste ?"
    Chaque page de lab affiche en tête un tableau **« Choisissez votre piste »** — cliquez sur la colonne *Guide pas-à-pas* du langage souhaité. Le guide transversal Python est ici : [`PYTHON-TRACK.md`](PYTHON-TRACK.md).

---

## 🗺️ Progression pédagogique

```mermaid
flowchart LR
    subgraph J1["📅 Jour 1 — Fondations"]
        M1["Module 01<br/>Cluster & Infra"]
        A["1.2a Producer<br/>basique"] --> B["1.2b Producer<br/>avec clé"] --> C["1.2c Erreurs<br/>& DLQ"]
        C --> D["1.3a Consumer<br/>basique"] --> E["1.3b Consumer<br/>group"] --> F["1.3c Manual<br/>commit"]
        M1 --> A
    end
    subgraph J2["📅 Jour 2 — Développement"]
        G["2.1a Sérialisation<br/>& Schema Registry"] --> H["2.2a Producer<br/>idempotent"] --> I["2.2b Transactions<br/>exactly-once"] --> J["2.3a Consumer<br/>DLT & retry"]
    end
    subgraph J3["📅 Jour 3 — Intégration"]
        K["Module 05<br/>Streams & ksqlDB"] --> L["Module 06<br/>Kafka Connect"] --> M["Module 07<br/>Tests"] --> N["Module 08<br/>Observabilité"]
    end
    J1 ==> J2 ==> J3
```

---

## 📅 Jour 1 — Fondations `🟢 débutant`

<div class="grid cards" markdown>

-   ### 🏗️ Module 01 — Cluster & Infrastructure

    ---

    Docker Compose (single-node & cluster 3 brokers), Kafdrop, Portainer, JupyterLab, conteneur dev Python.

    **⏱️ Setup** · `docker compose`

    [:octicons-arrow-right-24: Guide infra](../day-01-foundations/module-01-cluster/infra/)

-   ### 🟢 LAB 1.2a — Producer basique

    ---

    Premier `POST /api/transactions` → topic Kafka. `acks=all`, idempotence, `linger.ms`, batching snappy, headers.

    **⏱️ 45 min** · `enable.idempotence=true`

    [🟣 .NET](../day-01-foundations/module-02-producer/lab-1.2a-producer-basic/) · [☕ Java](../day-01-foundations/module-02-producer/lab-1.2a-producer-basic/java/) · [🐍 Python](../day-01-foundations/module-02-producer/lab-1.2a-producer-basic/python/)

-   ### 🟢 LAB 1.2b — Producer avec clé

    ---

    Partitionnement par clé `customerId` : même client → même partition. Stats par partition en temps réel.

    **⏱️ 60 min** · `KafkaProducer.send(key=…)`

    [🟣 .NET](../day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/) · [☕ Java](../day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/java/) · [🐍 Python](../day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/python/)

-   ### 🟢 LAB 1.2c — Erreurs & DLQ

    ---

    Retry ×3, circuit breaker, dead-letter queue `banking.transactions.dlq`, fallback fichier local.

    **⏱️ 60 min** · `delivery.timeout.ms`

    [🟣 .NET](../day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/) · [☕ Java](../day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/java/) · [🐍 Python](../day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/python/)

-   ### 🟢 LAB 1.3a — Consumer basique

    ---

    Consommer et détecter la fraude en temps réel (montant, pays, vélocité) → alertes + API d'exposition.

    **⏱️ 45 min** · `group.id` · `auto.offset.reset`

    [🟣 .NET](../day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/) · [☕ Java](../day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/java/) · [🐍 Python](../day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/python/)

-   ### 🟢 LAB 1.3b — Consumer group

    ---

    3 consumers en groupe : répartition des partitions, `cooperative-sticky`, balances des comptes, historique des rééquilibrages.

    **⏱️ 60 min** · `partition.assignment.strategy`

    [🟣 .NET](../day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/) · [☕ Java](../day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/java/) · [🐍 Python](../day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/python/)

-   ### 🟢 LAB 1.3c — Manual commit

    ---

    Audit réglementaire Bâle III : `enable.auto.commit=false`, commit par batch de 10, DLQ + 7 headers d'enrichissement.

    **⏱️ 45 min** · `consumer.commit()`

    [🟣 .NET](../day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/) · [☕ Java](../day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/java/) · [🐍 Python](../day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/python/)

</div>

---

## 📅 Jour 2 — Développement `🟡 intermédiaire`

<div class="grid cards" markdown>

-   ### 🟡 LAB 2.1a — Sérialisation & Schema Registry

    ---

    Schémas métiers v1/v2 + **Avro réel** (`AvroSerializer`, frame `magic byte + schemaId`), Apicurio Registry, compatibilités.

    **⏱️ 45 min** · `apicurio-registry` · `schema_registry.avro`

    [🟣 .NET](../day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/) · [☕ Java](../day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/java/) · [🐍 Python](../day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/python/)

-   ### 🟡 LAB 2.2a — Producer idempotent

    ---

    Comparer producteur **idempotent** vs **non-idempotent** : doublons, retries, ordre des messages.

    **⏱️ 45 min** · `enable.idempotence` on/off

    [🟣 .NET](../day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/) · [☕ Java](../day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/java/) · [🐍 Python](../day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/python/)

-   ### 🟡 LAB 2.2b — Transactions Kafka

    ---

    `transactional.id`, `begin/commit/abort_transaction()` — atomicité multi-partitions, exactly-once.

    **⏱️ 45 min** · `init_transactions()`

    [🟣 .NET](../day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/) · [☕ Java](../day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/java/) · [🐍 Python](../day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/python/)

-   ### 🟡 LAB 2.3a — Consumer DLT & retry

    ---

    Classification des erreurs (retryables vs fatales), N tentatives puis dead-letter topic + métriques.

    **⏱️ 45 min** · `*.retry` / `*.dlt`

    [🟣 .NET](../day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/) · [☕ Java](../day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/java/) · [🐍 Python](../day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/python/)

</div>

---

## 📅 Jour 3 — Intégration `🔴 avancé`

<div class="grid cards" markdown>

-   ### 🔴 Module 05 — Kafka Streams & ksqlDB

    ---

    ksqlDB via REST : streams/tables, push & pull queries, générateur de transactions, fenêtres temporelles.

    **⏱️ 2 h** · `CREATE STREAM` · `/query`

    [🟣 .NET](../day-03-integration/module-05-kafka-streams-ksqldb/dotnet/BankingKsqlDBLab/) · [☕ Java](../day-03-integration/module-05-kafka-streams-ksqldb/java/) · [🐍 Python](../day-03-integration/module-05-kafka-streams-ksqldb/python/)

-   ### 🔴 Module 06 — Kafka Connect (CDC)

    ---

    Change Data Capture SQL Server → Kafka : connecteurs Debezium, source/sink, OpenShift.

    **⏱️ 2 h** · `debezium-connector`

    [📘 Guide](../day-03-integration/module-06-kafka-connect/) · [📖 Tutorial](../day-03-integration/module-06-kafka-connect/TUTORIAL.md)

-   ### 🔴 Module 07 — Tests d'applications Kafka

    ---

    Testcontainers, consumer/producer sous test, stratégies de test d'intégration messaging.

    **⏱️ 1 h 30** · `KafkaContainer`

    [📘 Guide](../day-03-integration/module-07-testing/) · [☕ Java](../day-03-integration/module-07-testing/java/) · [📖 Tutorial .NET](../day-03-integration/module-07-testing/TUTORIAL-DOTNET.md)

-   ### 🔴 Module 08 — Observabilité

    ---

    Consumer DLT instrumenté : métriques Prometheus `/metrics`, traces OpenTelemetry, JMX exporter, Grafana.

    **⏱️ 1 h 30** · `prometheus_client` · `OTLP`

    [🟣 .NET](../day-03-integration/module-08-observability/) · [☕ Java](../day-03-integration/module-08-observability/java/) · [🐍 Python](../day-03-integration/module-08-observability/python/)

</div>

---

## 🚀 Avant de commencer

!!! tip "Environnement requis"
    1. **Infra Kafka** — lancer la stack : `docker compose -f day-01-foundations/module-01-cluster/infra/docker-compose.single-node.yml up -d`
    2. **Vérifier** — Kafdrop `http://localhost:9000`, Portainer `https://localhost:9443`, JupyterLab `http://localhost:8888`
    3. **Choisir sa piste** — chaque lab : `EBanking*API/` ou `dotnet/` · `java/` · `python/`
    4. **Python** — guide complet : [`PYTHON-TRACK.md`](PYTHON-TRACK.md)
