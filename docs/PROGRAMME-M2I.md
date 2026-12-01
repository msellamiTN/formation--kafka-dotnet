# 📜 Programme officiel — M2i « BIG-KAFKA »

> **Ingestion de données avec Kafka 4.0** — Réf. `BIG-KAFKA`
> [📄 Télécharger le PDF officiel](../M2I-Program/M2i-BIG-KAFKA-Ingestion-Kafka-4.0.pdf)

| | |
|---|---|
| **Durée** | 2 jours (14 h) |
| **Format** | Présentiel ou distanciel |
| **Tarif public** | 1 530 € HT / personne |
| **Évaluation** | Travaux pratiques en cours + questionnaire d'auto-évaluation |

**Public concerné** : développeurs d'applications et architectes souhaitant créer des applications qui interagissent avec Kafka.

**Prérequis** : connaissances de développement en **Java**, **C#** ou **Python** — ce repo couvre les **3 pistes** : 🟣 .NET · ☕ Java · 🐍 Python.

## 🎯 Objectifs de formation

- Reconnaître les nouveautés et avantages pratiques de **Kafka 4.0**
- Décrire l'architecture de Kafka et son fonctionnement en contexte multi-locataires
- **Publier et récupérer** des données vers un cluster Kafka 4.0
- Créer ses propres **Consumers et Producers**
- Écrire des applications de streaming avec **Kafka Streams**

---

## 📋 Programme M2i ↔ correspondance dans ce repo

| Programme officiel | Contenu | Lab de ce repo |
|---|---|---|
| **J1 matin** — Fondamentaux | Plateforme de diffusion d'événements, brokers/topics/partitions/segments, rétention, réplication, API Kafka, nouveautés 4.0, **Zookeeper → KRaft** | [Module 01 — Cluster & Infra](../day-01-foundations/module-01-cluster/) (stack `apache/kafka` KRaft + [guide infra](../day-01-foundations/module-01-cluster/infra/)) |
| **J1 matin** — Installation & architecture | Installation, hardware, fichiers journaux, chemins lecture/écriture, partitions & consumer groups, alternatives architecturales | [Module 01 — Cluster & Infra](../day-01-foundations/module-01-cluster/) |
| **J1 après-midi** — Producers | Architecture producer, **partitionnement par clés**, acks, `producer.properties`, batching | [LAB 1.2a](../day-01-foundations/module-02-producer/lab-1.2a-producer-basic/) · [LAB 1.2b](../day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/) · [LAB 1.2c](../day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/) |
| **J2 matin** — Consumers | Partitions & scalabilité, `consumer.properties`, gestion des offsets, optimisation des fetch | [LAB 1.3a](../day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/) · [LAB 1.3b](../day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/) · [LAB 1.3c](../day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/) |
| **J2 matin** — Gestion des schémas | Introduction Avro, schémas `.avsc`, **Schema Registry** | [LAB 2.1a — Sérialisation](../day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/) — **chapitre théorique complet** (intro Avro, anatomie `.avsc`, registry, compatibilité BACKWARD/FORWARD/FULL, wire format) + **Avro réel** : auto-enregistrement `{topic}-value`, endpoints `/api/transactions/avro/*` (piste Python) |
| **J2 après-midi** — Kafka Streams | Motivations, fondamentaux, exploration d'une app Streams | [Module 05 — Streams & ksqlDB](../day-03-integration/module-05-kafka-streams-ksqldb/) |
| **J2 après-midi** — Kafka Connect | Connecteurs courants, mode standalone vs distribué, connecteur simple | [Module 06 — Kafka Connect (CDC)](../day-03-integration/module-06-kafka-connect/) |

!!! success "Au-delà du programme officiel"
    Ce repo couvre **en plus** du périmètre M2i : la résilience producer ([1.2c](../day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/)), l'idempotence avancée ([2.2a](../day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/)), les **transactions exactly-once** ([2.2b](../day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/)), les **DLT & retry consumer** ([2.3a](../day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/)), les **tests** ([Module 07](../day-03-integration/module-07-testing/)), l'**observabilité** Prometheus/OpenTelemetry ([Module 08](../day-03-integration/module-08-observability/)) et le déploiement **OpenShift**.

---

## 📋 Détail du programme officiel

### Jour 1 — Matin : Apache Kafka, les fondamentaux

- Plateforme de diffusion d'événements distribuée
- L'abstraction des logs dans la diffusion d'événements distribués
- Brokers, topics, partitions et segments
- Enregistrements (alias messages, événements)
- Politiques de rétention
- Producteurs, consommateurs et sérialisation
- La réplication
- Présentation des API Kafka (Producer, Consumer, Streams, Connect, Admin)
- Les nouveautés de Kafka 4.0
- Impact du passage de Zookeeper à **KRaft**
- Stratégie de migration vers Kafka 4.0 et points à surveiller

**Installation et architecture** — installation et options avancées, considérations matérielles, fichiers journaux, réplication et fiabilité, chemins d'écriture et de lecture, partitions/consumer groups/scalability, alternatives architecturales, meilleures pratiques.

### Jour 1 — Après-midi : Producers sous Kafka

- L'architecture d'un Producer Kafka
- Le partitionnement basé sur les clés
- Kafka Acks
- Configuration des paramètres (`producer.properties`)
- Utilisation du batching

### Jour 2 — Matin : Consumers sous Kafka

- Les partitions : évolutivité et tolérance aux pannes
- Configuration des consumers (`consumer.properties`)
- L'API consumer pour gérer les offsets
- Optimiser les requêtes de récupération

**Gestion des schémas** — introduction à Avro, les schémas Avro, utilisation du Schema Registry.

### Jour 2 — Après-midi : Kafka Streams & Connect

- Les motivations pour Kafka Streams
- Les fondamentaux de Kafka Streams
- Exploration d'une application Kafka Streams
- Kafka Connect : connecteurs couramment utilisés, mode autonome vs distribué

---

!!! note "Source"
    Programme officiel M2i Formation — réf. `BIG-KAFKA`, contenu mis à jour le 17/07/2026.
    [📄 PDF original](../M2I-Program/M2i-BIG-KAFKA-Ingestion-Kafka-4.0.pdf) — m2iformation.fr
