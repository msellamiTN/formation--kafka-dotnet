# LAB 1.3d — `consumer.properties` personnalisé & gestion des offsets

<!-- nav-sequence -->
> [⬅️ lab 1.3c — commit manuel](../lab-1.3c-consumer-manual-commit/README.md) · [🏠 index](../../../README.md) · [lab 2.1a — Avro ➡️](../../../day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/README.md)


> 🎯 **Programme M2i — Jour 2 matin** : *« Créer un fichier consumer.properties personnalisé »*,
> *« Utiliser l'API du consommateur pour gérer les décalages (offsets) »* et *« Optimiser les
> requêtes de récupération (fetch) »*.
>
> ⏱️ Durée : 30 minutes — cluster Docker du module-01 démarré.

## 1. Le fichier de configuration

Le fichier [`consumer.properties`](./consumer.properties) de ce lab est annoté paramètre par
paramètre — c'est le livrable principal du TP. Copiez-le dans le conteneur :

```bash
docker cp day-01-foundations/module-03-consumer/lab-1.3d-consumer-properties/consumer.properties kafka:/tmp/consumer.properties
```

## 2. Consommer avec vos paramètres

```bash
# La console consumer charge votre fichier — notez auto.offset.reset=earliest :
# vous relirez TOUT l'historique du topic, pas seulement les nouveaux messages
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic banking.transactions \
  --consumer.config /tmp/consumer.properties \
  --max-messages 5 --timeout-ms 5000
```

**Question 1** — refaites la même commande avec `latest` au lieu de `earliest`. Que change-t-il
et pourquoi ? Quel rapport avec les offsets **committés** ?

## 3. Observer les offsets — le cœur du TP

```bash
# L'état de votre groupe : quelle partition, quel offset, quel retard (LAG)
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --group tp-cli-consumer-group --describe
```

Sortie type :

```
TOPIC                  PARTITION  CURRENT-OFFSET  LOG-END-OFFSET  LAG
banking.transactions   0          42              42              0
banking.transactions   1          39              41              2     ← du retard !
```

| Colonne | Signification |
|---------|---------------|
| `CURRENT-OFFSET` | le prochain message que le groupe lira |
| `LOG-END-OFFSET` | la fin du journal (high watermark) |
| `LAG` | combien de messages de retard — **la métrique n°1 de supervision** |

### Manipuler les offsets à la main

```bash
# Le groupe doit être INACTIF (aucun consumer en cours) pour ces opérations — sinon erreur

# Rejouer tout le topic : remettre les offsets au début
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --group tp-cli-consumer-group \
  --topic banking.transactions \
  --reset-offsets --to-earliest --execute

# Avancer à la fin (skip) — utile après un incident de rejeu
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --group tp-cli-consumer-group \
  --topic banking.transactions \
  --reset-offsets --to-latest --execute

# Reculer de N messages (re-traitement ciblé)
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --group tp-cli-consumer-group \
  --topic banking.transactions \
  --reset-offsets --shift-by -10 --execute

# Dry-run d'abord ! Sans --execute, la commande montre ce qu'elle FERAIT
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --group tp-cli-consumer-group \
  --topic banking.transactions \
  --reset-offsets --to-earliest --dry-run
```

> ⚠️ **Règle d'or en production** : toujours `--dry-run` avant `--execute`. Un reset d'offsets
> mal ciblé = re-traitement massif, doublons métier, voire saturation du système cible.

## 4. Expérience : auto-commit vs commit manuel

```bash
# Produisez 3 messages puis consommez avec auto.commit activé
printf 'offset-test-1\noffset-test-2\noffset-test-3\n' | \
  docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic bhf-demo

docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic bhf-demo \
  --consumer.config /tmp/consumer.properties \
  --max-messages 3 --timeout-ms 8000 --from-beginning

# L'offset du groupe a-t-il avancé ?
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --group tp-cli-consumer-group --describe
```

**Question 2** — si le consumer crash *après* avoir traité mais *avant* le commit automatique
(intervalle 5 s), que se passe-t-il au redémarrage ? C'est le motif fondamental des systèmes
**at-least-once** — et la raison d'être du commit manuel du lab 1.3c.

## 5. Optimisation du fetch

`fetch.min.bytes` et `max.poll.records` règlent le compromis latence/débit — l'équivalent
consumer du batching producer (lab 1.2d) :

| Configuration | Effet | Use case |
|---------------|-------|----------|
| `fetch.min.bytes=1`, `max.poll.records=10` | Réponse immédiate, petits lots | Temps réel, fraude, alertes |
| `fetch.min.bytes=64K`, `max.poll.records=2000` | Gros lots, moins de requêtes | ETL batch, analytics, export |

**Question 3** — pourquoi `max.poll.interval.ms` devient-il critique quand `max.poll.records`
est grand ? (Indice : si le traitement du lot dépasse cet intervalle, le consumer est expulsé
du groupe et un rebalance se déclenche — le lot sera re-lu par un autre membre.)

## Exercices

1. Lancez deux console consumers avec le **même** `group.id` sur un topic à 3 partitions.
   Comment les partitions se répartissent-elles ? Et avec un troisième consumer ? Un quatrième ?
2. Utilisez `--reset-offsets --to-datetime` pour repositionner votre groupe à il y a exactement
   1 heure. Dans quel cas réel utiliseriez-vous cette option ?
3. Mesurez le LAG d'un consumer arrêté pendant que la production continue. Le LAG est-il une
   mesure de temps ou de volume ? Pourquoi cette distinction importe pour l'alerting ?

## Nettoyage

```bash
docker exec kafka rm -f /tmp/consumer.properties
```
