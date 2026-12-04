# Atelier 01c — Cluster Kafka 3 nœuds full stack : configuration et tolérance de panne

> ⏱️ 1 h 15 · J1 après-midi (avancé) — *« installation et configuration de Kafka 4.0
> en cluster »* — la version multi-nœuds du programme.
> Objectif : faire tourner le **vrai** cluster de la formation — 3 brokers KRaft +
> toute la stack (kafka-ui, schema-registry) — et **prouver** la réplication en
> tuant un broker en pleine production de messages.

> 📌 **Position** : après l'atelier 01 (single-node maîtrisé). Peut remplacer le
> single-node comme socle des ateliers suivants — ou servir de démonstration
> formateur en fin de J1.

## Prérequis — rien à arrêter à la main

Le script de démarrage **bascule automatiquement** : si le single-node tourne,
il est arrêté proprement avant le déploiement du cluster. Les deux stacks
publient les mêmes ports (9092/8090/8081) et ne peuvent pas cohabiter — mais
leurs volumes sont distincts : **aucune donnée n'est perdue** lors d'une bascule.

## 1. Démarrer le cluster complet

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster
./scripts/up.sh cluster
```

**Sortie attendue** — notez les deux premières lignes si le single-node tournait :

```
🔀 bascule détectée — arrêt propre de la stack single-node…
   ✔ arrêtée — données kafka remises à zéro (clean slate, comme down.sh)

Starting Kafka KRaft CLUSTER (3 nodes)...
Checking for existing containers...
Waiting for services to be ready...
  ✔ kafka1 ready
  ✔ kafka2 ready
  ✔ kafka3 ready
  ✔ kafka-ui ready
  ✔ schema-registry ready

✅ Kafka KRaft cluster is ready!

Broker endpoints :
  kafka1: localhost:9092   kafka2: localhost:9093   kafka3: localhost:9094
 ✔ Container kafka2           Healthy
 ✔ Container kafka3           Healthy
 ✔ Container kafka-ui         Started
 ✔ Container schema-registry  Started
```

> ⏳ 3 brokers qui forment un quorum Raft = plus long qu'un single-node — le script
> attend chaque service (jusqu'à 5 min par conteneur si nécessaire).
> Vérifiez : `docker ps --format '{{.Names}} {{.Status}}' | grep kafka` —
> les TROIS doivent être `healthy` avant de continuer.

```mermaid
flowchart TB
    subgraph QUORUM["Quorum Raft — 3 contrôleurs s'élisent"]
        direction LR
        C1["kafka1 :9093<br/>voter 1"]
        C2["kafka2 :9093<br/>voter 2"]
        C3["kafka3 :9093<br/>voter 3"]
        C1 <-.->|élection<br/>métadonnées| C2
        C2 <-.-> C3
        C1 <-.-> C3
    end
    subgraph DATA["Données — partitions répliquées"]
        P["Topic banking.transactions<br/>3 partitions × RF 3"]
    end
    QUORUM --> DATA
    CLI[CLI in-container] -->|bootstrap<br/>localhost:29092| C1
    HOST[Client hôte VM] -->|localhost:9092| C1
    HOST -->|localhost:9093| C2
    HOST -->|localhost:9094| C3
```

## 2. Comprendre la configuration — 3 fichiers, une seule différence vitale

```bash
diff config/cluster-broker-1.properties config/cluster-broker-2.properties
```

**Sortie attendue** : seulement `node.id` (et rien d'autre de structurel) change.

```bash
grep -E "node.id|quorum" config/cluster-broker-1.properties
```

**Attendu** :

```
node.id=1
controller.quorum.voters=1@kafka1:9093,2@kafka2:9093,3@kafka3:9093
```

> 🎓 **La règle d'or du cluster KRaft** — la liste `controller.quorum.voters` est
> **identique sur les 3 nœuds** : c'est la définition même du cluster. Seul
> `node.id` individualise chaque membre. (L'atelier 1.1c du repo vous fait
> construire ces fichiers à la main — ici ils sont fournis, vous les vérifiez.)

| Port hôte | Broker | Usage |
|-----------|--------|-------|
| 9092 | kafka1 | bootstrap principal depuis la VM |
| 9093 | kafka2 | bootstrap alternatif |
| 9094 | kafka3 | bootstrap alternatif |

En interne docker, les 3 brokers sont joints par `kafka1:29092`, `kafka2:29092`,
`kafka3:29092` — c'est ce qu'utilisent kafka-ui et vos applications conteneurisées.

## ⚠️ Règle d'or des CLI en cluster — quel bootstrap dans le conteneur ?

Dans toutes les commandes `docker exec kafka1 …` de cet atelier, le bootstrap
est **`localhost:29092`** — PAS 9092. Voici pourquoi — c'est la leçon
`advertised.listeners` de l'atelier 01 qui revient en version cluster :

```
dans le conteneur kafka1 :
  localhost:9092  → listener PLAINTEXT_HOST — bootstrap OK, MAIS la metadata
                    annonce localhost:9092/9093/9094 (adresses pour la VM !)
                    → localhost:9093 DANS kafka1 = le port CONTROLLER de kafka1
                      → UnsupportedVersionException: does not support METADATA
                    → localhost:9094 DANS kafka1 = rien → connection refused
  localhost:29092 → listener PLAINTEXT interne — metadata annonce
                    kafka1/2/3:29092, résolus par le DNS docker → tout marche
```

> 🎓 **La règle** : à l'intérieur d'un conteneur, on parle aux brokers par leur
> listener **interne** ; les adresses `PLAINTEXT_HOST` sont réservées aux clients
> sur la VM elle-même. Si vous voyez `does not support METADATA` en cluster,
> c'est presque toujours ce piège — vous avez tapé un controller par mégarde.

## 3. Le quorum Raft en vie — la preuve par les métadonnées

```bash
docker exec kafka1 /opt/kafka/bin/kafka-metadata-quorum.sh \
  --bootstrap-server localhost:29092 describe --status
```

**Sortie attendue** :

```
ClusterId:          x4fG…
LeaderId:           1
LeaderEpoch:        1
HighWatermark:      …
MaxFollowerLag:     0
MaxFollowerLagTimeMs: 0
CurrentVoters:      [1,2,3]
CurrentObservers:   []
```

> 🎓 Lisez cette sortie comme un médecin lit un ECG :
> - **`CurrentVoters: [1,2,3]`** — les 3 controleurs du quorum, en vie
> - **`LeaderId`** — un seul leader de métadonnées à la fois (peut être 1, 2 ou 3)
> - **`MaxFollowerLag: 0`** — les followers sont à jour, cluster sain
>
> C'est `controller.quorum.voters` **en train de fonctionner** — plus un concept.

## 4. Créer un topic répliqué — la différence fondamentale

> ⚠️ Si le topic existe déjà en 1 partition / RF=1 (auto-créé par un producer
> après une création manuelle ratée — vérifiez avec `--describe`), supprimez-le
> d'abord : `--delete --topic banking.transactions`. Seule la création explicite
> garantit RF=3.

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3

docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions
```

**Sortie attendue** :

```
Topic: banking.transactions  PartitionCount: 3  ReplicationFactor: 3
  Partition: 0  Leader: 1  Replicas: 1,2,3  Isr: 1,2,3
  Partition: 1  Leader: 2  Replicas: 2,3,1  Isr: 2,3,1
  Partition: 2  Leader: 3  Replicas: 3,1,2  Isr: 3,1,2
```

| Colonne | Signification |
|---------|---------------|
| `Leader` | le broker qui sert les lectures/écritures de cette partition |
| `Replicas` | les 3 copies — **l'ordre compte** : le premier est le leader préféré |
| `Isr` | In-Sync Replicas — ceux qui sont à jour **en ce moment** |

> 🎓 **Les leaders sont distribués** : partition 0 sur broker 1, partition 1 sur
> broker 2… Chaque broker est leader d'environ un tiers des partitions — c'est
> l'équilibrage de charge natif de Kafka, aucune config à faire.

## 5. 💥 L'expérience centrale — tuer un broker en pleine production

### 5.1 Terminal A — production continue

```bash
i=0; while true; do
  i=$((i+1))
  TXN="TXN-$(printf %05d $i)"
  ACC="FR76$((RANDOM % 900000 + 100000))"
  case $((RANDOM % 3)) in 0) OP="DEBIT";; 1) OP="CREDIT";; *) OP="VIREMENT";; esac
  AMT="$((RANDOM % 5000 + 10)).$((RANDOM % 100))"
  echo "$TXN:{\"transactionId\":\"$TXN\",\"account\":\"$ACC\",\"operation\":\"$OP\",\"amount\":$AMT,\"currency\":\"EUR\"}"
  sleep 0.3
done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=: \
  --command-property acks=all
```

> 📌 **Clé = transactionId, valeur = JSON** : la clé détermine la partition
> (même clé → même partition → ordre garanti par transaction). Les virements
> d'un même compte se distribuent selon la clé — regardez les montants et
> comptes défiler côté consumer.

> 📌 Notez `acks=all` — le producer exige l'acquittement de **tous** les replicas
> synchronisés. C'est la config qui rend la survie possible : aucune transaction
> acquittée ne sera perdue quand kafka2 tombera.

### 5.2 Terminal B — consommation continue

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --group atelier-cluster --from-beginning
```

### 5.3 Terminal C — le meurtre

```bash
# photographier l'avant
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions | grep Partition

docker kill kafka2

# observer l'après — quelques secondes plus tard
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions | grep Partition
```

**Sortie attendue** — partition 1 (dont kafka2 était leader) a un **nouveau leader** :

```
  Partition: 1  Leader: 3  Replicas: 2,3,1  Isr: 3,1     ← 2 a disparu de l'ISR !
```

> 🎓 **Ce qui vient de se passer** — une élection de leader :
> 1. le contrôleur détecte la mort de kafka2 (heartbeats perdus)
> 2. pour chaque partition dont kafka2 était leader, un replica **synchronisé**
>    est promu — ici broker 3
> 3. kafka2 est sorti de l'ISR de toutes les partitions
> 4. **le terminal A continue de produire** — regardez : pas de perte, quelques
>    erreurs transitoires de retry au maximum
>
> C'est la promesse Kafka tenue sous vos yeux : `acks=all` + ISR ≥ 1 = zéro perte.

### 5.4 Et le consumer ?

Le terminal B **n'a rien vu passer** — le groupe suit les nouveaux leaders
automatiquement. C'est toute la valeur du protocole.

### 5.5 La guérison

```bash
docker start kafka2
sleep 20

docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions | grep Partition
```

**Sortie attendue** : `Isr: 1,2,3` restauré partout — kafka2 a **rattrapé** son
retard en répliquant depuis les leaders. L'état sain est revenu **sans intervention**.

> ⚠️ Notez que kafka2 ne redevient **pas** leader automatiquement — les leaders
> ne bougent pas sans raison (sauf `auto.leader.rebalance` après délai). La
> distribution des rôles n'est pas la distribution de copies.

## 6. Vérifier dans Kafka UI — la dimension visuelle

Ouvrez http://localhost:8090 :

- **Brokers** : 3 nœuds listés — kafka2 a disparu puis réapparu pendant l'expérience
- **Topics → banking.transactions** : la distribution des leaders par partition
- **Consumers → atelier-cluster** : le LAG du groupe en temps réel

> 📌 Moment formateur : faire l'expérience du kill **pendant que les apprenants
> regardent kafka-ui** — le broker grisé, l'ISR qui se réduit, puis la guérison.
> C'est la démo la plus marquante de la journée.

## 7. Durcir le topic — min.insync.replicas

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type topics --entity-name banking.transactions \
  --alter --add-config min.insync.replicas=2
```

> 🎓 **Le couple de production** : `acks=all` (producer) + `min.insync.replicas=2`
> (topic) = écriture acceptée seulement si au moins 2 replicas confirment. Avec
> RF=3, vous survivez à la perte d'un broker **en écriture comme en lecture**.
> Question de réflexion : que se passe-t-il si DEUX brokers tombent avec cette
> config ? (Réponse : les écritures sont **refusées** — disponibilité sacrifiée
> à la cohérence. C'est un choix, pas une panne.)

## 8. Arrêt propre et retour au single-node

```bash
# Ctrl+C sur les terminals A et B, puis :
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster

# pour continuer les ateliers en single-node — la bascule est automatique :
./scripts/up.sh

# ou arrêter sans redémarrer :
./scripts/down.sh cluster
```

## ✅ Checklist de validation

- [ ] Les 3 brokers `healthy`, `CurrentVoters: [1,2,3]` observé
- [ ] Diff des 3 fichiers de config compris : seul `node.id` change
- [ ] Topic RF=3 décrit — leaders distribués, ISR plein
- [ ] Broker tué en production : élection observée, **aucune perte**, consumer transparent
- [ ] Redémarrage : ISR guéri automatiquement
- [ ] Je sais expliquer `acks=all` + `min.insync.replicas=2` et le sacrifice disponibilité/cohérence
- [ ] Cluster arrêté proprement

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| un broker ne devient jamais healthy | config montée invalide ou port host occupé | `docker logs kafka2 --tail 30` ; vérifier qu'aucune autre stack ne tourne |
| `UnsupportedVersionException: does not support METADATA` | bootstrap 9092 dans le conteneur — la metadata host vous fait taper le controller | **règle d'or** : `localhost:29092` en interne |
| topic en 1 partition / RF=1 au lieu de 3/3 | création explicite ratée → auto-création par le producer | supprimer le topic, recréer explicitement |
| `CurrentVoters` ne montre pas [1,2,3] | quorum mal formé — fichiers incohérents | vérifier que les 3 `cluster-broker-*.properties` ont la MÊME ligne voters |
| le producer s'arrête au kill | `acks` trop faible ou timeout court | c'est l'expérience : avec `acks=0/1` la perte est réelle — comparez ! |
| l'élection prend > 30 s | heartbeat timeouts par défaut | normal en config par défaut — patience, c'est aussi la leçon |
| kafka2 ne revient pas dans l'ISR | rattrapage en cours sur gros volume | observer `MaxFollowerLag` dans le quorum status |
| ports déjà alloués au démarrage | le single-node tourne encore | étape prérequis — `down` obligatoire |
