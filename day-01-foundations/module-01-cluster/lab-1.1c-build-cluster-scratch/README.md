# TP — Atelier : construire un cluster Kafka 4.x de zéro, fichier par fichier

<!-- nav-sequence -->
> [⬅️ lab 1.1b — retention](../lab-1.1b-retention-segments/README.md) · [🏠 index](../../../README.md) · [lab 1.2a — producer basique ➡️](../../module-02-producer/lab-1.2a-producer-basic/README.md)

> 🎯 **Capstone du module-01** — vous avez *utilisé* le cluster de formation (module-01),
> *configuré* un broker existant (lab 1.1a) et *exploré* ses segments (lab 1.1b).
> Maintenant vous **construisez le vôtre de zéro** : un vrai cluster **3 nœuds KRaft**
> avec ses fichiers `server.properties`, son `docker-compose.yml`, et la preuve de
> tolérance aux pannes en direct.
>
> ⏱️ Durée : 1 h 15 — prérequis : labs 1.1a et 1.1b faits.
> ✅ Chaque étape donne sa **sortie attendue** — tout écart = section 🔧 Troubleshooting.

## 1. Ce que nous allons construire

```mermaid
flowchart TB
    subgraph HOTE["💻 Votre machine (hôte)"]
        CLI["🖥️ kafka-console-producer<br/>localhost:19092"]
    end

    subgraph DOCKER["🐳 Réseau docker : atelier-net"]
        subgraph A1["kafka-a1 — node.id=1"]
            B1["⚙️ broker+controller<br/>PLAINTEXT :29092<br/>CONTROLLER :9093"]
            V1[("💾 kafka-a1-data")]
        end
        subgraph A2["kafka-a2 — node.id=2"]
            B2["⚙️ broker+controller<br/>PLAINTEXT :29092<br/>CONTROLLER :9093"]
            V2[("💾 kafka-a2-data")]
        end
        subgraph A3["kafka-a3 — node.id=3"]
            B3["⚙️ broker+controller<br/>PLAINTEXT :29092<br/>CONTROLLER :9093"]
            V3[("💾 kafka-a3-data")]
        end
        B1 <-." quorum Raft KRaft<br/>__cluster_metadata .-> B2
        B2 <-.-> B3
        B3 <-.-> B1
    end

    CLI -->|"19092 → 9092"| B1
    B1 --> B2
    B2 --> B3
    B3 --> B1
    B1 --- V1
    B2 --- V2
    B3 --- V3

    style DOCKER fill:#e1f5ff,stroke:#0288d1
    style A1 fill:#e8f5e9,stroke:#388e3c
    style A2 fill:#e8f5e9,stroke:#388e3c
    style A3 fill:#e8f5e9,stroke:#388e3c
```

> 🧠 **Les 3 idées à retenir avant d'écrire la moindre ligne**
> 1. **KRaft** = plus de ZooKeeper — les controllers élisent un leader entre eux via Raft,
>    et la métadonnée du cluster vit dans le log `__cluster_metadata` (vu au lab 1.1b)
> 2. **Chaque nœud a 3 fichiers qui comptent** : son `server.properties`, sa ligne dans
>    `docker-compose.yml`, son volume — nous allons les écrire explicitement
> 3. **`controller.quorum.voters` est le contrat du cluster** — la liste complète des
>    controllers, identique sur tous les nœuds : c'est elle qui fait d'3 processus
>    indépendants *un cluster*

## 2. Étape 0 — préparer l'espace de travail

```bash
mkdir -p ~/atelier-kafka/config
cd ~/atelier-kafka
```

> ⚠️ **Isolation volontaire** — cet atelier utilise ses propres conteneurs (`kafka-a1/2/3`),
> ses propres ports hôte (`19092-19094`) et son propre réseau (`atelier-net`) pour ne
> **jamais interférer** avec la stack de formation qui tourne peut-être. Ne réutilisez
> pas le compose du module-01 : ici on écrit tout à la main.

### Générer l'identité du cluster

Un cluster KRaft a un **CLUSTER_ID** unique — il est gravé dans le storage au premier
démarrage. Générez le vôtre avec l'outil officiel :

```bash
docker run --rm apache/kafka:latest /opt/kafka/bin/kafka-storage.sh random-uuid
```

**Sortie attendue** — un UUID base64, différent à chaque exécution :

```
x4fG5kZ9QeO8vN2mL1rT0A
```

> 📝 **Notez-le** — il ira dans les 3 services du compose. Dans la suite du TP nous
> utilisons `MkU3OEVBNTcwNTJENDM2Qk` pour que vos sorties soient comparables, mais
> **comprenez ce que vous faites** : en production, chaque cluster a son propre ID.

## 3. Étape 1 — écrire `config/node-1.properties`, paramètre par paramètre

Créez le fichier **vide** puis ajoutez chaque bloc en lisant l'explication —
ne copiez-collez pas sans lire : chaque paramètre est une décision d'architecture.

### 3.1 Identité et rôles KRaft

```properties
node.id=1
process.roles=broker,controller
controller.quorum.voters=1@kafka-a1:9093,2@kafka-a2:9093,3@kafka-a3:9093
controller.listener.names=CONTROLLER
```

| Paramètre | Rôle sous le capot | Piège |
|-----------|--------------------|-------|
| `node.id` | identité unique du nœud dans le cluster — gravée dans le storage | deux nœuds avec le même id = le second refuse de démarrer |
| `process.roles` | `broker` = sert les données · `controller` = vote et écrit la métadonnée Raft | en production : controllers **dédiés** (`controller` seul) sur 3 machines séparées |
| `controller.quorum.voters` | **le contrat du cluster** — format `id@hôte:port`, identique sur tous les nœuds | une faute de frappe ici = quorum jamais atteint, cluster mort-né |
| `controller.listener.names` | quel listener porte le trafic Raft | ne jamais y mettre un listener client |

> 💡 **Pourquoi 3 voters ?** Raft exige une majorité : quorum = ⌊n/2⌋+1. Avec 3 nœuds,
> le cluster tolère **1 panne** ; avec 5, deux. Les nombres pairs n'apportent rien —
> c'est pourquoi les quorums sont toujours impairs.

### 3.2 Réseau — le chapitre le plus mal compris de Kafka

```properties
listeners=PLAINTEXT://:29092,CONTROLLER://:9093,PLAINTEXT_HOST://:9092
advertised.listeners=PLAINTEXT://kafka-a1:29092,PLAINTEXT_HOST://localhost:19092
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT,PLAINTEXT_HOST:PLAINTEXT
inter.broker.listener.name=PLAINTEXT
```

```mermaid
sequenceDiagram
    participant C as 📤 client externe
    participant H as 💻 hôte:19092
    participant K as kafka-a1:9092<br/>PLAINTEXT_HOST
    participant B as kafka-a2:29092<br/>PLAINTEXT
    C->>H: connexion bootstrap
    H->>K: forward docker
    K-->>C: 📋 metadata: "le leader de la partition 0 est PLAINTEXT://kafka-a2:29092"
    Note over C: ⚠️ le client utilise CE QUE LE BROKER ANNONCE<br/>(advertised.listeners), pas l'adresse bootstrap !
    C--xB: kafka-a2 ??? — injoignable depuis l'hôte…
    Note over C: c'est pourquoi PLAINTEXT_HOST annonce localhost:1909x<br/>et PLAINTEXT annonce kafka-aN (résolvable dans docker)
```

| Listener | Audience | Annonce |
|----------|----------|---------|
| `PLAINTEXT` | autres brokers + conteneurs du réseau docker | `kafka-a1:29092` — nom résolvable *dans* atelier-net |
| `CONTROLLER` | les 2 autres controllers — Raft uniquement | jamais de données client |
| `PLAINTEXT_HOST` | vous, depuis la machine hôte | `localhost:19092` — port publié par compose |

> 🚨 **Le piège n°1 de toute installation Kafka** — si `advertised.listeners` annonce
> une adresse que le client ne peut pas résoudre, le bootstrap *réussit* puis tout
> échoue ensuite avec des erreurs incompréhensibles. Règle : **une audience = un listener**.

### 3.3 Stockage et réplication — la durabilité

```properties
log.dirs=/var/lib/kafka/data
offsets.topic.replication.factor=3
transaction.state.log.replication.factor=3
transaction.state.log.min.isr=2
unclean.leader.election.enable=false
num.partitions=3
default.replication.factor=3
min.insync.replicas=2
```

> 📌 **Rappelez-vous le lab 1.1a** — `log.dirs` est LE paramètre dont l'oubli avait
> envoyé toutes les données de la stack de formation dans `/tmp`. Ici il pointe vers
> un volume docker monté : les segments survivent au recreate (vérifiable au lab 1.1b).
>
> 🔺 **Le trio durabilité en action** — `default.replication.factor=3` +
> `min.insync.replicas=2` côté broker, `acks=all` côté producer : aucune écriture
> acquittée ne se perd à la panne d'un nœud. Vous le **prouverez** à l'étape 7.

### 3.4 Confort formation

```properties
group.initial.rebalance.delay.ms=0
```

> 💡 En production ce délai (3 s par défaut) laisse les consumers d'un groupe se
> regrouper avant le rebalance — en formation on le réduit pour des démos réactives.

## 4. Étape 2 — dériver node-2 et node-3

Copiez `node-1.properties` deux fois, puis ne changez que **2 lignes** par fichier :

| Paramètre | node-2 | node-3 |
|-----------|--------|--------|
| `node.id` | `2` | `3` |
| `advertised.listeners` | `PLAINTEXT://kafka-a2:29092,PLAINTEXT_HOST://localhost:19093` | `PLAINTEXT://kafka-a3:29092,PLAINTEXT_HOST://localhost:19094` |

> ⚠️ **`controller.quorum.voters` ne change PAS** — c'est la même liste complète sur
> les trois nœuds. C'est l'erreur classique du copier-coller adapté trop zélé.

✅ **Vérif** — la solution de référence est dans [`solution/config/`](./solution/config/) :
comparez avec `diff` si un doute subsiste.

## 5. Étape 3 — écrire `docker-compose.yml`

Créez `docker-compose.yml` à la racine de `~/atelier-kafka`. Structure par service :

```yaml
services:
  kafka-a1:
    image: apache/kafka:latest           # image officielle, KRaft natif
    container_name: kafka-a1             # nom fixe → docker exec prévisible
    hostname: kafka-a1                   # résolvable dans atelier-net
    ports:
      - "19092:9092"                     # hôte → PLAINTEXT_HOST du conteneur
    environment:
      CLUSTER_ID: MkU3OEVBNTcwNTJENDM2Qk  # l'UUID de l'étape 0 — identique partout
    volumes:
      - ./config/node-1.properties:/mnt/shared/config/server.properties:ro
      - kafka-a1-data:/var/lib/kafka/data
    networks:
      - atelier-net
```

puis `kafka-a2`/`kafka-a3` sur le même moule (ports `19093`/`19094`), et en bas :

```yaml
volumes:
  kafka-a1-data:
  kafka-a2-data:
  kafka-a3-data:

networks:
  atelier-net:
    driver: bridge
```

**Questions de compréhension** — répondez avant de continuer :

1. Pourquoi `CLUSTER_ID` est-il en variable d'environnement et non dans le properties ?
   *(indice : qui en a besoin, et quand ?)*
2. Pourquoi les volumes ne sont-ils **jamais partagés** entre nœuds ?
3. Que se passerait-il si deux services publiaient le même port hôte ?

<details><summary>💡 Réponses</summary>

1. L'entrypoint de l'image en a besoin *avant* le démarrage du broker, pour formater
   le storage (`kafka-storage.sh format`) au premier lancement — ce n'est pas une
   propriété broker, d'où sa place en env var.
2. Chaque nœud possède **ses** segments et son identité gravée — partager un volume
   entre deux brokers = corruption garantie.
3. `docker compose up` échouerait avec `port is already allocated` — c'est pourquoi
   19092/19093/19094.
</details>

✅ **Vérif** — la solution complète commentée : [`solution/docker-compose.atelier.yml`](./solution/docker-compose.atelier.yml).

## 6. Étape 4 — validation avant lancement

```bash
docker compose -f docker-compose.yml config -q && echo "COMPOSE OK"
```

**Sortie attendue** : `COMPOSE OK` — silence complet de la validation.

> 📌 **Réflexe professionnel** — `config -q` valide le YAML *sans rien lancer*. Un
> compose invalide fait échouer `up` avant même de recréer quoi que ce soit, parfois
> en laissant croire que tout va bien (leçon apprise en conditions réelles sur cette
> formation même — un `environment:` vide avait invalidé toute la stack).

## 7. Étape 5 — lancement et preuves de vie

```bash
docker compose up -d
sleep 20
docker ps --filter name=kafka-a --format '{{.Names}}: {{.Status}}'
```

**Sortie attendue** — les 3 nœuds healthy (rappel : `Started` ≠ prêt, le broker met
5-10 s à ouvrir ses listeners) :

```
kafka-a1: Up 20 seconds (healthy)
kafka-a2: Up 20 seconds (healthy)
kafka-a3: Up 20 seconds (healthy)
```

### Preuve 1 — le quorum Raft est formé

```bash
docker exec kafka-a1 /opt/kafka/bin/kafka-metadata-quorum.sh \
  --bootstrap-server localhost:9092 describe --status
```

**Sortie attendue** — un leader élu, 3 votants, et vous *lisez* l'architecture KRaft :

```
ClusterId:              MkU3OEVBNTcwNTJENDM2Qk
LeaderId:               1
LeaderEpoch:            1
HighWatermark:          ...
MaxFollowerLag:         0
MaxFollowerLagTimeMs:   ...
CurrentVoters:          [1,2,3]
CurrentObservers:       []
```

> 🏛️ **Ceci remplace ZooKeeper** — cette table Raft *est* l'élection de controller.
> `MaxFollowerLag` à 0 = les trois controllers sont synchronisés. Montrez du doigt
> `CurrentVoters: [1,2,3]` : c'est `controller.quorum.voters` en vie.

### Preuve 2 — le cluster vu des brokers

```bash
docker exec kafka-a1 /opt/kafka/bin/kafka-broker-api-versions.sh \
  --bootstrap-server localhost:19092 2>/dev/null | grep -c "9092"
```

### Preuve 3 — créer un topic RF=3 et voir la réplication

```bash
docker exec kafka-a1 /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 \
  --create --topic atelier.test --partitions 3 --replication-factor 3

docker exec kafka-a1 /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --describe --topic atelier.test
```

**Sortie attendue** — chaque partition a un leader et **3 replicas synchronisés** :

```
Topic: atelier.test  Partition: 0  Leader: 1  Replicas: 1,2,3  Isr: 1,2,3
Topic: atelier.test  Partition: 1  Leader: 2  Replicas: 2,3,1  Isr: 2,3,1
Topic: atelier.test  Partition: 2  Leader: 3  Replicas: 3,1,2  Isr: 3,1,2
```

> 💡 **Lisez la distribution des leaders** — 1, 2, 3 : Kafka répartit le leadership
> pour équilibrer la charge. Et `Replicas: 1,2,3` vs `2,3,1` : l'ordre compte — le
> premier est le leader *préféré*.

## 8. Étape 6 — LA preuve : tuer un broker en pleine production de messages

C'est le moment où tout le TP se justifie — la tolérance de panne en direct.

```bash
# Terminal 1 — produire en boucle (avec -it !)
docker exec -it kafka-a1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic atelier.test \
  --producer-property acks=all
```

Tapez quelques messages. Dans un **autre terminal** :

```bash
# tuer le nœud 2
docker stop kafka-a2

# observer les ISR se contracter
docker exec kafka-a1 /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --describe --topic atelier.test
```

**Sortie attendue** — `Isr: 1,3` sur la partition dont 2 était replica : le cluster
**continue d'accepter les écritures** (min.insync.replicas=2 est encore satisfait) :

```
Topic: atelier.test  Partition: 1  Leader: 3  Replicas: 2,3,1  Isr: 3,1
```

> 🔥 **Ce que vous voyez** — le leader de la partition 1 était 2 ; il est devenu 3.
> L'élection a eu lieu en quelques secondes, sans intervention. Les messages que vous
> tapez dans le terminal 1 **continuent d'être acquittés** — c'est exactement ce que
> le trio durabilité (RF=3 + min.isr=2 + acks=all) a acheté.

```bash
# ressusciter le nœud — le follower rattrape son retard
docker start kafka-a2
sleep 20
docker exec kafka-a1 /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --describe --topic atelier.test | head -3
```

**Sortie attendue** — `Isr: 1,2,3` restauré partout : le nœud revenu a rattrapé les
messages manqués via la réplication (les « fetcher threads »).

> 🎓 **Question de synthèse** — que se serait-il passé avec
> `default.replication.factor=1` ? Et avec RF=3 mais `min.insync.replicas=1` +
> `acks=1` ? Construisez les deux scénarios de perte.

## 9. 🔧 Troubleshooting

| Symptôme | Cause réelle | Solution |
|----------|--------------|----------|
| `port is already allocated` | la stack de formation ou un autre atelier tourne | l'atelier utilise 19092+ — vérifier `docker ps` ; jamais les mêmes ports hôte |
| nœud healthy mais quorum jamais formé (`describe --status` timeout) | faute de frappe dans `controller.quorum.voters` — un hôte ne résout pas | `docker exec kafka-a1 getent hosts kafka-a2` doit résoudre ; comparez les 3 fichiers |
| `InconsistentClusterIdException` dans les logs | CLUSTER_ID différent entre nœuds, ou volume réutilisé d'un ancien cluster | uniformiser l'ID, ou `docker compose down -v` pour repartir de zéro |
| `node.id` collision | deux fichiers avec le même id | le second nœud refuse de démarrer — vérifier `node.id` dans chaque properties |
| produce vers 19092 échoue après bootstrap réussi | le classique `advertised.listeners` — le client reçoit `kafka-aN` injoignable depuis l'hôte | vérifier que `PLAINTEXT_HOST` annonce bien `localhost:1909x` |
| console-producer muet | `docker exec` sans `-it` | toujours `-it` pour les outils interactifs |
| `Started` mais connexions refusées | broker encore en démarrage (5-10 s) | attendre `(healthy)` — règle d'or du module |
| `down` puis `up` : données toujours là | c'est le but des volumes ! | `docker compose down -v` pour tout effacer vraiment |

## 10. Nettoyage

```bash
cd ~/atelier-kafka
docker compose down -v     # -v supprime aussi les volumes — remise à zéro complète
```

> 📌 **Pourquoi `-v` ici** — c'est un atelier jetable. Sur la stack de formation, ne
> jamais ajouter `-v` : les données des TPs précédents y vivent.

## Exercices pour aller plus loin

1. **Scaling** — ajoutez un 4ᵉ nœud `broker` seul (sans rôle controller) : que faut-il
   changer dans ses properties ? Peut-il voter ?
2. **Le quorum à 2** — retirez un voter de la liste sur les 3 nœuds et redémarrez :
   observez l'instabilité. Pourquoi les quorums pairs sont-ils un anti-pattern ?
3. **Inspection disque** — `docker exec kafka-a1 ls /var/lib/kafka/data` : retrouvez
   `__cluster_metadata-0` et les partitions d'`atelier.test` — reliez au lab 1.1b.
