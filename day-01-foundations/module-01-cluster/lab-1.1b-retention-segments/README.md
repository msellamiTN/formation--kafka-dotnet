# TP — Politiques de rétention & segments de log

<!-- nav-sequence -->
> [⬅️ lab 1.1a — config broker](../lab-1.1a-broker-configuration/README.md) · [🏠 index](../../../README.md) · [lab 1.2a — producer basique ➡️](../../module-02-producer/lab-1.2a-producer-basic/README.md)


> 🎯 **Programme M2i — Jour 1** : *« Politiques de rétention »* et *« Fichiers journaux de Kafka »*.
> Objectif : **voir de ses propres yeux** comment Kafka organise les données sur disque
> (segments) et comment la rétention les supprime.
>
> ⏱️ Durée : 30 minutes — cluster Docker du module-01 démarré.

## 1. Comprendre l'organisation sur disque

Chaque partition est un répertoire ; chaque répertoire contient des **segments** —
fichiers `.log` nommés d'après l'offset de leur premier message :

```
kafka-data/
└── banking.transactions-0/        ← partition 0 du topic
    ├── 00000000000000000000.log   ← segment : offsets 0..N
    ├── 00000000000000000000.index
    ├── 00000000000000000000.timeindex
    ├── 00000000000000001234.log   ← segment suivant : commence à l'offset 1234
    └── leader-epoch-checkpoint
```

Le `.index` mappe offset → position dans le `.log` ; le `.timeindex` mappe timestamp → offset.
**C'est ça, « l'abstraction des logs » du programme** : un journal append-only découpé en fichiers.

### 🔍 Observer

```bash
# Lister les partitions et segments d'un topic
docker exec kafka ls -la /var/lib/kafka/data/ | head -20
docker exec kafka ls /var/lib/kafka/data/banking.transactions-0/ 2>/dev/null || \
docker exec kafka sh -c 'ls -d /var/lib/kafka/data/banking.transactions-* 2>/dev/null | head -5'
```

> 💡 **Dans notre stack le chemin est `/var/lib/kafka/data`** (volume `kafka-data` du compose).
> Pour un cluster quelconque, découvrez-le plutôt que de deviner :
>
> ```bash
> # Méthode fiable : la variable d'environnement du conteneur ou la config broker
> docker exec kafka sh -c 'printenv | grep -i log_dirs; grep -h "^log.dirs" /opt/kafka/config/kraft/server.properties 2>/dev/null'
> ```

## 2. Produire et observer la croissance des segments

```bash
# Créer un topic dédié au TP avec des petits segments (rotation rapide)
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --create --if-not-exists \
  --topic tp.retention --partitions 1 --replication-factor 1 \
  --config segment.bytes=10240 \
  --config retention.ms=60000 \
  --config cleanup.policy=delete

# Produire 200 messages d'un coup
for i in $(seq 1 200); do
  echo "message-$i-$(date +%s)"
done | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic tp.retention
```

**Question 1** — pourquoi `segment.bytes=10240` ? Réponse : pour forcer la rotation des segments
en quelques messages au lieu du 1 Go par défaut, et rendre le mécanisme observable en TP.

```bash
# Observer la rotation : plusieurs fichiers .log apparaissent
docker exec kafka ls /var/lib/kafka/data/tp.retention-0/
```

## 3. La rétention en action

`retention.ms=60000` — tout segment entièrement plus vieux qu'une minute devient éligible
à la suppression. Le thread de nettoyage passe périodiquement (`log.retention.check.interval.ms`).

```bash
# Noter les segments présents
docker exec kafka ls /var/lib/kafka/data/tp.retention-0/ > /tmp/avant.txt; cat /tmp/avant.txt

# Attendre 2-3 minutes puis comparer
sleep 150
docker exec kafka ls /var/lib/kafka/data/tp.retention-0/
```

**Question 2** — le *dernier* segment (le segment actif) disparaît-il aussi ? Non : un segment
actif n'est jamais supprimé tant qu'on écrit dedans, même au-delà de la rétention. La rétention
ne s'applique qu'aux segments **clos**.

**Question 3** — les messages sont-ils encore consommables après expiration ? Vérifiez :

```bash
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic tp.retention \
  --from-beginning --max-messages 5 --timeout-ms 3000
```

## 4. `cleanup.policy=compact` — l'autre monde

La compaction conserve la **dernière valeur par clé** au lieu de supprimer par âge — c'est le
mécanisme des tables de faits (et des topics internes de Kafka Streams) :

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --create --if-not-exists \
  --topic tp.compacted --partitions 1 --replication-factor 1 \
  --config cleanup.policy=compact --config segment.bytes=10240 \
  --config min.cleanable.dirty.ratio=0.1

# 3 écritures pour la même clé — seule la dernière survivra à la compaction
printf 'CUST-001:{"solde":100}\nCUST-001:{"solde":250}\nCUST-001:{"solde":80}\nCUST-002:{"solde":500}\n' | \
  docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic tp.compacted \
  --property parse.key=true --property key.separator=:
```

## 5. Modifier la rétention à chaud

```bash
# kafka-configs.sh modifie la config sans recréer le topic
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 --alter \
  --entity-type topics --entity-name tp.retention \
  --add-config retention.ms=86400000

# Vérifier
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 --describe \
  --entity-type topics --entity-name tp.retention
```

## Exercices

1. Produisez en continu dans `tp.retention` avec `retention.ms=60000` pendant 5 minutes.
   Le débit d'écriture peut-il « surpasser » la rétention ? Que devient l'espace disque ?
2. Quelle est la différence entre `retention.ms` et `retention.bytes` ? Lequel des deux est
   évalué en premier ? (Indice : les deux sont évalués indépendamment — le premier qui matche gagne.)
3. Sur `tp.compacted` : produisez une clé avec une valeur `null` (un *tombstone*). Que devient-elle
   après compaction ? À quoi sert ce mécanisme dans un système événementiel ?
4. Retrouvez dans la configuration broker la valeur de `log.retention.check.interval.ms` et
   expliquez pourquoi vos segments ne disparaissent pas à la seconde près.

## Nettoyage

```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --delete --topic tp.retention
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --delete --topic tp.compacted
```
