# Atelier 05 — Consumer CLI, groupes de consommation et rééquilibrage

> ⏱️ 45 min · J2 matin — *« Consumer Kafka, groupes, créer un consumer.properties »*
> Objectif : comprendre le mécanisme le plus important de Kafka côté lecture —
> le consumer group — en le voyant se rééquilibrer sous vos yeux.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3
```

## 1. Préparer des données lisibles

```bash
for i in $(seq 1 30); do echo "CPT-00$((i % 3 + 1)):operation-$i"; done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

## 2. Un consumer seul — il mange toutes les partitions

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --group atelier05 --from-beginning --max-messages 10 \
  --formatter-property print.partition=true 2>/dev/null
```

**Sortie attendue** : des messages marqués `Partition:0`, `Partition:1` **et**
`Partition:2` — un consumer seul dans son groupe est assigné à **toutes** les
partitions.

## 3. Le cœur du sujet : kafka-consumer-groups.sh

```bash
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --group atelier05 --describe
```

**Sortie attendue** :

```
GROUP     TOPIC                 PARTITION  CURRENT-OFFSET  LOG-END-OFFSET  LAG  CONSUMER-ID  HOST  CLIENT-ID
atelier05 banking.transactions  0          10              10              0    -            -     -
atelier05 banking.transactions  1          10              10              0    -            -     -
atelier05 banking.transactions  2          10              10              0    -            -     -
```

| Colonne | Signification | En production |
|---------|---------------|---------------|
| `CURRENT-OFFSET` | où le groupe en est | avance à chaque commit |
| `LOG-END-OFFSET` | où le topic en est | avance à chaque production |
| **`LAG`** | le retard — end minus current | **LA métrique à monitorer** |

> 🎓 Le consumer précédent a terminé (max-messages) — c'est pourquoi aucun
> `CONSUMER-ID` n'est visible. Le groupe existe **indépendamment des consumers** :
> c'est une entité persistante, ses offsets vivent dans `__consumer_offsets`.

## 4. Le rééquilibrage en direct — l'expérience centrale

Ouvrez **deux terminaux**.

### Terminal A — premier membre du groupe

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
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

Autres cibles de reset à connaître : `--to-latest`, `--shift-by -100`,
`--to-datetime 2025-01-01T00:00:00.000` (testez avec `--dry-run` d'abord !).

## 6. Créer un consumer.properties personnalisé

```bash
cat > ~/consumer.properties <<'EOF'
# ══ consumer.properties — atelier 05 ══════════════════════════════════
bootstrap.servers=localhost:9092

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
EOF

docker cp ~/consumer.properties kafka:/tmp/consumer.properties

# utilisation
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --consumer.config /tmp/consumer.properties \
  --topic banking.transactions --max-messages 3 2>/dev/null
```

> 🎓 **Piège classique à retenir** : l'apprenant change `auto.offset.reset` en
> `earliest`, relance… et ne relit rien. Normal ! Le groupe a déjà des offsets
> commis — le reset ne s'applique qu'à un groupe **sans historique**. Solution :
> nouveau `group.id` ou `--reset-offsets`. Faites l'expérience vous-même.

## 7. Nettoyage

```bash
# Ctrl+C sur tous les consumers, puis :
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic banking.transactions 2>/dev/null || true
rm ~/consumer.properties
```

## ✅ Checklist de validation

- [ ] `--describe` lu et compris : CURRENT / LOG-END / **LAG**
- [ ] Rebalance observé : 1 consumer (3 partitions) → 2 consumers (2+1) → retour
- [ ] Je sais pourquoi un 4ᵉ consumer serait inutile sur 3 partitions
- [ ] Reset `--to-earliest` exécuté sur un groupe inactif
- [ ] Piège `auto.offset.reset` compris (premier démarrage du groupe uniquement)
- [ ] Consumers arrêtés, topic supprimé

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| reset refusé | le groupe a des membres actifs | Ctrl+C tous les consumers, attendre 10 s |
| le consumer ne relit rien en earliest | offsets déjà commis dans le groupe | nouveau group.id ou reset |
| `describe` montre des colonnes vides | groupe sans membre actif — **normal** | consumer-id n'apparaît que pour les vivants |
| messages lus dans le désordre | **c'est normal entre partitions** | l'ordre n'est garanti que DANS une partition |
| rebalance lent à se résoudre | session.timeout.ms (45 s défaut) | patience — ou réduire pour la formation |
