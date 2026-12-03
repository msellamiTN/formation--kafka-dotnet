# Programme M2i — BIG-KAFKA : Ingestion de données avec Kafka 4.0

> 📋 **Référence officielle** : BIG-KAFKA — **2 jours (14 h00)** — formation délivrée
> en présentiel ou distanciel — contenu mis à jour le 17/07/2026.
> Ce document est le **déroulé complet** de la formation, chaque item du programme
> officiel mappé sur son contenu exact dans ce repository.
>
> 🏠 [Retour à l'index principal](./README.md)

## 🎯 Objectifs de formation (programme officiel)

À l'issue de cette formation, vous serez capable de :

1. Reconnaître les nouveautés et avantages pratiques de Kafka 4.0
2. Décrire l'architecture de Kafka et son mode de fonctionnement dans un contexte multi-locataires
3. Publier et récupérer des données vers un cluster Kafka 4.0
4. Créer vos producers/consumers avec leurs fichiers de configuration personnalisés
5. Définir des schémas Avro et utiliser le Schema Registry
6. Utiliser l'API Streams pour des traitements temps réel
7. Configurer Kafka Connect et développer un connecteur simple

**Public** : développeurs d'applications, architectes — **Prérequis** : Java **ou** C# **ou** Python.
*(Ce repository couvre les trois langages — chaque stagiaire suit la piste de son prérequis.)*

---

## 🌅 JOUR 1 — Matin (9h00 – 12h00)

### Bloc cours — Apache Kafka, les fondamentaux (1 h 30)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| Plateforme de diffusion d'évènements distribuée | [Module 01 §1-2](./day-01-foundations/module-01-cluster/README.md) |
| L'abstraction des logs dans la diffusion d'évènements distribués | Module 01 — section 10 « l'abstraction de log » |
| Brokers, topics, partitions et segments | Module 01 §3-4 |
| Enregistrements (alias messages, événements) | Module 01 §3 |
| Politiques de rétention | Module 01 §4 → TP 1.1b |
| Producteurs, consommateurs et sérialisation | Module 01 §6 |
| La réplication | Module 01 §4 + chemin d'écriture §10 |
| **Présentation des API Kafka (Producer, Consumer, Streams, Connect, Admin)** | Module 01 — section 11 (les 5 APIs, chacune mappée à son TP) |
| Les nouveautés de Kafka 4.0 | Module 01 §5 — KIP-848/896, suppression ZK, Java 17 |
| Impact du passage de Zookeeper à KRaft | Module 01 §5 — architecture comparée |
| Stratégie de migration vers Kafka 4.0 et points à surveiller | Module 01 §5 — procédure 4 étapes, rollback |

### Bloc cours — Installation et architecture (1 h)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| Installation et options avancées | Module 01 — 4 environnements (docker/k3s/OpenShift/sandbox) |
| Considérations matérielles (hardware) | Module 01 — section 8 (sizing, règle empirique disque) |
| Fichiers journaux de Kafka | → TP 1.1b (segments/.index/.timeindex sur disque) |
| Réplication et fiabilité | Module 01 §4 + ISR §10 |
| Chemins d'écriture et de lecture de Kafka | Module 01 — section 10 (zero-copy, page cache) |
| Partitions, consumer groups et scalability | Module 01 §3-4 |
| Alternatives architecturales, avantages et inconvénients | Module 01 — section 9 (multi-DC/MM2/stretch/managé) |
| Meilleures pratiques architecturales | Module 01 — section 12 |

### 🧪 TP du matin (programme : *« démonstration d'un pipeline de traitement en temps réel »*)

| TP | Durée | Contenu |
|----|-------|---------|
| Prise en main — [Module 01](./day-01-foundations/module-01-cluster/README.md) étapes 0-6 | 30 min | démarrage cluster, création topics, production/consommation console en direct |

**✅ Checkpoint matin** : le stagiaire sait démarrer la stack, créer un topic, produire
et consommer — et peut situer chaque concept du cours dans ce qu'il vient de manipuler.

---

## 🌇 JOUR 1 — Après-midi (13h30 – 16h30)

### 🧪 TP — Installation et configuration de Kafka 4.0 (45 min)

> *« Exemples de travaux pratiques : Installation et configuration de Kafka 4.0 —
> Prise en main de Kafka 4.0 à travers des exemples »*

**[lab-1.1a — configuration du broker](./day-01-foundations/module-01-cluster/lab-1.1a-broker-configuration/README.md)** —
`server.properties` réel monté dans le conteneur, scalabilité/durabilité, reconfiguration
dynamique à chaud, `auto.create.topics.enable=false` en conditions réelles.

**[lab-1.1b — rétention & segments](./day-01-foundations/module-01-cluster/lab-1.1b-retention-segments/README.md)** (30 min) —
mise en pratique immédiate : exploration des segments sur disque dans les chemins
appris au TP précédent.

### Bloc cours — Producers sous Kafka (45 min)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| L'architecture d'un Producer Kafka | Module 01 §6 + lab 1.2a |
| Le partitionnement basé sur les clés | lab 1.2b |
| Kafka Acks | labs 1.2a/1.2c + lab 1.2d §4 |
| Configuration des paramètres | lab 1.2d — fichier annoté paramètre par paramètre |
| **Créer un fichier "producer.properties" personnalisé** | **[lab-1.2d](./day-01-foundations/module-02-producer/lab-1.2d-producer-properties/README.md)** — exactement ce livrable |
| Utilisation du Batching | lab 1.2d §3 — expérience comparative linger/batch/compression |

### 🧪 TP — Utilisation de l'API Producer sur des exemples (1 h 30)

| # | Lab | Contenu | Pistes |
|---|-----|---------|--------|
| 1.2a | [producer basique](./day-01-foundations/module-02-producer/lab-1.2a-producer-basic/README.md) | produce, acks, round-robin | 🔵☕🐍 |
| 1.2b | [producer avec clé](./day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/README.md) | partitionnement par clé, ordering | 🔵☕🐍 |
| 1.2c | [erreurs & DLQ](./day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/README.md) | retry, circuit breaker, DLQ | 🔵☕🐍 |
| 1.2d | [producer.properties](./day-01-foundations/module-02-producer/lab-1.2d-producer-properties/README.md) | fichier personnalisé + batching | CLI |

**✅ Checkpoint J1** : le stagiaire produit des messages avec clé, comprend le
partitionnement, sait lire une DLQ et justifier `linger.ms`/`batch.size`.

---

## 🌅 JOUR 2 — Matin (9h00 – 12h00)

### Bloc cours — Consumers sous Kafka (1 h)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| Les partitions et leurs rôles dans l'évolutivité et la tolérance aux pannes | module 01 §3-4 + lab 1.3b |
| Configuration des consumers | lab 1.3d — fichier annoté |
| **Créer un fichier "consumer.properties" personnalisé** | **[lab-1.3d](./day-01-foundations/module-03-consumer/lab-1.3d-consumer-properties/README.md)** |
| Utiliser l'API du consommateur pour gérer les décalages | lab 1.3c/1.3d — `--reset-offsets`, LAG |
| Optimiser les requêtes de récupération | lab 1.3d — fetch.min/max.bytes |

### 🧪 TP — API Consumer (1 h)

| # | Lab | Contenu | Pistes |
|---|-----|---------|--------|
| 1.3a | [consumer basique](./day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/README.md) | subscribe, poll, auto-commit | 🔵☕🐍 |
| 1.3b | [consumer groups](./day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/README.md) | répartition partitions, rebalancing | 🔵☕🐍 |
| 1.3c | [commit manuel](./day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/README.md) | gestion des décalages, idempotence | 🔵☕🐍 |
| 1.3d | [consumer.properties](./day-01-foundations/module-03-consumer/lab-1.3d-consumer-properties/README.md) | fichier personnalisé + reset offsets | CLI |

### Bloc cours + TP — Gestion des schémas dans Kafka (1 h 30)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| Introduction à Avro | lab 2.1a — Step 10 §10.1-10.2 (wire format `[0x00][schemaId][payload]`) |
| Les schémas Avro | lab 2.1a §10.3 — defaults, unions nullables |
| Utilisation du Schema Registry | Apicurio dans la stack — API `ccompat/v7` |

🧪 **TP officiel** : *« Définition d'un schéma Avro, enregistrement dans Schema Registry,
et production de messages Avro »* — **[lab-2.1a Step 10](./day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/README.md)**
(certifié : le roundtrip vérifie le magic byte `0x00` en direct, comparaison tailles JSON/Avro)

**✅ Checkpoint J2 matin** : le stagiaire consomme en groupe, reset des offsets en
connaissance de cause, et produit un message Avro enregistré dans le registry.

---

## 🌇 JOUR 2 — Après-midi (13h30 – 16h30)

### Bloc cours — Kafka Streams (45 min)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| Les motivations pour Kafka Streams | [module-05](./day-03-integration/module-05-kafka-streams-ksqldb/README.md) |
| Les fondamentaux de Kafka Streams | KStream/KTable, topologie, state stores |
| Exploration d'une application Kafka Streams | l'application sales du module |

🧪 **TP officiels** : *« utilisation de l'API Streams sur des exemples »* +
*« création d'une application Kafka Streams pour effectuer des traitements en temps
réel »* — pipeline complet du module-05 : `sales-events` → enrichissement → agrégations
windowées → `enriched-sales`/`sales-per-minute`.

### Bloc cours — Kafka Connect (45 min)

| Item du programme officiel | Où dans le repo |
|----------------------------|-----------------|
| Les connecteurs couramment utilisés | [module-06](./day-03-integration/module-06-kafka-connect/README.md) — File, JDBC, Debezium CDC |
| **Différences entre le mode autonome et le mode distribué** | module-06 — section standalone vs distribué (tableau + démo standalone) |

🧪 **TP officiels** :

| TP programme | Réalisation repo |
|--------------|------------------|
| *« Configurer et utiliser Kafka Connect »* | déploiement worker distribué + REST API (module-06) |
| *« Développement d'un connecteur simple »* | **[custom-connector](./day-03-integration/module-06-kafka-connect/custom-connector/)** — `BankingTransactionSourceConnector` Java, compilation guidée, déploiement dans le worker |
| *« Produire des données à Kafka et les consommer en temps réel »* | le connecteur génère des transactions e-banking consommées en direct |
| *« Création d'une application Streams temps réel »* | boucle finale : connecteur → topic → application Streams → consommation |

**✅ Checkpoint J2 après-midi / fin de formation** : le stagiaire assemble la chaîne
complète — **source Connect → topic Kafka → traitement Streams → consommation** —
et peut expliquer chaque maillon.

---

## 🎓 Évaluation de fin de stage (M2i BOOST)

Le programme inclut **M2i BOOST** : 30 jours d'accompagnement personnalisé post-formation.
Proposition d'évaluation finale inspirée des checkpoints :

1. Démarrer le cluster et prouver sa configuration (`server.properties` monté, quorum)
2. Produire en Avro vers le registry, consommer en consumer group
3. Diagnostiquer un cas cassé (ex. `auto.create.topics.enable=false` + topic manquant)
4. Expliquer le trio durabilité sur un scénario de panne

## 🎓 Modules complémentaires (hors programme BIG-KAFKA)

Disponibles pour les stagiaires rapides, l'autoformation ou une éventuelle journée
supplémentaire : idempotence/transactions ([lab-2.2/2.2b](./day-02-development/module-04-advanced-patterns/)),
DLT & retry avancés ([lab-2.3a](./day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/README.md)),
testing ([module-07](./day-03-integration/module-07-testing/README.md)),
observabilité Prometheus/Grafana ([module-08](./day-03-integration/module-08-observability/README.md)),
atelier capstone cluster de zéro ([lab-1.1c](./day-01-foundations/module-01-cluster/lab-1.1c-build-cluster-scratch/README.md)).

## 🛠️ Notes formateur

| Sujet | Note |
|-------|------|
| Environnement | VM ou poste avec Docker — `scripts/up.sh` + `bootstrap-topics.sh` (10 min avant la session) |
| Recreate broker | toute édition de `infra/config/*.properties` exige `--force-recreate kafka` |
| Timing | `Started` ≠ prêt — attendre `(healthy)` avant tout test (5-10 s) |
| Piège console | toujours `docker exec -it` pour producer/consumer console |
| Certification | les 3 pistes sont testées de bout en bout (Python 74/74, .NET 90/90, Java 78/78) — tout ce que vous montrez fonctionne |
