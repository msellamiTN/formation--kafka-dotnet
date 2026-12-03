# Atelier 05 — Consumer CLI, groupes de consommation et rééquilibrage

> ⏱️ 45 min · J2 matin — *« Consumer Kafka, groupes, créer un consumer.properties »*
> Objectif : comprendre le mécanisme le plus important de Kafka côté lecture —
> le consumer group — en le voyant se rééquilibrer sous vos yeux.

## Prérequis

```bash
docker ps --filter name=kafka1 --format '{{.Names}} — {{.Status}}'   # healthy requis
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3

# VÉRIFICATION BLOQUANTE — l'expérience du rebalance EXIGE 3 partitions :
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions | grep -E "PartitionCount"
```

> 💡 Le topic contient déjà les transactions des ateliers 02/03/04 — parfait :
> consommer un flux **mélangé** (CLI + API java) est plus réaliste qu'un fixture.
> On en ajoute une vague fraîche pour la lisibilité des expériences.

> ⚠️ **Le piège invisible de cet atelier** : si le topic est en 1 partition
> (héritage d'une vieille création — `--if-not-exists` ne corrige jamais la
> config existante), tout le reste **semble** fonctionner… sauf que tous les
> messages tombent en `Partition:0` et que le rebalance de la section 4 est
> impossible (1 partition = 1 seul consumer actif, point final). Contrat non
> négociable : `PartitionCount: 3  ReplicationFactor: 3` au describe. Sinon :
> delete le topic, attendez sa disparition complète dans `--list`, recréez.

## 1. Préparer des données — le format transactions unifié

```bash
for i in $(seq 1 30); do
  ACC="FR7630000$((i % 3 + 1))"
  TXN="TXN-05-$(printf %03d $i)"
  case $((RANDOM % 3)) in 0) OP="DEBIT";; 1) OP="CREDIT";; *) OP="VIREMENT";; esac
  echo "$ACC:{\"transactionId\":\"$TXN\",\"account\":\"$ACC\",\"operation\":\"$OP\",\"amount\":$((i * 15)).00,\"currency\":\"EUR\"}"
done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

> 📌 Clé = **compte** (la pratique métier de l'atelier 03) : les opérations de
> `FR76300001` atterrissent toutes dans la même partition — observez-le en
> lisant avec `print.partition`.

## 2. Un consumer seul — il mange toutes les partitions

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --group atelier05 --from-beginning --max-messages 10 \
  --formatter-property print.partition=true
```

**Sortie attendue** : des messages marqués `Partition:0`, `Partition:1` **et**
`Partition:2` — un consumer seul dans son groupe est assigné à **toutes** les
partitions. Vous croiserez les transactions JSON des ateliers précédents et
celles de la vague fraîche.

## 3. Le cœur du sujet : kafka-consumer-groups.sh

```bash
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --group atelier05 --describe
```

**Sortie attendue** (les chiffres varient) :

```
GROUP     TOPIC                 PARTITION  CURRENT-OFFSET  LOG-END-OFFSET  LAG  CONSUMER-ID  HOST  CLIENT-ID
atelier05 banking.transactions  0          45              45              0    -            -     -
atelier05 banking.transactions  1          38              38              0    -            -     -
atelier05 banking.transactions  2          41              41              0    -            -     -
```

| Colonne | Signification | En production |
|---------|---------------|---------------|
| `CURRENT-OFFSET` | où le groupe en est | avance à chaque commit |
| `LOG-END-OFFSET` | où le topic en est | avance à chaque production |
| **`LAG`** | le retard — end minus current | **LA métrique à monitorer** |

> 🎓 Le consumer précédent a terminé (max-messages) — c'est pourquoi aucun
> `CONSUMER-ID` n'est visible. Le groupe existe **indépendamment des consumers** :
> c'est une entité persistante, ses offsets vivent dans `__consumer_offsets` —
> les 50 dossiers que vous avez vus sur disque à l'atelier 02 !

```mermaid
flowchart TB
    subgraph AVANT["1 membre"]
        A["console-consumer-A<br/>partitions 0 + 1 + 2"]
    end
    subgraph APRES["2 membres — coopérative rebalancing"]
        B["console-consumer-A<br/>partitions 0 + 1"]
        C["console-consumer-B<br/>partition 2"]
    end
    AVANT -->|+1 consumer rejoint<br/>le groupe| APRES
    P["3 partitions fixes<br/>→ max 3 consumers utiles"] -.-> APRES
```

## 4. Le rééquilibrage en direct — l'expérience centrale

Ouvrez **deux terminaux**.

### Terminal A — premier membre du groupe

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --group atelier05-live --formatter-property print.partition=true
```

Laissez tourner. Dans un **troisième terminal**, observez :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --group atelier05-live --describe --members
```

**Sortie attendue** : 1 membre, assigné aux partitions `0,1,2` (colonne ASSIGNMENT).

### Terminal B — un deuxième membre rejoint

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --group atelier05-live --formatter-property print.partition=true
```

Retournez au describe :

```
CONSUMER-ID                        HOST  CLIENT-ID  #PARTITIONS
console-consumer-xxxxx             …     …          2 (0, 1)
console-consumer-yyyyy             …     …          1 (2)
```

> 🎓 **Vous venez de voir un rebalance** : 3 partitions, 2 consumers →
> répartition 2+1. Tuez le terminal B (Ctrl+C) — après quelques secondes
> (session timeout), re-describe : A récupère tout. **C'est l'élasticité Kafka.**
>
> Et la limite : un 4ᵉ consumer dans ce groupe serait **inactif** — 3 partitions,
> jamais plus de 3 consumers utiles. Le nombre de partitions borne le parallélisme.
>
> 💡 **Version moderne** : Kafka 4.x propose le rebalance coopératif KIP-848
> (le message que vous voyez au démarrage de chaque console-consumer) —
> `--command-property group.protocol=consumer` pour l'essayer. Moins de
> stop-the-world : les partitions migrent progressivement au lieu de tout
> révoquer d'un coup.

## 5. Rejouer l'historique — reset des offsets

```bash
# arrêter les consumers du groupe d'abord !
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --group atelier05 \
  --reset-offsets --to-earliest --topic banking.transactions --execute
```

**Sortie attendue** : les `NEW-OFFSET` remis à 0 par partition.

> ⚠️ **Le groupe doit être inactif** pour un reset — sinon refus. En production,
> le reset est l'outil du replay : retraiter l'historique après un bug corrigé.
> Cas bancaire typique : le service de calcul de risque a eu un bug pendant
> 2 heures — on corrige, on reset, il reconsomme toutes les transactions.

Autres cibles de reset à connaître : `--to-latest`, `--shift-by -100`,
`--to-datetime 2025-01-01T00:00:00.000` (testez avec `--dry-run` d'abord !).

## 6. Créer un consumer.properties personnalisé

Le cœur du TP officiel. Créez sur la VM :

```bash
cat > ~/consumer.properties <<'EOF'
# ══ consumer.properties — atelier 05 ══════════════════════════════════
# Ce fichier sert DANS les conteneurs : listener interne (règle d'or atelier 01c)
bootstrap.servers=localhost:29092

# Identité du groupe — LA décision architecturale côté lecture :
# même group = partage de charge ; groupes distincts = copies indépendantes
group.id=atelier05

# Désérialiseurs
key.deserializer=org.apache.kafka.common.serialization.StringDeserializer
value.deserializer=org.apache.kafka.common.serialization.StringDeserializer

# D'où lire quand le groupe n'a AUCUN offset commis :
#   earliest = tout l'historique  |  latest = seulement le nouveau
# ⚠️ ne s'applique QU'au premier démarrage du groupe — pas à chaque consumer !
auto.offset.reset=earliest

# Commit automatique — pratique mais risqué (perte si crash avant traitement)
enable.auto.commit=true
auto.commit.interval.ms=5000

# Protocole de rebalance moderne (KIP-848, production-ready en Kafka 4.x) —
# rebalance coopératif incrémental : fini le stop-the-world, et fini le
# message de rappel au démarrage de chaque console-consumer
group.protocol=consumer
EOF

# copier dans le conteneur puis utiliser
docker cp ~/consumer.properties kafka1:/tmp/consumer.properties

docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --command-config /tmp/consumer.properties \
  --topic banking.transactions --max-messages 3
```

> 🎓 **Piège classique à retenir** : l'apprenant change `auto.offset.reset` en
> `earliest`, relance… et ne relit rien. Normal ! Le groupe a déjà des offsets
> commis — le reset ne s'applique qu'à un groupe **sans historique**. Solution :
> nouveau `group.id` ou `--reset-offsets`. Faites l'expérience vous-même.

## 7. Nettoyage

```bash
# Ctrl+C sur tous les consumers des terminaux A/B, puis :
rm ~/consumer.properties
```

> 📌 **On ne supprime pas le topic** — les transactions servent à l'atelier 06
> (consumer java) et au-delà. Les groupes `atelier05*` restent visibles dans
> Conduktor : observez-les sous l'onglet Consumers.

## ✅ Checklist de validation

- [ ] `--describe` lu et compris : CURRENT / LOG-END / **LAG**
- [ ] Rebalance observé : 1 consumer (3 partitions) → 2 consumers (2+1) → retour
- [ ] Je sais pourquoi un 4ᵉ consumer serait inutile sur 3 partitions
- [ ] Reset `--to-earliest` exécuté sur un groupe inactif
- [ ] Piège `auto.offset.reset` compris (premier démarrage du groupe uniquement)
- [ ] Lien fait entre `__consumer_offsets` sur disque (atelier 02) et les groupes
- [ ] Consumers arrêtés, topic conservé

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| tous les messages en `Partition:0` | topic en 1 partition — pas un hasard du hachage | describe → si PartitionCount: 1, delete + recreate en 3/3 |
| le 2ᵉ consumer ne reçoit rien dans le rebalance | normal **s’il n’y a qu’1 partition** ; anormal avec 3 | vérifier PartitionCount — la répartition 2+1 exige 3 partitions |
| reset refusé | le groupe a des membres actifs | Ctrl+C tous les consumers, attendre 10 s |
| le consumer ne relit rien en earliest | offsets déjà commis dans le groupe | nouveau group.id ou reset |
| `describe` montre des colonnes vides | groupe sans membre actif — **normal** | consumer-id n'apparaît que pour les vivants |
| messages lus dans le désordre | **c'est normal entre partitions** | l'ordre n'est garanti que DANS une partition |
| rebalance lent à se résoudre | session.timeout.ms (45 s défaut) | patience — ou `group.protocol=consumer` (KIP-848) |
| `does not support METADATA` | bootstrap sur le listener HOST | dans les conteneurs : `localhost:29092` — y compris dans le consumer.properties |
| timeout malgré le `--command-config` | bootstrap.servers du fichier incorrect | le fichier sert dans le conteneur : `localhost:29092`, pas 9092 — et `--bootstrap-server` reste requis en ligne de commande |
