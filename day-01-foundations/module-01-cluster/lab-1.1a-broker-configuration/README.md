# TP — Installation et configuration de Kafka 4.0 : le broker sous le capot

<!-- nav-sequence -->
> [⬅️ Module 01 — architecture](../README.md) · [🏠 index](../../../README.md) · [lab 1.1b — retention ➡️](../lab-1.1b-retention-segments/README.md)


> 🎯 **Programme M2i — Jour 1 après-midi** : *« Installation et configuration de Kafka 4.0 »*
> et *« Installation et options avancées »*.
> Objectif : comprendre la configuration d'un broker réel — pas seulement le lancer —
> et savoir la régler pour la **scalabilité** et la **durabilité**.
>
> ⏱️ Durée : 45 minutes — cluster Docker du module-01 démarré.
> ✅ Chaque étape indique sa **sortie attendue** — si vous ne la voyez pas, consultez
> la section « Pièges » à la fin avant de demander de l'aide.

## 1. Le fichier de référence

[`server.properties`](./server.properties) dans ce répertoire est un fichier de configuration
broker KRaft **complet et annoté** — chaque paramètre avec son rôle et la recommandation
production. C'est le livrable principal du TP : lisez-le en entier, il sera votre référence.

## 2. La configuration de notre stack : de vrais fichiers montés

La stack de formation utilise le mécanisme officiel **« File input »** de l'image
`apache/kafka` : le docker-compose monte un vrai fichier properties dans le conteneur :

```yaml
volumes:
  - ./config/single-node.properties:/mnt/shared/config/server.properties:ro
```

Tout fichier monté dans `/mnt/shared/config` **remplace la configuration par défaut** —
le broker charge littéralement `infra/config/single-node.properties` de ce repo.
La boucle pédagogique du TP est donc : **éditer le fichier du repo → recréer le
conteneur → observer l'effet réel sur le cluster**.

```mermaid
flowchart LR
    subgraph Repo["📁 Repo de formation (hôte)"]
        F["infra/config/<br/>single-node.properties"]
    end
    subgraph Docker["🐳 Conteneur kafka"]
        M["/mnt/shared/config/<br/>server.properties<br/><i>montage :ro</i>"]
        B["⚙️ Broker KRaft<br/><i>charge au démarrage</i>"]
        D["💾 /var/lib/kafka/data<br/><i>segments persistés</i>"]
    end
    F -->|"docker compose<br/>volume mount"| M
    M -->|"lu par l'entrypoint<br/>de l'image"| B
    B -->|"log.dirs"| D
    style F fill:#e1f5ff,stroke:#0288d1
    style M fill:#fff3e0,stroke:#f57c00
    style B fill:#e8f5e9,stroke:#388e3c
    style D fill:#f3e5f5,stroke:#7b1fa2
```

> 💡 **À retenir** — le montage est en **lecture seule** (`:ro`) : le broker ne peut pas
> réécrire sa propre configuration. Toute modification passe par *vous*, sur l'hôte,
> dans un fichier versionné par git. C'est l'infrastructure-as-code appliquée à Kafka.

```
Fichiers de configuration par environnement
infra/config/single-node.properties      ← docker-compose.single-node.yml
infra/config/base.properties             ← docker-compose.base.yml
infra/config/cluster-broker-1.properties ← kafka1 du cluster 3 nœuds
infra/config/cluster-broker-2.properties ← kafka2  (seuls node.id et
infra/config/cluster-broker-3.properties ← kafka3   advertised.listeners diffèrent)
```

> 📌 **Ce qui reste en variables d'environnement — volontairement** :
> - `CLUSTER_ID` — l'entrypoint de l'image en a besoin pour *formater* le storage KRaft
>   au premier démarrage ; ce n'est pas une propriété broker
> - `KAFKA_HEAP_OPTS` — réglage JVM (`-Xmx`), hors périmètre de `server.properties`
>
> Tout le reste — réseau, stockage, réplication — vit dans le fichier.

### Étape 1 — vérifier que le broker charge bien CE fichier

```bash
docker exec kafka cat /mnt/shared/config/server.properties | head -5
```

**Sortie attendue** — l'en-tête du fichier du repo, tel quel :

```
# ═══════════════════════════════════════════════════════════════════════
# server.properties — single-node de formation (KRaft combiné broker+controller)
# Monté dans le conteneur via /mnt/shared/config — c'est CE fichier que le
# broker charge réellement. Éditez-le, recréez le conteneur, observez.
```

Si `cat: /mnt/shared/config/server.properties: No such file or directory` → le conteneur
est un ancien, recréé avant le montage : voir Piège n°4 en fin de TP.

### Étape 2 — la configuration effective du broker

Le fichier ne dit que ce qu'on a demandé — le broker applique aussi des centaines de
défauts. La configuration **effective** se lit via l'API Admin :

```bash
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 \
  --entity-type brokers --entity-name 1 --describe --all 2>/dev/null | grep -i "log.dirs"
```

**Sortie attendue** — notez la source `STATIC_BROKER_CONFIG` : la valeur vient du
fichier monté (une config dynamique afficherait `DYNAMIC_BROKER_CONFIG`, un défaut
`DEFAULT_CONFIG`) :

```
  log.dirs=/var/lib/kafka/data sensitive=false synonyms={STATIC_BROKER_CONFIG:log.dirs=/var/lib/kafka/data}
```

### Étape 3 — les données sur disque, au bon endroit

```bash
docker exec kafka ls /var/lib/kafka/data/ | head -5
```

**Sortie attendue** :

```
__cluster_metadata-0
banking.transaction-results-0
banking.transaction-results-1
banking.transaction-results-2
banking.transactions-0
```

- `__cluster_metadata-0` = **le log Raft KRaft qui remplace ZooKeeper** — toute la
  métadonnée du cluster vit dans cette unique partition.
- `banking.transactions-0` = la partition 0 du topic métier — explorez-la au
  TP `lab-1.1b-retention-segments`.

> 🏛️ **Montrez-le du doigt en formation** — `__cluster_metadata-0` *est* ZooKeeper,
> internalisé. Avant KRaft, cette métadonnée vivait dans un cluster externe entier
> (3-5 nœuds ZooKeeper à opérer, sécuriser, upgrader). Maintenant : un répertoire,
> répliqué par Raft entre les controllers.

**Exercice 0** — ouvrez `infra/config/single-node.properties` et comparez-le au fichier
annoté du TP : quelles recommandations production la stack de formation viole-t-elle
**volontairement**, et pourquoi est-ce acceptable ici ?
(Indices : `offsets.topic.replication.factor=1`, `process.roles=broker,controller` sur
la même machine — et pourquoi c'est acceptable en formation mais pas en production.)

## 3. Les recommandations par préoccupation

### 3.1 Durabilité — le trio indissociable

```
replication.factor = 3        (côté topic/broker)
+ min.insync.replicas = 2     (côté broker)
+ acks = all                  (côté producer — vu au lab 1.2d)
= aucune écriture acquittée ne se perd à la panne d'un broker
```

```mermaid
sequenceDiagram
    participant P as 📤 Producer<br/>(acks=all)
    participant L as 🟢 Leader<br/>partition
    participant F1 as 🔵 Follower ISR 1
    participant F2 as 🔵 Follower ISR 2
    P->>L: message
    L->>F1: réplique
    L->>F2: réplique
    F1-->>L: reçu ✔
    F2-->>L: reçu ✔
    Note over L: min.insync.replicas=2 atteint
    L-->>P: ✅ ack — acquitté
    Note over P,F2: 💥 panne du leader après l'ack ?<br/>les followers ont le message — rien n'est perdu
```

> ⚠️ **Le maillon faible décide** — si l'un des trois manque, la chaîne entière est rompue :
> `acks=all` + `min.insync.replicas=1` = ack dès que le leader seul a écrit → panne du
> leader = perte. C'est le défaut silencieux le plus dangereux de Kafka.

**Question 1** — pourquoi les trois sont-ils nécessaires *ensemble* ?
Déroulez le scénario : RF=3 mais `acks=1` — ou `acks=all` mais `min.insync.replicas=1` avec
un follower en retard. À chaque fois, construisez la séquence de panne qui perd des données.

### 3.2 `unclean.leader.election` — le choix que vous ne pouvez pas ne pas faire

| Valeur | Conséquence en cas de panne du leader sans ISR synchronisé |
|--------|------------------------------------------------------------|
| `false` | la partition devient **indisponible** jusqu'au retour d'un réplica sain |
| `true` | un follower en retard devient leader — les messages non répliqués sont **perdus** |

C'est LE trade-off disponibilité/durabilité explicite. Recommandation : `false` (c'est
le défaut depuis Kafka 3.x — vérifiez-le dans la sortie `--describe --all` de l'étape 2).

### 3.3 Scalabilité — les leviers dans l'ordre d'efficacité

| Levier | Effet | Attention |
|--------|-------|-----------|
| **Partitions** | parallélisme producer/consumer — le levier n°1 | chaque partition = fichiers + mémoire ; ne pas sur-partitionner « pour le futur » |
| `num.io.threads` | disque — aligner sur le nombre de volumes JBOD | inutile au-delà des capacités disque |
| `num.network.threads` | absorption des connexions concurrentes | rarement le goulot avant plusieurs centaines de connexions |
| Batching producer + compression | réduit tout — réseau, disque, CPU broker | le tuning producer EST un tuning broker |
| Listeners séparés | trafic réplication isolé du trafic clients | pertinent sur les gros clusters |

### 3.4 Les paramètres à ne PAS toucher (et pourquoi)

| Paramètre | Pourquoi le laisser tranquille |
|-----------|-------------------------------|
| `log.flush.interval.*` | la durabilité vient de la réplication — forcer le fsync ruine le débit |
| `log.retention.check.interval.ms` | impact marginal, complexité inutile |
| les timeouts de quorum KRaft | une mauvaise valeur = instabilité du cluster entier |

## 4. Manipulation — reconfiguration dynamique à chaud

Certaines configurations peuvent être modifiées **sans redémarrer** le broker — mais
**pas toutes**. Le set des configs broker dynamiques est restreint (KIP-226) : tenter
d'en modifier une autre échoue avec `InvalidRequestException: Cannot update these
configs dynamically`. C'est une leçon en soi — la vraie compétence est de savoir
*lesquelles* sont dynamiques.

### Étape 4.1 — une config broker vraiment dynamique : `unclean.leader.election.enable`

```bash
docker exec kafka /opt/kafka/bin/kafka-configs.sh   --bootstrap-server localhost:9092   --entity-type brokers --entity-default   --alter --add-config unclean.leader.election.enable=true
```

**Sortie attendue** :

```
Completed updating default config for brokers in the cluster.
```

### Étape 4.2 — vérifier la source dynamique

```bash
docker exec kafka /opt/kafka/bin/kafka-configs.sh   --bootstrap-server localhost:9092   --entity-type brokers --entity-default --describe --all 2>/dev/null | grep unclean
```

**Sortie attendue** — la source est devenue `DYNAMIC_DEFAULT_BROKER_CONFIG` (elle masque
le défaut statique — premier synonyme = valeur gagnante) :

```
  unclean.leader.election.enable=true sensitive=false synonyms={DYNAMIC_DEFAULT_BROKER_CONFIG:unclean.leader.election.enable=true, DEFAULT_CONFIG:unclean.leader.election.enable=false}
```

> ⚠️ **Réflexion** — vous venez d'activer dynamiquement l'élection impure, celle-là même
> que la section 3.2 recommande de laisser à `false`. La reconfiguration dynamique est
> un pouvoir : en production elle est auditée et restreinte, pas un confort de debug.

### Étape 4.3 — annuler, retour à la valeur statique

```bash
docker exec kafka /opt/kafka/bin/kafka-configs.sh   --bootstrap-server localhost:9092   --entity-type brokers --entity-default   --alter --delete-config unclean.leader.election.enable
```

### Étape 4.4 — la rétention, elle, se règle dynamiquement… au niveau TOPIC

`log.retention.hours` n'est **pas** modifiable dynamiquement au niveau broker en
Kafka 4.x — mais les configs de topic sont beaucoup plus souples :

```bash
# rétention courte sur UN topic — dynamique, immédiat, sans restart
docker exec kafka /opt/kafka/bin/kafka-configs.sh   --bootstrap-server localhost:9092   --entity-type topics --entity-name banking.transactions   --alter --add-config retention.ms=3600000

# vérifier
docker exec kafka /opt/kafka/bin/kafka-configs.sh   --bootstrap-server localhost:9092   --entity-type topics --entity-name banking.transactions --describe | grep retention

# annuler
docker exec kafka /opt/kafka/bin/kafka-configs.sh   --bootstrap-server localhost:9092   --entity-type topics --entity-name banking.transactions   --alter --delete-config retention.ms
```

> 💡 **La règle à retenir** — trois niveaux de dynamisme décroissant :
> **topic** (très souple, la plupart des configs de rétention/nettoyage) >
> **broker dynamique** (set restreint KIP-226) > **broker statique**
> (tout le reste — exige un restart ou un rolling restart du cluster).
> En cas de doute : `InvalidRequestException` vous le dira — et c'est normal de tester.

**Question 2** — quelle différence entre `--entity-name 1` et `--entity-default` ?
Quelle précédence s'applique si les deux existent ? Vérifiez votre réponse en posant
des valeurs *différentes* sur les deux entités puis en lisant la config effective.

## 5. Mini-projet — `auto.create.topics.enable=false` en conditions réelles

Le cœur du TP : modifier **le vrai fichier** et observer l'effet sur le cluster.
C'est la boucle complète d'un exploitant Kafka.

```mermaid
flowchart LR
    E["✏️ Éditer<br/>config/*.properties"] --> R["🔄 --force-recreate<br/>kafka"]
    R --> H["⏳ Attendre<br/>(healthy)"]
    H --> T["🧪 Tester le<br/>comportement"]
    T -->|"preuve ✅"| C["🎉 Effet observé"]
    T -->|"rien ne change ❓"| D["🔍 Pièges §7"]
    D --> E
    style E fill:#e1f5ff,stroke:#0288d1
    style R fill:#fff3e0,stroke:#f57c00
    style H fill:#fff8e1,stroke:#fbc02d
    style C fill:#e8f5e9,stroke:#388e3c
    style D fill:#ffebee,stroke:#c62828
```

> ⏱️ **Règle d'or du TP** — jamais de test avant `(healthy)` dans `docker ps`.
> `Started` signifie seulement « conteneur lancé » : le broker ouvre ses listeners
> 5-10 secondes plus tard.

### Étape 5.1 — éditer le fichier du repo

```bash
nano ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster/infra/config/single-node.properties
```

Ajoutez à la fin :

```properties
auto.create.topics.enable=false
```

### Étape 5.2 — recréer le conteneur

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster/infra
docker compose -f docker-compose.single-node.yml up -d --force-recreate kafka
```

**Sortie attendue** :

```
[+] up 1/1
 ✔ Container kafka Started    1.3s
```

⚠️ **`Started` ne veut PAS dire prêt** — le broker met 5-10 s à ouvrir ses listeners.
Attendez le healthy avant toute connexion :

```bash
# attendre que le healthcheck passe (peut prendre ~15 s)
sleep 15 && docker ps --filter name=kafka --format '{{.Status}}'
```

**Sortie attendue** :

```
Up 30 seconds (healthy)
```

Preuve du démarrage complet dans les logs (repères à reconnaître) :

```bash
docker logs kafka --tail 5
```

```
INFO Awaiting socket connections on 0.0.0.0:9092. (kafka.network.DataPlaneAcceptor)
INFO [BrokerServer id=1] Transition from STARTING to STARTED (kafka.server.BrokerServer)
INFO Kafka version: 4.x.x (org.apache.kafka.common.utils.AppInfoParser)
INFO [KafkaRaftServer nodeId=1] Kafka Server started (kafka.server.KafkaRaftServer)
```

### Étape 5.3 — produire vers un topic inexistant : le rejet

```bash
docker exec -it kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic topic.inexistant
```

⚠️ **Le `-it` est obligatoire** — sans lui, pas de stdin interactif : le producer reçoit
EOF immédiatement et **quitte silencieusement** sans rien afficher (Piège n°1).

Le curseur reste bloqué : c'est normal, le producer attend votre saisie. Tapez :

```
test message
```

puis **Entrée**, et attendez 5-10 secondes.

**Sortie attendue** — le producer réessaie en boucle, le message ne partira **jamais** :

```
WARN [Producer clientId=console-producer] Error while fetching metadata with correlation id 3 : {topic.inexistant=UNKNOWN_TOPIC_OR_PARTITION} (org.apache.kafka.clients.NetworkClient)
WARN [Producer clientId=console-producer] Error while fetching metadata with correlation id 7 : {topic.inexistant=UNKNOWN_TOPIC_OR_PARTITION} (org.apache.kafka.clients.NetworkClient)
...
```

**Ctrl+C** pour sortir.

> 🎓 **Instant pédagogique** — faites observer les `correlation id` qui montent :
> 3, 7, 11… le producer *réessaie* indéfiniment. Ce n'est pas un échec rapide —
> c'est un refus silencieux infini côté application si personne ne surveille les logs.

### Étape 5.4 — la preuve finale

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --list | grep inexistant || echo "TOPIC NON CRÉÉ — protection active ✅"
```

**Sortie attendue** :

```
TOPIC NON CRÉÉ — protection active ✅
```

> 🚨 **Pourquoi c'est la norme production** — avant la modification, le même produce
> aurait **créé le topic silencieusement** avec les défauts du broker (nombre de
> partitions arbitraire, RF par défaut). Une faute de frappe dans un nom de topic
> (`banking.transacion` sans le « t ») devenait un vrai topic qui avalait des messages
> dans le vide. Avec `auto.create.topics.enable=false`, la création de topics devient
> un acte d'exploitation explicite — et les typos échouent visiblement.

### Étape 5.5 — création explicite, la voie production

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 \
  --create --topic topic.inexistant --partitions 3 --replication-factor 1
```

**Sortie attendue** :

```
Created topic topic.inexistant.
```

Le produce vers ce topic fonctionne maintenant — et avec les partitions voulues, pas
celles du défaut.

### Étape 5.6 — REMISE EN ÉTAT (obligatoire avant les autres labs)

Les labs suivants comptent sur l'auto-création ou sur le bootstrap — remettez la config
de formation :

```bash
# retirer la ligne auto.create.topics.enable=false
nano ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster/infra/config/single-node.properties

cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster/infra
docker compose -f docker-compose.single-node.yml up -d --force-recreate kafka
sleep 15 && docker ps --filter name=kafka --format '{{.Status}}'
```

**Sortie attendue** : `Up X seconds (healthy)`.

## 6. Exercices

1. Le fichier annoté recommande `log.dirs` multi-volumes. Expliquez ce qu'il se passe au
   niveau répartition des partitions quand `log.dirs` en contient trois — et ce qui est
   perdu si l'un des disques meurt avec RF=3.
2. Dans un cluster 3 brokers, `offsets.topic.replication.factor=1` : décrivez précisément
   ce qui devient impossible quand le broker hébergeant ces partitions tombe. Pourquoi
   est-ce pire qu'un topic métier indisponible ?
3. `message.max.bytes` augmenté côté broker mais pas `fetch.max.bytes` côté consumer :
   quel symptôme exact observez-vous ? Pourquoi est-ce un piège de diagnostic classique ?
4. Modifiez `num.partitions=6` dans le fichier de config, recréez le broker, créez un
   topic **sans préciser** le nombre de partitions, et vérifiez avec `--describe` qu'il
   en a bien 6. Pourquoi ce défaut devrait-il être décidé par l'équipe plateforme et
   non laissé à la valeur d'usine ?

## 7. Pièges rencontrés en conditions réelles

| # | Symptôme | Cause réelle | Solution |
|---|----------|--------------|----------|
| 1 | Le console-producer quitte **sans rien afficher** | `docker exec` sans `-it` → stdin fermé → EOF immédiat | toujours `docker exec -it` pour les outils interactifs |
| 2 | `Connection to node -1 (localhost:9092) could not be established` juste après recreate | `Started` ≠ prêt — le broker met 5-10 s à ouvrir ses listeners | attendre `(healthy)` dans `docker ps` avant de se connecter |
| 3 | Le topic est créé malgré `auto.create.topics.enable=false` | fichier édité mais conteneur non recréé — l'ancienne config tourne encore | `--force-recreate kafka` après chaque édition |
| 4 | `cat: /mnt/shared/config/server.properties: No such file or directory` | conteneur créé avant l'ajout du montage — il faut un `down`/`up` complet, pas un simple restart | `docker compose down && docker compose up -d` |
| 5 | `docker compose up` ne fait rien / erreur `environment must be a mapping` | YAML compose invalide — la validation échoue **avant** tout changement | `docker compose -f ... config -q` doit être silencieux avant toute manipulation |
| 6 | `InvalidRequestException: Cannot update these configs dynamically` | la config visée n'est pas dans le set dynamique KIP-226 — ex. `log.retention.hours` au niveau broker | config topic si possible (très souple), sinon restart/rolling restart — c'est documenté en §4.4 |

## Nettoyage complet (fin de TP)

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster/infra

# restaurer les fichiers versionnés si vous les avez modifiés
cd ~/formation--kafka-dotnet && git checkout -- day-01-foundations/module-01-cluster/infra/config/

cd day-01-foundations/module-01-cluster/infra
docker compose -f docker-compose.single-node.yml up -d --force-recreate kafka
sleep 15 && docker ps --filter name=kafka --format '{{.Status}}'
```

**Sortie attendue** : `Up X seconds (healthy)` — la stack est prête pour le TP suivant.
