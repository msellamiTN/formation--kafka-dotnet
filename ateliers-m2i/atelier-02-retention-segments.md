# Atelier 02 — Rétention & segments : Kafka sur disque

> ⏱️ 45 min · J1 après-midi — *« Politiques de rétention, fichiers journaux »* (programme officiel)
> Objectif : voir de vos yeux comment Kafka organise les données — topics → partitions
> → segments — et déclencher vous-même un nettoyage de rétention.

## Prérequis — le **cluster 3 nœuds** doit tourner

```bash
docker ps --filter name=kafka1 --format '{{.Names}} — {{.Status}}'
```

**Attendu** : `kafka1 — Up X (healthy)`. Sinon :

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster
./scripts/up.sh cluster
```

On explore le disque de **kafka1** — les segments s'y comportent exactement comme
sur un broker seul, mais les données sont répliquées sur kafka2/kafka3.
Le topic `banking.transactions` peut exister — il sera recréé si besoin.

## 1. Produire des données à explorer

```bash
# le topic existe-t-il ?
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \| `Invalid value 1024 for configuration segment.bytes` | plancher imposé : 1 Mio minimum | utiliser `segment.ms` pour la démo (ou 1048576 + beaucoup de données) |

  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3

# produire 100 transactions réalistes (même format que les ateliers 01c/03)
for i in $(seq 1 100); do
  TXN="TXN-$(printf %05d $i)"
  ACC="FR76$((RANDOM % 900000 + 100000))"
  case $((RANDOM % 3)) in 0) OP="DEBIT";; 1) OP="CREDIT";; *) OP="VIREMENT";; esac
  AMT="$((RANDOM % 5000 + 10)).$((RANDOM % 100))"
  echo "$ACC:{\"transactionId\":\"$TXN\",\"account\":\"$ACC\",\"operation\":\"$OP\",\"amount\":$AMT,\"currency\":\"EUR\"}"
done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

**Sortie attendue** : aucune (silence = succès pour le producer pipé).

## 2. Le disque — où sont les données ?

```bash
docker exec kafka1 ls -la /var/lib/kafka/data/ | grep banking
```

**Sortie attendue** :

```
drwxr-xr-x  2 appuser appuser 4096 … banking.transactions-0
drwxr-xr-x  2 appuser appuser 4096 … banking.transactions-1
drwxr-xr-x  2 appuser appuser 4096 … banking.transactions-2
```

> 🎓 **Lecture** : `banking.transactions-0` = topic `banking.transactions`,
> **partition 0**. Un répertoire par partition — le partitionnement est une
> structure de dossiers, pas une abstraction. 3 partitions → 3 dossiers.

> ⚠️ **Ne faites PAS `ls … | head -15`** : le répertoire contient aussi les 50
> partitions de `__consumer_offsets` (le topic interne des offsets de groupes) et
> `__cluster_metadata` (le journal Raft du quorum KRaft !). L'underscore `_` se
> trie **avant** les lettres — vos topics n'apparaissent jamais dans les 15
> premières lignes. Filtrez avec `grep` ou listez le dossier directement.
> Bonus pédagogique : `__cluster_metadata-0` est visible ici — KRaft stocke ses
> métadonnées dans un topic Kafka comme les autres.

> 💡 **Bonus cluster** : RF=3 sur 3 brokers → chaque broker héberge les 3
> partitions. Vérifiez la réplication sur disque :
> `docker exec kafka2 ls /var/lib/kafka/data/ | grep banking` — mêmes dossiers.
> Deux exemplaires physiques de chaque segment, sur deux machines distinctes.

```mermaid
flowchart LR
    W["écriture<br/>producer"] --> S3
    subgraph P0["banking.transactions-0/"]
        direction LR
        S1["0000…0.log<br/>segment ancien<br/>(fermé)"]
        S2["0000…8.log<br/>segment<br/>(fermé)"]
        S3["0000…15.log<br/>segment ACTIF<br/>(seul en écriture)"]
    end
    S3 -->|segment.ms<br/>écoulé| R["roulement →<br/>nouveau segment"]
    S1 -.->|rétention dépassée<br/>ou segment supprimable| D{{suppression}}
```

## 3. À l'intérieur d'une partition : les segments

```bash
docker exec kafka1 ls -la /var/lib/kafka/data/banking.transactions-0/
```

**Sortie attendue** :

```
-rw-r--r-- 1 root root 10485760 … 00000000000000000000.index
-rw-r--r-- 1 root root      1523 … 00000000000000000000.log
-rw-r--r-- 1 root root 10485780 … 00000000000000000000.timeindex
-rw-r--r-- 1 root root        12 … leader-epoch-checkpoint
```

| Fichier | Rôle |
|---------|------|
| `00000000000000000000.log` | **les messages** — le nom est l'offset de début du segment |
| `.index` | offset → position dans le .log (lookup rapide) |
| `.timeindex` | timestamp → position (pour la rétention et les seeks temporels) |
| `leader-epoch-checkpoint` | continuité de leadership — protection contre les données orphelines |

> 📌 Le triple `.index`/`.timeindex` de 10 Mo est pré-alloué (sparse) — la taille
> réelle des données est dans le `.log`. Ne vous fiez pas à `ls` pour l'espace utile.

## 4. Lire un segment brut

```bash
docker exec kafka1 /opt/kafka/bin/kafka-dump-log.sh \
  --files /var/lib/kafka/data/banking.transactions-0/00000000000000000000.log 2>/dev/null | head -8
```

**Sortie attendue** — les métadonnées de batch puis vos messages :

```
baseOffset: 0 lastOffset: 2 count: 3 baseSequence: -1 lastSequence: -1
  producerId: -1 …
| offset: 0 CreateTime: … keysize: -1 valuesize: 14 payloadsize: 14
```

> 🎓 Vous lisez **le format interne de Kafka** — records batchés, offsets,
> timestamps. C'est exactement ce que répliquent les followers et ce que lisent
> les consumers. Plus rien de magique.

## 5. Déclencher un roll de segment

`log.segment.bytes=1G` par défaut : un seul segment ici. Deux leviers de rolling
existent — **la taille** (`segment.bytes`) et **le temps** (`segment.ms`).

> ⚠️ **Kafka moderne impose `segment.bytes ≥ 1048576` (1 Mio)** — l'ancienne
> astuce de formation `segment.bytes=1024` est rejetée :
> `InvalidConfigurationException: Value must be at least 1048576`.
> Remplir 1 Mio × 3 partitions en formation est lent — le levier **temps** est
> bien plus pratique pour la démo. On utilise donc `segment.ms` :

```bash
# un nouveau segment toutes les 5 secondes maximum
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type topics --entity-name banking.transactions \
  --alter --add-config segment.ms=5000

# produire par petites vagues espacées — chaque vague dépasse le délai
for wave in 1 2 3; do
  for i in $(seq 1 30); do
    TXN="TXN-$(printf %05d $((wave * 100 + i)))"
    ACC="FR76$((RANDOM % 900000 + 100000))"
    case $((RANDOM % 3)) in 0) OP="DEBIT";; 1) OP="CREDIT";; *) OP="VIREMENT";; esac
    echo "$ACC:{\"transactionId\":\"$TXN\",\"account\":\"$ACC\",\"operation\":\"$OP\",\"amount\":$((RANDOM % 5000 + 10)).00,\"currency\":\"EUR\"}"
  done | \
    docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
    --bootstrap-server localhost:29092 --topic banking.transactions \
    --reader-property parse.key=true --reader-property key.separator=:
  echo "── vague $wave produite, pause de 6 s…"
  sleep 6
done

# attendre que le roulement temporel s'applique partout, puis observer
sleep 6
docker exec kafka1 ls /var/lib/kafka/data/banking.transactions-0/ | grep '\.log'
```

**Sortie attendue** — **plusieurs** segments :

```
00000000000000000000.log
00000000000000000012.log
00000000000000000029.log
```

> 🎓 **Le nom du nouveau segment = l'offset de son premier message.** Kafka ne
> réécrit jamais un segment fermé — append-only, c'est la source de sa performance.

> 💡 **Et la taille dans tout ça ?** En production c'est `segment.bytes` qui
> dimensionne (défaut 1 Gio — compromis entre granularité de rétention et nombre
> de fichiers ouverts). `segment.ms` (défaut 7 jours) est le filet de sécurité
> temporel. Les deux déclenchent le roll indépendamment : **le premier atteint
> gagne**. Si vous voulez voir le roll par taille malgré le plancher d'1 Mio :
> `--alter --add-config segment.bytes=1048576` puis produisez ~3 000 transactions
> avec un champ de remplissage — mais les 5 secondes de `segment.ms` ont déjà
> fait la démonstration.

## 6. La rétention en action — nettoyage réel

### 6.1 Configurer une rétention ultra-courte

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type topics --entity-name banking.transactions \
  --alter --add-config retention.ms=10000,segment.ms=5000
```

### 6.2 Photographier l'avant

```bash
docker exec kafka1 ls /var/lib/kafka/data/banking.transactions-0/ > /tmp/avant.txt
cat /tmp/avant.txt
```

### 6.3 Attendre le passage du nettoyeur

Le thread de nettoyage passe selon `log.retention.check.interval.ms` (5 min par
défaut — patience, ou observez) :

```bash
# patientez 1-2 min puis comparez
docker exec kafka1 ls /var/lib/kafka/data/banking.transactions-0/
```

**Sortie attendue** : les **anciens segments ont disparu** — il ne reste que
le segment actif et les plus récents. Seuls les segments **fermés** sont éligibles
à la suppression : le segment actif ne meurt jamais par rétention.

> ⚠️ **Leçon de production** : la rétention supprime des segments entiers fermés.
> Une rétention de 10 s ne signifie pas « chaque message vit 10 s » mais
> « chaque segment fermé dont le plus vieux message dépasse 10 s est supprimé ».
> Granularité = le segment, pas le message.

## 7. Résolution de l'énigme de l'espace disque

```bash
docker exec kafka1 du -sh /var/lib/kafka/data/ 2>/dev/null
docker exec kafka1 sh -c 'du -sh /var/lib/kafka/data/banking.transactions-*'
```

Comparez les partitions : sont-elles équilibrées ? Rappel — sans clé, le producer
répartit en round-robin par batch ; l'atelier 03 montrera l'effet des clés.

## 8. Restauration — rendre l'environnement propre

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic banking.transactions 2>/dev/null || true
```

## ✅ Checklist de validation

- [ ] J'ai vu les 3 répertoires de partition du topic
- [ ] J'ai lu les triplets `.log`/`.index`/`.timeindex` et je sais ce que chacun fait
- [ ] `kafka-dump-log.sh` m'a montré un message brut avec son offset
- [ ] J'ai provoqué un roll de segment et vu plusieurs fichiers `.log` numérotés par offset
- [ ] La rétention a supprimé des segments devant moi — segments entiers, fermés uniquement
- [ ] Topic nettoyé en sortie

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| `banking.transactions-*` absent du disque malgré production OK | le topic pré-existait en RF=1 d'une vieille création — `--if-not-exists` ignore silencieusement vos paramètres | `--describe` d'abord ; si RF=1 : delete + recreate en RF=3 + reproduire |
| `ls` montre des .index de 10 Mo mais le topic est « vide » | pré-allocation sparse | regarder le `.log`, pas les index |
| la rétention ne supprime rien | nettoyeur pas encore passé (5 min) | patience — ou réduire l'intervalle au broker |
| les segments ne rollent pas | 1 Ko non atteint **par partition** | produire plus — les messages se répartissent sur 3 partitions |
| un seul .log alors que 200 messages produits | messages trop petits même cumulés | augmenter la taille du payload dans la boucle |
| `InconsistentClusterIdException` dans les logs broker | storage reformaté par accident | ne jamais reformater un broker qui a des données — lab 1.1d le détaille |
