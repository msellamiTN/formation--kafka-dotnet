# Module 01 - Architecture du Cluster Kafka (KRaft) - Formation Auto-rythmée

<!-- nav-sequence -->
> [🏠 index](../../README.md) · [lab 1.1a — config broker ➡️](lab-1.1a-broker-configuration/README.md)


## Durée estimée

> 📖 **Théorie associée** : [Bloc 1.1 — Introduction & Architecture](../../docs/COURS.md) · [🚀 Démarrage cluster](../../docs/DEMARRAGE.md) · 🏠 [Vue d'ensemble Jour 1](../README.md) · [Module 02 — Producer ➡️](../module-02-producer/)

⏱️ **30-45 minutes**

## Objectifs pédagogiques

À la fin de ce module, vous serez capable de :

1. ✅ Comprendre l'architecture d'un cluster Kafka avec KRaft (sans ZooKeeper)
2. ✅ Démarrer et arrêter un cluster Kafka local via Docker Compose
3. ✅ Vérifier l'état de santé du cluster
4. ✅ Créer un topic avec plusieurs partitions
5. ✅ Produire et consommer des messages via la ligne de commande
6. ✅ Naviguer dans Kafka UI pour visualiser les messages

---

## 📖 Partie Théorique

> 💡 **Approche pédagogique** : Ce module combine théorie et pratique. Chaque concept est illustré par des diagrammes, des cas d'usage réels et des exercices pratiques.

### 1. Qu'est-ce que Apache Kafka ?

**Apache Kafka** est une plateforme de streaming distribuée open-source, initialement développée par LinkedIn et maintenant maintenue par la Apache Software Foundation. C'est le **système nerveux central** des architectures microservices modernes.

#### 🎯 Pourquoi Kafka est essentiel pour les microservices ?

![Architecture Event-Driven](./assets/kafka-event-driven-architecture.svg)

> **Scénario réel** : Imaginez un site e-commerce avec des services Order, Payment, Inventory et Notification. Sans Kafka, chaque service doit connaître et appeler directement les autres. Avec Kafka, ils communiquent via des événements, totalement découplés.

#### Cas d'usage principaux

```mermaid
mindmap
  root((Apache Kafka))
    Messaging
      File d'attente de messages
      Pub/Sub
      Découplage des systèmes
    Streaming
      Traitement temps réel
      ETL en continu
      Agrégation de données
    Stockage
      Log distribué
      Event Sourcing
      Audit trail
    Intégration
      Microservices
      CDC (Change Data Capture)
      Data Pipeline
```

#### Caractéristiques clés

| Caractéristique | Description |
|-----------------|-------------|
| **Haute performance** | Millions de messages/seconde avec latence < 10ms |
| **Scalabilité horizontale** | Ajout de brokers sans interruption |
| **Durabilité** | Messages persistés sur disque, répliqués |
| **Tolérance aux pannes** | Réplication automatique, failover |
| **Ordre garanti** | Au sein d'une partition |

#### 🆚 Kafka vs Message Queues Traditionnels

![Kafka vs MQ](./assets/kafka-vs-traditional-mq.svg)

> **Point clé** : Contrairement aux MQ traditionnels (RabbitMQ, ActiveMQ) où les messages sont supprimés après lecture, Kafka conserve les messages. Cela permet le **replay**, l'**event sourcing** et la lecture par **plusieurs consumers indépendants**.

---

### 2. Bénéfices de Kafka pour les Microservices

![Bénéfices Kafka](./assets/kafka-benefits.svg)

#### Tableau comparatif détaillé

| Critère | Sans Kafka (Appels REST) | Avec Kafka (Event-Driven) |
|---------|--------------------------|---------------------------|
| **Couplage** | Fort (services se connaissent) | Faible (via événements) |
| **Disponibilité** | Si un service tombe, tout s'arrête | Les événements sont persistés |
| **Scalabilité** | Chaque service doit gérer la charge | Kafka absorbe les pics |
| **Historique** | Pas de trace | Replay possible |
| **Ajout de features** | Modifier plusieurs services | Ajouter un consumer |

#### Exemple concret : E-commerce

```mermaid
sequenceDiagram
    participant Client
    participant OrderService
    participant Kafka
    participant PaymentService
    participant InventoryService
    participant NotificationService
    participant AnalyticsService

    Client->>OrderService: POST /orders
    OrderService->>Kafka: Publish "OrderCreated"
    
    par Traitement parallèle
        Kafka-->>PaymentService: Consume "OrderCreated"
        PaymentService->>Kafka: Publish "PaymentProcessed"
    and
        Kafka-->>InventoryService: Consume "OrderCreated"
        InventoryService->>Kafka: Publish "StockReserved"
    and
        Kafka-->>AnalyticsService: Consume "OrderCreated"
        Note right of AnalyticsService: Mise à jour KPIs
    end
    
    Kafka-->>NotificationService: Consume "PaymentProcessed"
    NotificationService->>Client: Email "Commande confirmée"
```

> **Avantage** : Chaque service est **indépendant**. Ajouter un service Fraud Detection ? Il suffit de s'abonner au topic `orders` !

---

### 3. Patterns Microservices avec Kafka

![Patterns Microservices](./assets/kafka-microservices-patterns.svg)

#### 🔄 Pattern 1 : Saga (Transactions Distribuées)

Gestion des transactions multi-services sans 2PC (Two-Phase Commit).

```mermaid
flowchart LR
    subgraph "Saga Orchestrée"
        O[Order Service] -->|1. Create| Kafka1[📨 order-events]
        Kafka1 -->|2. Reserve| P[Payment Service]
        P -->|3. Confirm| Kafka2[📨 payment-events]
        Kafka2 -->|4. Ship| S[Shipping Service]
    end
    
    subgraph "Compensation (si échec)"
        S -.->|❌ Échec| Kafka3[📨 compensation]
        Kafka3 -.->|Refund| P
        Kafka3 -.->|Cancel| O
    end
```

**Cas d'usage** : E-commerce, réservation de voyage, workflow bancaire

#### 📊 Pattern 2 : CQRS (Command Query Responsibility Segregation)

Séparation des modèles de lecture et d'écriture pour des performances optimales.

```mermaid
flowchart TB
    subgraph "Write Side"
        API[API] -->|Commands| WS[Write Service]
        WS -->|Events| Kafka[📨 Kafka]
    end
    
    subgraph "Read Side"
        Kafka -->|Sync| RS1[Read Service 1<br/>PostgreSQL]
        Kafka -->|Sync| RS2[Read Service 2<br/>Elasticsearch]
        Kafka -->|Sync| RS3[Read Service 3<br/>Redis Cache]
    end
    
    Client -->|Queries| RS1
    Client -->|Search| RS2
    Client -->|Fast Read| RS3
```

**Cas d'usage** : Reporting temps réel, dashboards, recherche full-text

#### 📜 Pattern 3 : Event Sourcing

L'état est reconstruit à partir de l'historique des événements.

```mermaid
flowchart LR
    subgraph "Event Store (Kafka)"
        E1[AccountCreated<br/>+1000€]
        E2[MoneyDeposited<br/>+500€]
        E3[MoneyWithdrawn<br/>-200€]
        E4[MoneyTransferred<br/>-300€]
    end
    
    E1 --> E2 --> E3 --> E4
    
    E4 -->|Replay| State[État actuel<br/>Solde: 1000€]
```

**Avantages** :

- ✅ Audit trail complet
- ✅ Replay à n'importe quel point dans le temps
- ✅ Debug facilité (qu'est-ce qui s'est passé ?)

**Cas d'usage** : Finance, santé, conformité réglementaire

#### 💀 Pattern 4 : Dead Letter Topic (DLT)

Gestion robuste des erreurs avec retry et quarantaine.

```mermaid
flowchart LR
    Main[📨 main-topic] --> Consumer
    Consumer -->|Success| Process[✅ Traitement OK]
    Consumer -->|Retry 1,2,3| Retry[🔄 Retry Topic]
    Retry -->|Max retries| DLT[💀 Dead Letter Topic]
    DLT --> Manual[👤 Intervention manuelle]
```

**Configuration recommandée** :

| Paramètre | Valeur | Description |
|-----------|--------|-------------|
| `max.retries` | 3 | Nombre de tentatives |
| `retry.backoff.ms` | 1000 | Délai initial entre retries |
| `backoff.multiplier` | 2 | Backoff exponentiel |

#### 🏢 Cas d'usage par industrie

```mermaid
mindmap
  root((Kafka par Industrie))
    Finance
      Trading temps réel
      Détection de fraude
      Réconciliation
      Audit trail
    E-commerce
      Gestion des commandes
      Recommandations
      Inventaire temps réel
      Notifications
    IoT
      Télémétrie
      Alertes
      Maintenance prédictive
    Santé
      Dossiers patients
      Monitoring vital
      Conformité HIPAA
    Média
      Streaming vidéo
      Analytics engagement
      Personnalisation
```

| Industrie | Cas d'usage principal | Patterns utilisés |
|-----------|----------------------|-------------------|
| **Finance** | Trading haute fréquence | Event Sourcing, CQRS |
| **E-commerce** | Gestion des commandes | Saga, DLT |
| **IoT** | Télémétrie capteurs | Stream Processing |
| **Santé** | Dossiers patients | Event Sourcing, Audit |
| **Télécoms** | Facturation temps réel | CDC, Stream Processing |
| **Transport** | Tracking véhicules | Geo-partitioning |

> 💡 **À retenir** : Kafka est utilisé par LinkedIn (7+ trillions msg/jour), Netflix, Uber, Airbnb, et des milliers d'entreprises pour des cas d'usage critiques.

---

### 4. Architecture de Kafka

#### Vue d'ensemble

```mermaid
flowchart TB
    subgraph Producers["📤 Producers"]
        P1["Application A"]
        P2["Application B"]
        P3["Service C"]
    end
    
    subgraph Cluster["🔷 Kafka Cluster"]
        subgraph B1["Broker 1"]
            T1P0["Topic1-P0<br/>Leader"]
            T1P1["Topic1-P1<br/>Follower"]
        end
        subgraph B2["Broker 2"]
            T1P0F["Topic1-P0<br/>Follower"]
            T1P1L["Topic1-P1<br/>Leader"]
        end
        subgraph B3["Broker 3"]
            T1P2["Topic1-P2<br/>Leader"]
        end
    end
    
    subgraph Consumers["📥 Consumers"]
        CG1["Consumer Group A"]
        CG2["Consumer Group B"]
    end
    
    P1 --> B1
    P2 --> B2
    P3 --> B3
    
    B1 --> CG1
    B2 --> CG1
    B3 --> CG2
    
    style Cluster fill:#e8f5e8
```

#### Composants fondamentaux

| Composant | Icône | Description |
|-----------|-------|-------------|
| **Broker** | 🖥️ | Serveur Kafka qui stocke les messages et sert les clients |
| **Topic** | 📁 | Catégorie logique pour organiser les messages |
| **Partition** | 📊 | Subdivision d'un topic pour la parallélisation |
| **Producer** | 📤 | Application qui envoie des messages |
| **Consumer** | 📥 | Application qui lit des messages |
| **Consumer Group** | 👥 | Ensemble de consumers qui se partagent la lecture |

---

### 3. Topics et Partitions

#### Concept de Topic

Un **Topic** est un flux de messages nommé. C'est la catégorie dans laquelle les messages sont publiés.

```mermaid
flowchart LR
    subgraph Topic["📁 Topic: orders"]
        P0["Partition 0<br/>━━━━━━━━━━━━"]
        P1["Partition 1<br/>━━━━━━━━━━━━"]
        P2["Partition 2<br/>━━━━━━━━━━━━"]
    end
    
    Producer["📤 Producer"] --> Topic
    Topic --> Consumer["📥 Consumer"]
```

#### Anatomie d'une Partition

Une **Partition** est un log ordonné et immuable de messages :

```
Partition 0:
┌─────┬─────┬─────┬─────┬─────┬─────┬─────┬─────┐
│  0  │  1  │  2  │  3  │  4  │  5  │  6  │  7  │  ← Offsets
├─────┼─────┼─────┼─────┼─────┼─────┼─────┼─────┤
│ Msg │ Msg │ Msg │ Msg │ Msg │ Msg │ Msg │ Msg │  ← Messages
└─────┴─────┴─────┴─────┴─────┴─────┴─────┴─────┘
                                              ↑
                                         Nouveaux messages
                                         (append-only)
``` 

#### Pourquoi plusieurs partitions ?

```mermaid
flowchart TB
    subgraph Single["❌ 1 Partition = Goulot d'étranglement"]
        S1["Consumer 1"] --> SP["Partition 0"]
        S2["Consumer 2"] -.->|"attend"| SP
        S3["Consumer 3"] -.->|"attend"| SP
    end
    
    subgraph Multi["✅ 3 Partitions = Parallélisme"]
        M1["Consumer 1"] --> MP0["Partition 0"]
        M2["Consumer 2"] --> MP1["Partition 1"]
        M3["Consumer 3"] --> MP2["Partition 2"]
    end
```

| Nombre de partitions | Avantages | Inconvénients |
|----------------------|-----------|---------------|
| **1** | Ordre global garanti | Pas de parallélisme |
| **3-10** | Bon équilibre | Standard pour la plupart des cas |
| **100+** | Très haut débit | Plus de ressources, latence accrue |

---

### 4. Offsets et Consommation

#### Qu'est-ce qu'un Offset ?

L'**Offset** est la position unique d'un message dans une partition. C'est un entier croissant.

```mermaid
flowchart LR
    subgraph Partition["Partition 0"]
        O0["Offset 0<br/>Message A"]
        O1["Offset 1<br/>Message B"]
        O2["Offset 2<br/>Message C"]
        O3["Offset 3<br/>Message D"]
        O4["Offset 4<br/>Message E"]
    end
    
    O0 --> O1 --> O2 --> O3 --> O4
    
    Consumer["📥 Consumer<br/>Position: Offset 3"]
    Consumer -.->|"Lit"| O3
```

#### Gestion des Offsets

| Mode | Description | Cas d'usage |
|------|-------------|-------------|
| **Earliest** | Lire depuis le début | Retraitement complet |
| **Latest** | Lire les nouveaux messages uniquement | Temps réel |
| **Specific** | Lire depuis un offset précis | Reprise après erreur |

---

### 5. Mode KRaft vs ZooKeeper

#### Évolution de l'architecture

```mermaid
timeline
    title Évolution de Kafka
    2011 : Kafka créé par LinkedIn avec ZooKeeper
    2017 : KIP-500 proposé (suppression ZooKeeper)
    2022 : KRaft en production (Kafka 3.3)
    2024 : ZooKeeper déprécié (Kafka 4.0)
```

#### Comparaison

```mermaid
flowchart TB
    subgraph Old["❌ Ancienne Architecture (ZooKeeper)"]
        ZK["🔷 ZooKeeper<br/>Coordination"]
        KB1["Kafka Broker 1"]
        KB2["Kafka Broker 2"]
        KB3["Kafka Broker 3"]
        
        ZK <--> KB1
        ZK <--> KB2
        ZK <--> KB3
    end
    
    subgraph New["✅ Nouvelle Architecture (KRaft)"]
        KC1["Kafka 1<br/>Broker + Controller"]
        KC2["Kafka 2<br/>Broker + Controller"]
        KC3["Kafka 3<br/>Broker + Controller"]
        
        KC1 <-->|"Raft"| KC2
        KC2 <-->|"Raft"| KC3
        KC3 <-->|"Raft"| KC1
    end
```

| Aspect | ZooKeeper | KRaft |
|--------|-----------|-------|
| **Composants** | Kafka + ZooKeeper | Kafka seul |
| **Complexité** | Élevée | Réduite |
| **Performances** | Bonnes | Meilleures |
| **Scalabilité** | Limitée par ZK | Améliorée |
| **Démarrage** | Lent | Rapide |

#### Les nouveautés de Kafka 4.0

| Nouveauté | Détail | Impact pratique |
|-----------|--------|-----------------|
| **ZooKeeper supprimé** | KRaft est le seul mode — le code ZK est retiré, les outils de migration ZK→KRaft aussi | Un cluster 4.0 est *forcément* KRaft ; impossible de migrer ZK→KRaft *depuis* la 4.0 |
| **Rebalance consumer nouvelle génération (KIP-848)** | Le protocole de rebalance coopératif côté broker devient GA — rebalances incrémentaux, moins de « stop-the-world » | Consumer groups plus stables sur les gros déploiements ; activation par configuration |
| **Fin du support des très vieux clients (KIP-896)** | Les versions de protocole antérieures à 2.1 sont retirées | Un client Kafka **< 2.1 ne peut plus se connecter** à un broker 4.0 — audit obligatoire avant migration |
| **Java 17 requis** | Broker, Connect et les outils exigent Java 17 (clients : Java 11+) | Vérifier les runtimes des workers Connect et des services hérités |
| **EOS v1 retiré** | Exactly-once semantics v1 supprimé — seul EOS v2 subsiste | Les applications Streams très anciennes configurées EOS v1 doivent être migrées avant |
| **Tiered storage maturant (KIP-405)** | Stockage hiérarchisé : segments froids déportés vers le stockage objet | Rétention longue durée à coût réduit — à évaluer pour les usages d'archivage |

> 💡 **Le point clé pour la formation** : la 4.0 est une version de *nettoage* — elle retire plus
> qu'elle n'ajoute. C'est précisément ce qui rend la préparation de la migration importante.

#### Stratégie de migration vers Kafka 4.0

**Règle d'or : on ne migre jamais ZooKeeper → KRaft en même temps que 3.x → 4.0.**

```
Étape 1          Étape 2             Étape 3              Étape 4
┌─────────────┐  ┌────────────────┐  ┌────────────────┐  ┌─────────────┐
│ Inventaire  │→ │ Clients ≥ 3.x  │→ │ ZK → KRaft     │→ │ Brokers     │
│ des clients │  │ (rolling)      │  │ (sur la 3.x !) │  │ 3.9 → 4.0   │
└─────────────┘  └────────────────┘  └────────────────┘  └─────────────┘
```

1. **Inventaire** : lister tous les clients (producers, consumers, Streams, Connect) et leurs
   versions de `kafka-clients`. Tout client < 2.1 est un **bloqueur** — il cessera de fonctionner
   après la migration du broker.
2. **Montée de version des clients d'abord** : les clients 3.x sont *forward-compatible* avec les
   brokers 4.0. Mettre à jour les applications **avant** de toucher aux brokers — jamais l'inverse.
3. **Migration ZK → KRaft sur la 3.x** : le pont de migration (mode « dual-write ») n'existe que
   sur les versions 3.x — il a été **supprimé en 4.0**. C'est le piège principal du calendrier.
4. **Rolling upgrade des brokers** : 3.9 → 4.0 broker par broker, en surveillant les partitions
   under-replicated entre chaque étape.

**Points de vigilance :**

| Point | Pourquoi c'est critique |
|-------|-------------------------|
| Kafka Streams | Compatibilité runtime stricte — vérifier la matrice officielle ; un rolling bounce peut être nécessaire (eager rebalancing retiré) |
| Connect workers | Java 17 obligatoire — un worker en Java 11 ne redémarrera pas |
| Clients non-Java | librdkafka, confluent-kafka-python, etc. ont leur propre matrice — vérifier les versions minimales annoncées par leurs mainteneurs |
| Rollback | Prévoir la procédure de retour arrière **avant** de commencer — un downgrade de broker 4.0 vers 3.x n'est pas supporté une fois les métadonnées converties |

---

### 6. Producer et Consumer

#### Le Producer

```mermaid
sequenceDiagram
    participant App as Application
    participant P as Producer
    participant K as Kafka Broker
    
    App->>P: send(topic, message)
    P->>P: Sérialisation
    P->>P: Partitionnement
    P->>K: Envoi au leader
    K->>K: Écriture sur disque
    K->>K: Réplication
    K-->>P: ACK (acknowledgment)
    P-->>App: Confirmation
```

#### Le Consumer

```mermaid
sequenceDiagram
    participant C as Consumer
    participant K as Kafka Broker
    participant App as Application
    
    C->>K: subscribe(topic)
    loop Polling
        C->>K: poll()
        K-->>C: Messages (batch)
        C->>App: Traitement
        C->>K: commit(offset)
    end
```

---

### 7. Diagramme d'architecture du Lab

#### Option A : Docker (Développement local)

```mermaid
flowchart TB
    subgraph Docker["🐳 Docker Environment"]
        subgraph KafkaContainer["Container: kafka"]
            KB["Apache Kafka<br/>Mode: KRaft<br/>Image: apache/kafka:latest"]
            KData[("📁 Volume<br/>kafka-data")]
        end
        
        subgraph UIContainer["Container: kafka-ui"]
            UI["Kafka UI<br/>Image: provectuslabs/kafka-ui"]
        end
        
        Network["🌐 Network: bhf-kafka-network"]
    end
    
    subgraph Host["💻 Votre Machine"]
        Terminal["🖥️ Terminal<br/>kafka-console-*"]
        Browser["🌐 Navigateur"]
    end
    
    Terminal -->|"Port 9092"| KB
    Browser -->|"Port 8090"| UI
    UI -->|"Port 29092<br/>(interne)"| KB
    KB --> KData
    
    KB --- Network
    UI --- Network
    
    style Docker fill:#e3f2fd
    style KafkaContainer fill:#e8f5e8
    style UIContainer fill:#fff3e0
```

#### Option B : K3s/OpenShift (Production-like)

```mermaid
flowchart TB
    subgraph K8s["☸️ Kubernetes (K3s)"]
        subgraph KafkaNS["Namespace: kafka"]
            subgraph Strimzi["Strimzi Operator"]
                SO["🔧 Cluster Operator"]
            end
            
            subgraph KafkaCluster["Kafka Cluster: bhf-kafka"]
                B0["Broker 0"]
                B1["Broker 1"]
                B2["Broker 2"]
                C0["Controller 0"]
                C1["Controller 1"]
                C2["Controller 2"]
            end
            
            subgraph Services["Services"]
                Bootstrap["bootstrap:9092"]
                External["NodePort:32092"]
            end
            
            KUI["Kafka UI<br/>NodePort:30808"]
        end
    end
    
    subgraph Host["💻 Votre Machine"]
        Kubectl["🖥️ kubectl"]
        Browser["🌐 Navigateur"]
    end
    
    SO -->|"manages"| KafkaCluster
    Kubectl -->|"NodePort 32092"| External
    Browser -->|"NodePort 30808"| KUI
    KUI --> Bootstrap
    Bootstrap --> B0 & B1 & B2
    
    style K8s fill:#e8f5e8
    style KafkaNS fill:#e3f2fd
    style Strimzi fill:#fff3e0
```

#### Option C : OpenShift Local (CRC)

```mermaid
flowchart TB
    subgraph OCP["🔴 OpenShift (CRC)"]
        subgraph KafkaNS2["Project: kafka"]
            subgraph Strimzi2["Strimzi Operator"]
                SO2["🔧 Cluster Operator"]
            end
            
            subgraph KafkaCluster2["Kafka Cluster: bhf-kafka"]
                B02["Broker 0"]
                C02["Controller 0"]
            end
            
            subgraph Routes["Routes (*.apps-crc.testing)"]
                KafkaRoute["kafka-bootstrap Route"]
                UIRoute["kafka-ui Route"]
            end
            
            KUI2["Kafka UI<br/>ClusterIP"]
        end
    end
    
    subgraph Host2["💻 Votre Machine"]
        OC["🖥️ oc / kubectl"]
        Browser2["🌐 Navigateur"]
    end
    
    SO2 -->|"manages"| KafkaCluster2
    OC -->|"TLS Route"| KafkaRoute
    Browser2 -->|"http://kafka-ui-kafka.apps-crc.testing"| UIRoute
    UIRoute --> KUI2
    KUI2 --> B02
    
    style OCP fill:#fce4ec
    style KafkaNS2 fill:#e3f2fd
    style Strimzi2 fill:#fff3e0
```

> 📝 **Note** : Sur OpenShift CRC (single-node), le cluster Kafka utilise 1 broker et 1 controller avec du stockage **éphémère**. Les scripts détectent automatiquement la plateforme et adaptent la configuration.

#### Option D : OpenShift Developer Sandbox (Cloud gratuit)

```mermaid
flowchart TB
    subgraph Sandbox["☁️ OpenShift Developer Sandbox"]
        subgraph NS["Namespace: username-dev"]
            subgraph KafkaSS["StatefulSet: kafka (KRaft)"]
                K0["kafka-0<br/>Broker + Controller"]
                K1["kafka-1<br/>Broker + Controller"]
                K2["kafka-2<br/>Broker + Controller"]
            end
            
            SVC["kafka-svc<br/>(Headless)"]
            
            subgraph UIDepl["Deployment: kafka-ui"]
                KUI3["Kafka UI<br/>:8080"]
            end
            
            UISVC3["kafka-ui-svc"]
        end
    end
    
    subgraph Local3["💻 Votre Machine"]
        OC3["🖥️ oc CLI"]
        Browser3["🌐 Navigateur"]
    end
    
    K0 <--> K1
    K1 <--> K2
    K2 <--> K0
    
    K0 --- SVC
    K1 --- SVC
    K2 --- SVC
    
    SVC --> KUI3
    KUI3 --> UISVC3
    
    OC3 -->|"port-forward"| UISVC3
    Browser3 -->|"localhost:8080"| OC3
    
    style Sandbox fill:#e8f5e8
    style KafkaSS fill:#e3f2fd
    style UIDepl fill:#fff3e0
```

> 📝 **Note** : Le Sandbox ne supporte pas les Opérateurs (Strimzi). Kafka est déployé via des manifests YAML natifs. L'accès se fait via `oc port-forward` car les Routes externes sont limitées.
>
> 📖 **Guide complet** : Voir [kafka-sandbox/README.md](kafka-sandbox/README.md) pour le tutoriel détaillé.

### 8. Considérations matérielles (hardware)

Kafka est avant tout un système **d'E/S disque séquentielles** — le dimensionnement suit cette logique :

| Ressource | Recommandation | Pourquoi |
|-----------|----------------|----------|
| **Disque** | SSD/NVMe, volumes dédiés par `log.dir` | Les écritures sont séquentielles et append-only — le facteur limitant est le débit soutenu, pas les IOPS aléatoires |
| **RAM** | 6 Go heap broker max, le reste à l'**OS page cache** | Kafka lit massivement via le page cache — 64 Go de RAM système servent mieux que 32 Go de heap |
| **CPU** | 8-16 cœurs par broker en production | Compression (lz4/zstd) et TLS consomment du CPU ; au-delà, scaler en nombre de brokers |
| **Réseau** | 10 GbE minimum en production | La réplication multiplie le trafic : 100 Mo/s d'ingress = 100 Mo/s de réplication supplémentaire par réplica |
| **RAID** | JBOD multi-`log.dirs` préféré au RAID | Kafka gère lui-même la redondance par réplication — le RAID-5/6 ajoute de la latence sans bénéfice de fiabilité |

> 💡 **Règle empirique de sizing** : dimensionner le disque pour `débit × rétention × facteur de
> réplication × 1.3` (marge). Exemple : 10 Mo/s × 7 jours × RF 3 sur 3 brokers ≈ 6 To par broker.

### 9. Alternatives architecturales

| Architecture | Avantages | Inconvénients | Quand la choisir |
|--------------|-----------|---------------|------------------|
| **Cluster unique multi-AZ** | Simple, une seule vérité, latence intra-cluster faible | Pas de survie à la perte d'une région | Cas par défaut — couvre la majorité des besoins |
| **Multi-cluster + MirrorMaker 2** | DR inter-région, isolation des charges, migration progressive | Complexité opérationnelle, offsets non transposables simplement, risque de divergence | Disaster recovery régional, conformité données par zone |
| **Stretch cluster inter-région** | Pas de réplication applicative à gérer | Latence réseau réplication synchrone, partition de vote KRaft délicate (quorum) | Régions très proches (< 10 ms RTT) — rare en pratique |
| **Kafka managé (Confluent Cloud, MSK…)** | Opérations déléguées, SLA, elasticité | Coût au volume, moins de contrôle bas niveau | Équipes plateforme réduites, focus produit |
| **Alternatives à Kafka** (Pulsar, Redpanda, Kinesis) | Pulsar : multi-tenancy native ; Redpanda : sans JVM, latence ; Kinesis : intégration AWS | Écosystème connecteurs/clients moins riche, compétences plus rares | Contraintes spécifiques (latence extrême, lock-in cloud assumé) |

> 🧭 **Point de discussion pour la formation** : la « meilleure » architecture n'existe pas en
> absolu — elle se déduit des SLO (RTO/RPO), du volume, de la latence cible et de la taille de
> l'équipe d'exploitation. Le cluster unique bien répliqué (RF=3, `min.insync.replicas=2`) reste
> la réponse correcte dans ~80 % des cas.

### 10. L'abstraction des logs — chemins d'écriture et de lecture

**L'idée fondatrice de Kafka** : tout est un *log* — une séquence **append-only, immutable et
ordonnée** d'enregistrements. Pas une base de données, pas une file de messages classique :
un journal où chaque écriture s'ajoute à la fin, où chaque message a une position (l'offset),
et où la lecture ne détruit rien. Toute la plateforme se déduit de cette abstraction :
la scalabilité (partitions = logs parallèles), la durabilité (réplication = copies du même log),
le rejeu (les offsets sont persistants), et les consumer groups (positions indépendantes dans
le même log).

#### Le chemin d'écriture — pourquoi c'est rapide

```
Producer → leader de partition → page cache OS → segment (.log) — append séquentiel
                                    │
                                    └── réplication vers les followers (ISR)
                                            │
                                            └── ack renvoyé quand les ISR ont écrit
```

| Clé de performance | Mécanisme |
|--------------------|-----------|
| Écritures **séquentielles** | append en fin de segment — pas de recherche sur disque, débit proche du maximum théorique |
| **Page cache** plutôt que heap | les écritures vont dans le cache OS — pas de `fsync` à chaque message |
| Durabilité par **réplication** | c'est la présence du message sur *plusieurs machines* qui le rend safe — pas le fsync local |

#### Le chemin de lecture — le zero-copy

```
Consumer → offset → .index (position) → segment → page cache → sendfile() → réseau
```

- L'`.index` mappe offset → position dans le fichier — lecture directe, pas de scan
- Les lectures récentes (**tail reads**, le cas dominant) sont servies **depuis la page cache** —
  le disque n'est même pas sollicité
- **`sendfile()` (zero-copy)** : les bytes passent du page cache à la socket **sans transiter
  par l'espace utilisateur de la JVM** — c'est pourquoi Kafka sert des dizaines de consumers
  à plein débit avec un CPU modeste

> 💡 Conséquence architecturale : c'est cette combinaison (séquentiel + page cache + zero-copy)
> qui explique la recommandation hardware — beaucoup de RAM système, heap modeste, disques rapides.

### 11. Les cinq API Kafka

| API | Rôle | Où vous la pratiquez dans la formation |
|-----|------|----------------------------------------|
| **Producer** | publier des enregistrements dans les topics | labs 1.2a/b/c, 2.2 — Java, .NET, Python |
| **Consumer** | lire les enregistrements, gérer offsets et groupes | labs 1.3a/b/c, 2.3 |
| **Streams** | traitement en temps réel *dans* Kafka (topologies, état local, fenêtrage) | module-05 |
| **Connect** | intégration avec les systèmes externes sans code (source/sink) | module-06 + connecteur custom |
| **Admin** | opérer le cluster : créer/altérer des topics, inspecter groupes et configurations | TPs CLI (`kafka-topics.sh`, `kafka-configs.sh`, `kafka-consumer-groups.sh`) — en Java : `AdminClient` |

> 🧩 Les quatre premières produisent ou consomment des **données** ; l'Admin API manipule les
> **métadonnées** du cluster. Toutes cinq parlent le même protocole réseau vers les brokers.

### 12. Meilleures pratiques architecturales

| Pratique | Recommandation | Pourquoi |
|----------|----------------|----------|
| **Le trio durabilité** | `replication.factor=3` + `min.insync.replicas=2` + `acks=all` | aucune perte tolérée à la panne d'un broker — attention, les trois sont nécessaires *ensemble* |
| **Partitions** | viser quelques dizaines par topic max ; penser en *parallélisme cible* | chaque partition est un fichier, une unité de rebalance — la sur-partition épuise le broker |
| **Taille des messages** | rester sous ~100 Ko ; au-delà, référencer (claim-check pattern) | les gros messages détruisent le batching et la page cache |
| **LAG avant tout** | monitorer le consumer lag comme métrique n°1 | c'est le signal précoce de tout incident de consommation |
| **Controllers dédiés** | clusters KRaft de production : séparer les nœuds controller des brokers à grande échelle | la stabilité du quorum ne doit pas dépendre de la charge données |
| **Capacité de rebalance** | provisionner ~30 % de headroom disque/réseau | une reconstruction de réplicas après panne multiplie transitoirement le trafic |
| **Nommage des topics** | convention stable, ex. `<domaine>.<entité>.<variante>` — exactement le pattern `banking.transactions*` de la formation | la gouvernance commence par l'adressabilité |
| **Pas de co-localisation** | brokers dédiés — ni applicatifs ni ZooKeeper tiers sur les mêmes hôtes | la page cache est la ressource critique — elle doit être prévisible |

---

## Ports et URLs

### 🐳 Mode Docker

| Service | Port | URL |
|---------|------|-----|
| Kafka (externe) | 9092 | `localhost:9092` |
| Kafka (interne Docker) | 29092 | `kafka:29092` |
| Kafka UI | 8090 | <http://localhost:8090> |
| Schema Registry (Apicurio) | 8081 | <http://localhost:8081> (`GET /apis/ccompat/v7/subjects`) |
| JupyterLab | 8888 | <http://localhost:8888> — token : `kafka-lab` |
| Portainer | 9443 / 8000 | <https://localhost:9443> — `setup_token` : `docker logs portainer 2>&1 \| grep -i setup_token` |
| Python (dev) | — | `docker exec -it python bash` |

### ☸️ Mode K3s

| Service | Port | URL |
|---------|------|-----|
| Kafka Bootstrap (interne) | 9092 | `bhf-kafka-kafka-bootstrap.kafka.svc:9092` |
| Kafka Bootstrap (externe) | 32092 | `<NODE_IP>:32092` |
| Kafka UI | 30808 | `<NODE_IP>:30808` |

### 🔴 Mode OpenShift (CRC)

| Service | URL |
|---|---|
| OpenShift Console | <https://console-openshift-console.apps-crc.testing> |
| Kafka Bootstrap (interne) | `bhf-kafka-kafka-bootstrap.kafka.svc:9092` |
| Kafka Bootstrap (externe) | Route TLS via `*.apps-crc.testing` |
| Kafka UI | <http://kafka-ui-kafka.apps-crc.testing> |
| Prometheus | <http://prometheus-monitoring.apps-crc.testing> |
| Grafana | <http://grafana-monitoring.apps-crc.testing> |

> ⚠️ Les URLs OpenShift nécessitent la configuration DNS. Voir [README-OPENSHIFT.md](infra/scripts/README-OPENSHIFT.md)

### ☁️ Mode OpenShift Sandbox

| Service | URL |
|---|---|
| OpenShift Console | <https://console.redhat.com/openshift/sandbox> |
| Kafka Bootstrap (interne) | `kafka-svc:9092` |
| Kafka UI (Port-forward) | <http://localhost:8080> (via `oc port-forward`) |
| Route Externe | *Souvent restreint dans le Sandbox gratuit* |


## Pré-requis

### 🐳 Mode Docker (Développement local)

- ✅ **Docker Desktop** ou **Docker Engine** (version 20.10+)
- ✅ **Docker Compose** plugin (`docker compose` - pas `docker-compose`)
- ✅ **Terminal** (Bash, PowerShell, ou autre)
- ✅ **Navigateur web** (Chrome, Firefox, Edge)

```bash
# Vérifier Docker
docker --version
# Attendu: Docker version 20.10+ ou supérieur

# Vérifier Docker Compose
docker compose version
# Attendu: Docker Compose version v2.x.x
```

### ☸️ Mode K3s (Production-like)

- ✅ **K3s** installé (voir `infra/scripts/02-install-k3s.sh`)
- ✅ **kubectl** configuré
- ✅ **Strimzi Operator** déployé
- ✅ **Kafka cluster** déployé via Strimzi
- ✅ **Terminal** (Bash, PowerShell, ou autre)
- ✅ **Navigateur web** (Chrome, Firefox, Edge)

```bash
# Vérifier kubectl
kubectl version --client
# Attendu: Client Version: v1.28+ ou supérieur

# Vérifier le cluster
kubectl get nodes
# Attendu: Au moins 1 node en status Ready

# Vérifier Kafka
kubectl get kafka -n kafka
# Attendu: bhf-kafka avec status Ready
```

> 📖 **Installation K3s + Kafka** : Voir les scripts dans `infra/scripts/`

### 🔴 Mode OpenShift Local (CRC)

- ✅ **OpenShift Local (CRC)** installé et démarré (voir `infra/scripts/install-openshift-local.sh`)
- ✅ **oc** CLI configuré (`oc login`)
- ✅ **kubectl** configuré (via `oc`)
- ✅ **Strimzi Operator** déployé
- ✅ **Kafka cluster** déployé via Strimzi
- ✅ **DNS** configuré pour `*.apps-crc.testing`
- ✅ **Navigateur web** (Chrome, Firefox, Edge)

```bash
# Démarrer CRC (résout automatiquement les problèmes courants)
./infra/scripts/07-start-openshift.sh

# Vérifier oc
oc version
# Attendu: Client Version: 4.x

# Vérifier le cluster CRC
oc status
crc status
# Attendu: CRC VM Running, OpenShift Running

# Vérifier Kafka
oc get kafka -n kafka
# Attendu: bhf-kafka avec status Ready
```

> 💡 **Démarrage quotidien** : Utilisez `./infra/scripts/07-start-openshift.sh` après un reboot — il corrige automatiquement les dnsmasq, libvirt et PATH.
>
> 📖 **Installation OpenShift + Kafka** : Voir [README-OPENSHIFT.md](infra/scripts/README-OPENSHIFT.md) et `infra/scripts/03-install-kafka.sh`

### ☁️ Mode OpenShift Sandbox

- ✅ **Compte Red Hat** (gratuit)
- ✅ **Environnement Sandbox** actif
- ✅ **oc** CLI installé et connecté (`oc login`)
- ✅ **Navigateur web**
- ❌ **Pas de Docker ni de gros RAM requis** sur votre machine !

```bash
# Vérifier la connexion
oc whoami
# Attendu: votre-email@example.com

# Vérifier le projet
oc project
# Attendu: Using project "votre-username-dev"
```

---

## 📚 Guide pas à pas

### Étape 0 - Positionnement dans le répertoire

**Objectif** : Se placer dans le bon répertoire de travail.

```bash
cd formation--kafka-dotnet/day-01-foundations/module-01-cluster/
```

**Vérification** :

```bash
ls -la scripts/ infra/scripts/
```

**Résultat attendu** : Vous devez voir les fichiers `up.sh`, `down.sh`, `start.sh`, `stop.sh`.

---

### Étape 1 - Démarrage du cluster Kafka

**Objectif** : Lancer le cluster Kafka en mode KRaft avec Kafka UI.

<details>
<summary>🐳 Mode Docker</summary>

**Explication** : Le script `up.sh` va :

1. Télécharger l'image `apache/kafka:latest` (si nécessaire)
2. Créer le réseau Docker `bhf-kafka-network`
3. Démarrer le conteneur Kafka en mode KRaft
4. Démarrer Kafka UI pour la visualisation

**Commande** :

```bash
./scripts/up.sh
```

**Résultat attendu** :

```
Starting Kafka KRaft SINGLE NODE...
Checking for existing containers...
[+] Running 7/7
 ✔ Network bhf-kafka-network     Created
 ✔ Container kafka               Started
 ✔ Container kafka-ui            Started
 ✔ Container schema-registry     Started
 ✔ Container python              Started
 ✔ Container jupyterlab          Started
 ✔ Container portainer           Started
✅ Kafka KRaft single-node is ready!
Kafka UI: <http://localhost:8090>
```

**⏱️ Temps d'attente** : 30-60 secondes pour le premier démarrage.

</details>

<details>
<summary>☸️ Mode K3s/OpenShift</summary>

**Explication** : Le cluster Kafka est déjà déployé via Strimzi. Vérifiez son état :

> ℹ️ Sur OpenShift/OKD, remplacez `kubectl` par `oc`.

**Commande** :

```bash
# Vérifier que le cluster Kafka est prêt
kubectl get kafka -n kafka

# Vérifier les pods Kafka
kubectl get pods -n kafka
```

**Résultat attendu (K3s)** :

```
NAME        CLUSTER     READY   WARNINGS
bhf-kafka   bhf-kafka   True    

NAME                                         READY   STATUS
bhf-kafka-broker-0                           1/1     Running
bhf-kafka-broker-1                           1/1     Running
bhf-kafka-broker-2                           1/1     Running
bhf-kafka-controller-3                       1/1     Running
bhf-kafka-controller-4                       1/1     Running
bhf-kafka-controller-5                       1/1     Running
bhf-kafka-entity-operator-xxxx               2/2     Running
kafka-ui-xxxx                                1/1     Running
strimzi-cluster-operator-xxxx                1/1     Running
```

**Résultat attendu (OpenShift CRC)** :

```
NAME        CLUSTER     READY   WARNINGS
bhf-kafka   bhf-kafka   True    

NAME                                         READY   STATUS
bhf-kafka-broker-0                           1/1     Running
bhf-kafka-controller-0                       1/1     Running
bhf-kafka-entity-operator-xxxx               2/2     Running
kafka-ui-xxxx                                1/1     Running
strimzi-cluster-operator-xxxx                1/1     Running
```

> 📝 **Note** : Si le cluster n'est pas déployé, exécutez `./infra/scripts/03-install-kafka.sh`

</details>

<details>
<summary>☁️ Mode OpenShift Sandbox</summary>

**Explication** : Le Sandbox ne permet pas Strimzi. Nous utilisons des manifests natifs.

**Commande** :

```bash
# Vérifier les pods Kafka
oc get pods -l app=kafka
```

**Résultat attendu** :

```
NAME                        READY   STATUS    RESTARTS   AGE
kafka-0                     1/1     Running   0          2m
kafka-1                     1/1     Running   0          2m
kafka-2                     1/1     Running   0          2m
kafka-ui-6cd86b679c-xxxxx   1/1     Running   0          2m
```

> 📝 **Note** : Si le cluster n'est pas déployé, exécutez `./infra/scripts/08-install-kafka-sandbox.sh`

</details>

**💡 Astuce** : Si vous voyez des erreurs, attendez 30 secondes et passez à l'étape suivante pour vérifier l'état.

---

### Étape 2 - Vérification de l'état du cluster

**Objectif** : S'assurer que tous les composants sont en fonctionnement.

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

**Résultat attendu** :

```
NAMES            STATUS                   PORTS
kafka            Up X minutes (healthy)   0.0.0.0:9092->9092/tcp, 0.0.0.0:29092->29092/tcp
kafka-ui         Up X minutes (healthy)   0.0.0.0:8090->8080/tcp
schema-registry  Up X minutes             0.0.0.0:8081->8081/tcp
jupyterlab       Up X minutes (healthy)   0.0.0.0:8888->8888/tcp
python           Up X minutes
portainer        Up X minutes             0.0.0.0:9443->9443/tcp, 0.0.0.0:8000->8000/tcp
```

**✅ Checkpoint 1** : Les conteneurs `kafka`, `kafka-ui` et `jupyterlab` affichent `(healthy)` ; `schema-registry`, `python` et `portainer` sont `Up`.

**⚠️ Si "unhealthy" ou "starting"** : Attendez 30 secondes supplémentaires et relancez la commande.

</details>

<details>
<summary>☸️ Mode K3s/OpenShift</summary>

**Commande** :

```bash
# Vérifier l'état du cluster Kafka
kubectl get kafka bhf-kafka -n kafka

# Vérifier les pods
kubectl get pods -n kafka -l strimzi.io/cluster=bhf-kafka

# Vérifier les services
kubectl get svc -n kafka
```

**Résultat attendu** :

```
NAME        CLUSTER     READY   WARNINGS
bhf-kafka   bhf-kafka   True    

NAME                        TYPE        CLUSTER-IP      PORT(S)
bhf-kafka-kafka-bootstrap   ClusterIP   10.43.x.x       9091/TCP,9092/TCP,9093/TCP
bhf-kafka-kafka-brokers     ClusterIP   None            9090/TCP,9091/TCP,9092/TCP
bhf-kafka-kafka-external    NodePort    10.43.x.x       9094:32092/TCP
```

**✅ Checkpoint 1** : Le cluster affiche `READY: True` et les pods sont `Running`.

</details>

<details>
<summary>☁️ Mode OpenShift Sandbox</summary>

**Commande** :

```bash
# Vérifier l'état du StatefulSet
oc get statefulset kafka

# Vérifier les services
oc get svc -l app=kafka
```

**Résultat attendu** :

```
NAME    READY   AGE
kafka   3/3     5m

NAME        TYPE        CLUSTER-IP   EXTERNAL-IP   PORT(S)
kafka-svc   ClusterIP   None         <none>        9092/TCP,9093/TCP
```

**✅ Checkpoint 1** : Le StatefulSet a 3/3 pods prêts.

</details>

---

### Étape 3 - Accès à Kafka UI

**Objectif** : Vérifier que l'interface web est accessible.

<details>
<summary>🐳 <b>Mode Docker</b></summary>

**Action** : Ouvrez votre navigateur et accédez à :

👉 **<http://localhost:8090>**

**Ce que vous devez voir** :

1. Page d'accueil de Kafka UI
2. Cluster nommé `BHF-Training` dans la liste
3. Statut du cluster : **Online**

</details>

<details>
<summary>☸️ <b>Mode K3s/OpenShift</b></summary>

**K3s** — Récupérez l'IP du node et accédez à Kafka UI :

```bash
# Récupérer l'IP du node
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
echo "Kafka UI: http://$NODE_IP:30808"
```

👉 **<http://$NODE_IP:30808>**

**OpenShift** — Kafka UI est exposé via une Route :

```bash
# Récupérer l'URL de la Route
oc get route kafka-ui -n kafka
```

👉 **<http://kafka-ui-kafka.apps-crc.testing>**

**Ce que vous devez voir** :

1. Page d'accueil de Kafka UI
2. Cluster nommé `bhf-kafka` dans la liste
3. Statut du cluster : **Online**

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

La Route externe n'est pas fiable sur le Sandbox gratuit. Utilisez port-forwarding :

**Commande** :

```bash
# Rediriger le port 8080 local vers le service Kafka UI
oc port-forward svc/kafka-ui-svc 8080:80
```

👉 **<http://localhost:8080>**

**Ce que vous devez voir** :

1. Page d'accueil de Kafka UI
2. Cluster nommé `sandbox-cluster`
3. Statut du cluster : **Online**

</details>

**Navigation dans Kafka UI** :

| Menu | Description |
|------|-------------|
| **Dashboard** | Vue d'ensemble du cluster |
| **Brokers** | Liste des brokers (1 dans notre cas) |
| **Topics** | Liste des topics existants |
| **Consumers** | Groupes de consommateurs |

**✅ Checkpoint 2** : Kafka UI est accessible et affiche le cluster.

---

### Étape 4 - Lister les topics existants

**Objectif** : Utiliser la CLI Kafka pour lister les topics.

<details>
<summary>🐳 <b>Mode Docker</b></summary>

**Explication** : Nous exécutons la commande `kafka-topics.sh` à l'intérieur du conteneur Kafka.

**Commande** :

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 \
  --list
```

**Résultat attendu** : Liste vide ou quelques topics internes (commençant par `__`).

**Explication des paramètres** :

| Paramètre | Description |
|-----------|-------------|
| `docker exec kafka` | Exécute une commande dans le conteneur `kafka` |
| `/opt/kafka/bin/kafka-topics.sh` | Script de gestion des topics |
| `--bootstrap-server localhost:9092` | Adresse du broker Kafka |
| `--list` | Action : lister les topics |

</details>

<details>
<summary>☸️ <b>Mode K3s/OpenShift</b></summary>

**Explication** : Nous utilisons un pod éphémère avec l'image Strimzi pour exécuter les commandes Kafka.

**Commande** :

```bash
kubectl run kafka-cli -it --rm --image=quay.io/strimzi/kafka:latest-kafka-4.0.0 \
  --restart=Never -n kafka -- \
  bin/kafka-topics.sh --bootstrap-server bhf-kafka-kafka-bootstrap:9092 --list
```

**Résultat attendu** : Liste des topics pré-créés par Strimzi :

```
bhf-events
bhf-transactions
orders
orders-dlt
orders-retry
```

**Explication des paramètres** :

| Paramètre | Description |
|-----------|-------------|
| `kubectl run kafka-cli` | Crée un pod éphémère nommé `kafka-cli` |
| `-it --rm` | Interactif et supprimé après exécution |
| `--image=quay.io/strimzi/kafka:latest-kafka-4.0.0` | Image Kafka Strimzi |
| `bhf-kafka-kafka-bootstrap:9092` | Service bootstrap interne |
| `--list` | Action : lister les topics |

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

**Explication** : Sur le Sandbox, Kafka est déployé via StatefulSet natif (sans Strimzi). Nous exécutons la commande directement dans le pod `kafka-0`.

**Commande** :

```bash
oc exec -it kafka-0 -- /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka-0.kafka-svc:9092 \
  --list
```

**Résultat attendu** : Liste vide ou quelques topics internes (commençant par `__`).

</details>

---

### Étape 5 - Création d'un topic avec 3 partitions

**Objectif** : Créer un topic nommé `bhf-demo` avec 3 partitions.

**Théorie** : Les partitions permettent :
- **Parallélisme** : Plusieurs consommateurs peuvent lire en parallèle
- **Scalabilité** : Les données sont distribuées sur plusieurs partitions
- **Ordre** : L'ordre est garanti uniquement au sein d'une partition

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 \
  --create \
  --if-not-exists \
  --topic bhf-demo \
  --partitions 3 \
  --replication-factor 1
```

**Résultat attendu** :

```
Created topic bhf-demo.
```

**Explication des paramètres** :

| Paramètre | Description |
|-----------|-------------|
| `--create` | Action : créer un topic |
| `--if-not-exists` | Ne pas échouer si le topic existe déjà |
| `--topic bhf-demo` | Nom du topic |
| `--partitions 3` | Nombre de partitions |
| `--replication-factor 1` | Facteur de réplication (1 car cluster single-node) |

</details>

<details>
<summary>☸️ <b>Mode K3s/OpenShift</b></summary>

**Option 1 : Via KafkaTopic CR (recommandé)** :

```bash
cat <<EOF | kubectl apply -n kafka -f -
apiVersion: kafka.strimzi.io/v1
kind: KafkaTopic
metadata:
  name: bhf-demo
  labels:
    strimzi.io/cluster: bhf-kafka
spec:
  partitions: 3
  replicas: 3
  config:
    retention.ms: 604800000
EOF
```

**Option 2 : Via CLI** :

```bash
kubectl run kafka-cli -it --rm --image=quay.io/strimzi/kafka:latest-kafka-4.0.0 \
  --restart=Never -n kafka -- \
  bin/kafka-topics.sh --bootstrap-server bhf-kafka-kafka-bootstrap:9092 \
  --create --if-not-exists --topic bhf-demo --partitions 3 --replication-factor 3
```

**Résultat attendu** :

```
kafkatopic.kafka.strimzi.io/bhf-demo created
```

> 📝 **Note** : En mode K8s avec 3 brokers, utilisez `--replication-factor 3` pour la haute disponibilité.

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

**Commande** :

```bash
oc exec -it kafka-0 -- /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka-0.kafka-svc:9092 \
  --create \
  --if-not-exists \
  --topic bhf-demo \
  --partitions 3 \
  --replication-factor 3
```

**Résultat attendu** :

```
Created topic bhf-demo.
```

> 📝 **Note** : Le Sandbox dispose de 3 replicas Kafka, donc `--replication-factor 3` est approprié.

</details>

---

### Étape 6 - Description du topic

**Objectif** : Vérifier la configuration du topic créé.

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 \
  --describe \
  --topic bhf-demo
```

**Résultat attendu** :

```
Topic: bhf-demo	TopicId: xxxxx	PartitionCount: 3	ReplicationFactor: 1	Configs: 
	Topic: bhf-demo	Partition: 0	Leader: 1	Replicas: 1	Isr: 1
	Topic: bhf-demo	Partition: 1	Leader: 1	Replicas: 1	Isr: 1
	Topic: bhf-demo	Partition: 2	Leader: 1	Replicas: 1	Isr: 1
```

</details>

<details>
<summary>☸️ <b>Mode K3s/OpenShift</b></summary>

**Option 1 : Via kubectl** :

```bash
kubectl get kafkatopic bhf-demo -n kafka -o yaml
```

**Option 2 : Via CLI Kafka** :

```bash
kubectl run kafka-cli -it --rm --image=quay.io/strimzi/kafka:latest-kafka-4.0.0 \
  --restart=Never -n kafka -- \
  bin/kafka-topics.sh --bootstrap-server bhf-kafka-kafka-bootstrap:9092 \
  --describe --topic bhf-demo
```

**Résultat attendu** :

```
Topic: bhf-demo	TopicId: xxxxx	PartitionCount: 3	ReplicationFactor: 3	Configs: 
	Topic: bhf-demo	Partition: 0	Leader: 0	Replicas: 0,1,2	Isr: 0,1,2
	Topic: bhf-demo	Partition: 1	Leader: 1	Replicas: 1,2,0	Isr: 1,2,0
	Topic: bhf-demo	Partition: 2	Leader: 2	Replicas: 2,0,1	Isr: 2,0,1
```

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

**Commande** :

```bash
oc exec -it kafka-0 -- /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka-0.kafka-svc:9092 \
  --describe \
  --topic bhf-demo
```

**Résultat attendu** :

```
Topic: bhf-demo	TopicId: xxxxx	PartitionCount: 3	ReplicationFactor: 3	Configs: 
	Topic: bhf-demo	Partition: 0	Leader: 0	Replicas: 0,1,2	Isr: 0,1,2
	Topic: bhf-demo	Partition: 1	Leader: 1	Replicas: 1,2,0	Isr: 1,2,0
	Topic: bhf-demo	Partition: 2	Leader: 2	Replicas: 2,0,1	Isr: 2,0,1
```

</details>

**Explication de la sortie** :

| Champ | Description |
|-------|-------------|
| `PartitionCount: 3` | Le topic a bien 3 partitions |
| `Leader: X` | Le broker X est leader de la partition |
| `Replicas` | Liste des brokers hébergeant une réplique |
| `Isr` | In-Sync Replicas : répliques synchronisées |

**✅ Checkpoint 3** : Le topic `bhf-demo` existe avec 3 partitions.

---

### Étape 7 - Production d'un message

**Objectif** : Envoyer un message dans le topic `bhf-demo`.

**Théorie** : Le **Producer** est responsable de :
- Sérialiser les messages
- Déterminer la partition de destination
- Envoyer les messages au broker

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
# Générer un message unique avec timestamp
MSG="hello-bhf-$(date +%s)"
echo "Message à envoyer: $MSG"

# Envoyer le message
echo "$MSG" | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 \
  --topic bhf-demo
```

**Résultat attendu** : Pas de message d'erreur (la commande se termine silencieusement).

**💡 Note** : Le flag `-i` permet de passer l'entrée standard au conteneur.

</details>

<details>
<summary>☸️ Mode K3s/OpenShift</summary>

**Commande** :

```bash
# Générer un message unique avec timestamp
MSG="hello-bhf-$(date +%s)"
echo "Message à envoyer: $MSG"

# Envoyer le message via pod éphémère
echo "$MSG" | kubectl run kafka-producer -i --rm --image=quay.io/strimzi/kafka:latest-kafka-4.0.0 \
  --restart=Never -n kafka -- \
  bin/kafka-console-producer.sh --bootstrap-server bhf-kafka-kafka-bootstrap:9092 --topic bhf-demo
```

**Résultat attendu** : Le pod se termine avec succès après envoi du message.

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

**Commande** :

```bash
# Générer un message unique avec timestamp
MSG="hello-bhf-$(date +%s)"
echo "Message à envoyer: $MSG"

# Envoyer le message directement dans le pod kafka-0
echo "$MSG" | oc exec -i kafka-0 -- /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server kafka-0.kafka-svc:9092 \
  --topic bhf-demo
```

**Résultat attendu** : Pas de message d'erreur (la commande se termine silencieusement).

</details>

---

### Étape 8 - Consommation du message

**Objectif** : Lire le message envoyé depuis le topic.

**Théorie** : Le **Consumer** est responsable de :
- Souscrire à un ou plusieurs topics
- Lire les messages depuis les partitions
- Gérer les offsets (position de lecture)

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic bhf-demo \
  --from-beginning \
  --timeout-ms 10000
```

**Résultat attendu** :

```
hello-bhf-1706390000
```

</details>

<details>
<summary>☸️ Mode K3s/OpenShift</summary>

**Commande** :

```bash
kubectl run kafka-consumer -it --rm --image=quay.io/strimzi/kafka:latest-kafka-4.0.0 \
  --restart=Never -n kafka -- \
  bin/kafka-console-consumer.sh --bootstrap-server bhf-kafka-kafka-bootstrap:9092 \
  --topic bhf-demo --from-beginning --timeout-ms 10000
```

**Résultat attendu** :

```
hello-bhf-1706390000
```

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

**Commande** :

```bash
oc exec -it kafka-0 -- /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka-0.kafka-svc:9092 \
  --topic bhf-demo \
  --from-beginning \
  --timeout-ms 10000
```

**Résultat attendu** :

```
hello-bhf-1706390000
```

</details>

**Explication des paramètres** :

| Paramètre | Description |
|-----------|-------------|
| `--from-beginning` | Lire depuis le début du topic |
| `--timeout-ms 10000` | Timeout de 10 secondes si pas de nouveaux messages |

**✅ Checkpoint 4** : Le message produit a été consommé avec succès.

---

### Étape 9 - Visualisation dans Kafka UI

**Objectif** : Observer les messages via l'interface graphique.

<details>
<summary>🐳 <b>Mode Docker</b></summary>

**Actions** :

1. Ouvrez **<http://localhost:8090>** dans votre navigateur
2. Cliquez sur le cluster **BHF-Training**
3. Dans le menu, cliquez sur **Topics**
4. Cliquez sur le topic **bhf-demo**
5. Cliquez sur l'onglet **Messages**
6. Cliquez sur le bouton **▶ Fetch Messages** ou réglez sur **Live mode**

</details>

<details>
<summary>☸️ <b>Mode K3s/OpenShift</b></summary>

**Actions** :

1. Récupérez l'URL Kafka UI :

   **K3s** :
   ```bash
   NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
   echo "Kafka UI: <http://$NODE_IP:30808>"
   ```

   **OpenShift** :
   ```bash
   oc get route kafka-ui -n kafka
   # → http://kafka-ui-kafka.apps-crc.testing
   ```

2. Ouvrez l'URL dans votre navigateur
3. Cliquez sur le cluster **bhf-kafka**
4. Dans le menu, cliquez sur **Topics**
5. Cliquez sur le topic **bhf-demo**
6. Cliquez sur l'onglet **Messages**
7. Cliquez sur le bouton **▶ Fetch Messages** ou réglez sur **Live mode**

</details>

<details>
<summary>☁️ <b>Mode OpenShift Sandbox</b></summary>

**Actions** :

1. Assurez-vous que le port-forward est actif :
   ```bash
   oc port-forward svc/kafka-ui-svc 8080:80
   ```
2. Ouvrez **<http://localhost:8080>**
3. Naviguez vers **Topics > bhf-demo > Messages**
4. Vous devriez voir les messages produits

</details>

**Ce que vous devez voir** :

- Le message `hello-bhf-XXXX` apparaît dans la liste
- La partition d'affectation (0, 1 ou 2)
- L'offset du message
- Le timestamp

**💡 Exploration supplémentaire** :

- Onglet **Overview** : statistiques du topic
- Onglet **Partitions** : répartition des partitions
- Onglet **Settings** : configuration du topic

**✅ Checkpoint 5** : Le message est visible dans Kafka UI.

---

### Étape 10 - Validation automatisée

**Objectif** : Exécuter le script de validation pour confirmer que tout fonctionne.

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
./day-01-foundations/module-01-cluster/scripts/validate.sh
```

**Résultat attendu** :

```
OK
```

**Ce que le script vérifie** :
1. ✅ Le conteneur `kafka` est en cours d'exécution
2. ✅ Le conteneur `kafka-ui` est en cours d'exécution
3. ✅ Kafka UI répond sur le port 8080
4. ✅ Le topic `bhf-demo` existe avec 3 partitions
5. ✅ Un message peut être produit et consommé

</details>

<details>
<summary>☸️ Mode K3s/OpenShift</summary>

**Commande** :

```bash
./day-01-foundations/module-01-cluster/scripts/validate.sh --k8s
```

**Résultat attendu** :

```
OK
```

**Ce que le script vérifie** :
1. ✅ Le cluster Kafka est en état `Ready`
2. ✅ Les pods Kafka sont en état `Running`
3. ✅ Kafka UI est accessible
4. ✅ Le topic `bhf-demo` existe avec 3 partitions

</details>

<details>
<summary> Mode OpenShift Sandbox</summary>

**Commande** :

```bash
./infra/scripts/validate-sandbox.sh
```

**Résultat attendu** :

Validating Kafka Sandbox Deployment...
[OK] Kafka pods are Running
[OK] Kafka UI pod is Running
[OK] Topic bhf-demo exists
[OK] Message produced and consumed successfully

ALL CHECKS PASSED

</details>

---

## ✅ Récapitulatif des checkpoints

### 🐳 Mode Docker

| # | Checkpoint | Statut |
|---|------------|--------|
| 1 | Conteneurs `kafka` et `kafka-ui` sont healthy | ☐ |
| 2 | Kafka UI accessible sur <http://localhost:8090> | ☐ |
| 3 | Topic `bhf-demo` créé avec 3 partitions | ☐ |
| 4 | Message produit et consommé via CLI | ☐ |
| 5 | Message visible dans Kafka UI | ☐ |
| 6 | Script `validate.sh` retourne OK | ☐ |

### ☸️ Mode K3s/OpenShift

| # | Checkpoint | Statut |
|---|------------|--------|
| 1 | Cluster Kafka `bhf-kafka` est Ready | ☐ |
| 2 | Kafka UI accessible sur `<NODE_IP>:30808` | ☐ |
| 3 | Topic `bhf-demo` créé avec 3 partitions | ☐ |
| 4 | Message produit et consommé via kubectl | ☐ |
| 5 | Message visible dans Kafka UI | ☐ |
| 6 | Script `validate.sh --k8s` retourne OK | ☐ |

### 🔴 Mode OpenShift (CRC)

| # | Checkpoint | Statut |
|---|------------|--------|
| 1 | CRC VM Running et cluster Kafka `bhf-kafka` est Ready | ☐ |
| 2 | Kafka UI accessible via Route <http://kafka-ui-kafka.apps-crc.testing> | ☐ |
| 3 | Topic `bhf-demo` créé avec 3 partitions | ☐ |
| 4 | Message produit et consommé via oc/kubectl | ☐ |
| 5 | Message visible dans Kafka UI | ☐ |
| 6 | Script `validate.sh --k8s` retourne OK | ☐ |

### ☁️ Mode OpenShift Sandbox

| # | Checkpoint | Statut |
|---|------------|--------|
| 1 | StatefulSet `kafka` a 3/3 pods Ready | ☐ |
| 2 | Kafka UI accessible sur <http://localhost:8080> (via port-forward) | ☐ |
| 3 | Topic `bhf-demo` existe avec 3 partitions | ☐ |
| 4 | Message produit et consommé via `oc exec` | ☐ |
| 5 | Message visible dans Kafka UI | ☐ |
| 6 | Script `validate-sandbox.sh` retourne OK | ☐ |

---

## 🔧 Troubleshooting

### 🐳 Mode Docker

#### Problème : Kafka ne démarre pas

**Symptôme** : Le conteneur `kafka` reste en `starting` ou `unhealthy`.

**Solutions** :

1. **Vérifiez les logs** :
   ```bash
   docker logs kafka --tail 50
   ```

2. **Redémarrez le cluster** :
   ```bash
   ./scripts/down.sh
   ./scripts/up.sh
   ```

3. **Nettoyez les volumes** (perte de données) :
   ```bash
   docker volume rm bhf-kafka_kafka-data
   ```

#### Problème : Kafka UI non accessible

**Symptôme** : <http://localhost:8090> ne répond pas.

**Solutions** :

1. **Vérifiez que kafka-ui est running** :
   ```bash
   docker ps | grep kafka-ui
   ```

2. **Vérifiez les logs** :
   ```bash
   docker logs kafka-ui --tail 50
   ```

3. **Vérifiez qu'un autre service n'utilise pas le port 8090** :
   ```bash
   # Linux/Mac
   lsof -i :8090
   # Windows
   netstat -ano | findstr :8080
   ```

#### Problème : Commande kafka-topics.sh non trouvée

**Symptôme** : `kafka-topics: command not found`

**Solution** : Utilisez le chemin complet `/opt/kafka/bin/kafka-topics.sh`.

---

### ☸️ Mode K3s/OpenShift

#### Problème : Kafka cluster non Ready

**Symptôme** : `kubectl get kafka -n kafka` affiche `READY: False`.

**Solutions** :

1. **Vérifiez les événements** :
   ```bash
   kubectl describe kafka bhf-kafka -n kafka
   ```

2. **Vérifiez les logs de l'opérateur Strimzi** :
   ```bash
   kubectl logs -n kafka -l name=strimzi-cluster-operator --tail=50
   ```

3. **Vérifiez les pods Kafka** :
   ```bash
   kubectl get pods -n kafka
   kubectl logs -n kafka bhf-kafka-broker-0 --tail=50
   ```

#### Problème : Kafka UI non accessible

**Symptôme** : `<NODE_IP>:30808` ne répond pas.

**Solutions** :

1. **Vérifiez le pod Kafka UI** :
   ```bash
   kubectl get pods -n kafka -l app=kafka-ui
   kubectl logs -n kafka -l app=kafka-ui --tail=50
   ```

2. **Vérifiez le service NodePort** :
   ```bash
   kubectl get svc kafka-ui -n kafka
   ```

3. **Vérifiez le firewall** :
   ```bash
   sudo ufw status
   # Si actif, ouvrir le port
   sudo ufw allow 30808/tcp
   ```

#### Problème : Pod kafka-cli reste en Pending

**Symptôme** : Le pod éphémère ne démarre pas.

**Solutions** :

1. **Supprimez les pods orphelins** :
   ```bash
   kubectl delete pod kafka-cli kafka-producer kafka-consumer -n kafka --ignore-not-found
   ```

2. **Vérifiez les ressources du cluster** :
   ```bash
   kubectl top nodes
   kubectl describe nodes
   ```

#### Problème : CRC ne démarre pas (OpenShift)

**Symptôme** : `crc start` échoue ou la VM ne démarre pas.

**Solutions** :

1. **Vérifiez l'erreur virtiofsd** :
   ```bash
   ./infra/scripts/openshift/06-fix-crc-virtiofsd.sh
   ```

2. **Reset complet** :
   ```bash
   crc cleanup && crc setup && crc start
   ```

3. **Vérifiez les logs CRC** :
   ```bash
   crc logs
   ```

#### Problème : Routes non accessibles (OpenShift)

**Symptôme** : `<http://kafka-ui-kafka.apps-crc.testing>` ne répond pas.

**Solutions** :

1. **Vérifiez la configuration DNS** :
   ```bash
   # Le fichier hosts doit contenir l'IP du serveur CRC
   cat /etc/hosts | grep apps-crc.testing
   ```

2. **Vérifiez HAProxy** :
   ```bash
   sudo systemctl status haproxy
   sudo systemctl restart haproxy
   ```

3. **Vérifiez les Routes** :
   ```bash
   oc get routes -n kafka
   oc get routes -n monitoring
   ```

> 📖 Voir [README-OPENSHIFT.md](infra/scripts/README-OPENSHIFT.md#-dépannage) pour le guide complet

---

## 🧹 Nettoyage

**Objectif** : Arrêter et supprimer l'environnement.

<details>
<summary>🐳 Mode Docker</summary>

**Commande** :

```bash
./scripts/down.sh
```

**Résultat attendu** :

```
Stopping Kafka KRaft SINGLE NODE...
✅ Kafka KRaft single-node stopped and cleaned up!
```

> 💡 `down.sh` arrête la stack et vide les données Kafka (topics/messages repartent à zéro au prochain `up.sh`) — mais conserve `portainer_data` (votre compte admin Portainer survit).

**Nettoyage complet de l'environnement** (tous les conteneurs formation — y compris ceux des modules 04/05/06/08 — volumes Kafka et réseau) :

```bash
./scripts/clean.sh          # confirmation interactive, conserve portainer_data
./scripts/clean.sh --yes    # sans confirmation
./scripts/clean.sh --hard   # reset usine : efface aussi portainer_data + bases postgres/sqlserver/grafana
```

</details>

<details>
<summary>☸️ Mode K3s/OpenShift</summary>

> ⚠️ **Attention** : Le nettoyage supprime le cluster Kafka complet. N'utilisez que si nécessaire.

**Supprimer uniquement le topic bhf-demo** :

```bash
kubectl delete kafkatopic bhf-demo -n kafka
```

**Nettoyage Kafka + Monitoring uniquement** :

```bash
sudo ./infra/scripts/06-cleanup-openshift.sh kafka
```

**Nettoyage complet K3s** :

```bash
sudo ./infra/scripts/06-cleanup-openshift.sh k3s
```

**Nettoyage complet CRC (OpenShift)** :

```bash
sudo ./infra/scripts/06-cleanup-openshift.sh crc
```

**Ce que le script supprime** :

- Le cluster Kafka `bhf-kafka` et les KafkaNodePools
- Les topics créés et les PVCs de données
- Kafka UI (Deployment, Service, Route)
- Le monitoring (Prometheus, Grafana, Routes)
- Le cluster K3s ou CRC (selon l'option choisie)

</details>

---

## 📖 Pour aller plus loin

### Exercices supplémentaires

1. **Créez un topic avec 5 partitions** et observez la distribution dans Kafka UI
2. **Produisez 10 messages** et observez comment ils sont répartis sur les partitions
3. **Utilisez une clé** lors de la production pour garantir l'ordre :
   ```bash
   echo "key1:message1" | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
     --bootstrap-server localhost:9092 \
     --topic bhf-demo \
     --property "parse.key=true" \
     --property "key.separator=:"
   ```

### Ressources

- [Documentation officielle Apache Kafka](https://kafka.apache.org/documentation/)
- [KRaft Mode Documentation](https://kafka.apache.org/documentation/#kraft)
- [Strimzi - Kafka on Kubernetes](https://strimzi.io/documentation/)
- [Kafka UI GitHub](https://github.com/provectus/kafka-ui)
- [OpenShift Local (CRC)](https://developers.redhat.com/products/openshift-local/overview)
- [README-OPENSHIFT.md - Guide CRC](infra/scripts/README-OPENSHIFT.md)
- [Scripts d'installation K3s/OpenShift](infra/scripts/README.md)

---

## ➡️ Module suivant

Une fois ce module terminé, passez au :

👉 **[Module 02 - Producer Reliability](../module-02-producer/README.md)**
