# LAB 1.2d — `producer.properties` personnalisé & console producer

<!-- nav-sequence -->
> [⬅️ lab 1.2c — erreurs & DLQ](../lab-1.2c-producer-error-handling/README.md) · [🏠 index](../../../README.md) · [lab 1.3a — consumer basique ➡️](../../module-03-consumer/lab-1.3a-consumer-basic/README.md)


> 🎯 **Programme M2i — Jour 1 après-midi** : *« Créer un fichier producer.properties personnalisé »*
> et *« Utilisation du batching »*.
> Objectif : manipuler l'API producer **sans framework** — la console Kafka lit vos paramètres
> exactement comme une application Java le ferait.
>
> ⏱️ Durée : 25 minutes — cluster Docker du module-01 démarré.

## 1. Le fichier de configuration

Le fichier [`producer.properties`](./producer.properties) de ce lab est annoté paramètre par
paramètre. Lisez-le avant de continuer — c'est le livrable principal du TP.

Copiez-le dans le conteneur Kafka pour l'utiliser avec les outils console :

```bash
# Depuis la racine du repo
docker cp day-01-foundations/module-02-producer/lab-1.2d-producer-properties/producer.properties kafka:/tmp/producer.properties
```

## 2. Produire avec vos paramètres

```bash
# La console producer charge votre fichier de configuration
printf 'hello-1\nhello-2\nhello-3\n' | \
  docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 \
  --topic banking.transactions \
  --producer.config /tmp/producer.properties
```

**Vérifiez que vos paramètres sont bien pris en compte** — la console affiche les warnings sur
les configurations inconnues ou héritées. Toute coquille dans le fichier est silencieusement
ignorée : c'est un piège classique.

## 3. Expérience guidée : l'effet du batching

Le batching est invisible — sauf si on sait où regarder. Les métriques JMX du producer mesurent
`batch-size-avg`, mais en TP le plus parlant est la comparaison de débit :

```bash
# Test A — latence minimale : linger.ms=0, envoi message par message
docker exec kafka sh -c 'printf "linger.ms=0\ncompression.type=none\n" > /tmp/p-fast.conf'
time (seq 1 5000 | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic bhf-demo \
  --producer.config /tmp/p-fast.conf 2>/dev/null)

# Test B — batching agressif : linger 100 ms + compression lz4
docker exec kafka sh -c 'printf "linger.ms=100\ncompression.type=lz4\nbatch.size=65536\n" > /tmp/p-batch.conf'
time (seq 1 5000 | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic bhf-demo \
  --producer.config /tmp/p-batch.conf 2>/dev/null)
```

**Question 1** — lequel termine le plus vite ? Pourquoi ?
**Question 2** — quel est le coût du batching agressif pour un use case temps réel (fraude bancaire) ?
Où placeriez-vous le curseur `linger.ms` dans ce cas ?

## 4. Expérience guidée : `acks` et la durabilité

```bash
# acks=0 : la console n'attend rien — mesurez la différence de ressenti
docker exec kafka sh -c 'printf "acks=0\n" > /tmp/p-acks0.conf'
seq 1 5000 | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic bhf-demo \
  --producer.config /tmp/p-acks0.conf 2>/dev/null
```

**Question 3** — avec `acks=0`, le producer peut-il savoir qu'un message est perdu ?
Reliez au schéma du chemin d'écriture du module-01 : à quel moment la donnée est-elle réellement
« safe » (fsync n'est même pas nécessaire — pourquoi ?).

## 5. Le même fichier dans une application Java

Le point clé du programme : **le fichier properties n'est pas une affaire de console** —
c'est exactement le format que charge `new KafkaProducer<>(props)` :

```java
Properties props = new Properties();
try (InputStream in = new FileInputStream("producer.properties")) {
    props.load(in);   // ← le même fichier que ce TP
}
KafkaProducer<String, String> producer = new KafkaProducer<>(props);
```

Vos apps Spring des autres labs configurent les mêmes paramètres via `application.yml` —
mêmes noms, mêmes effets, autre syntaxe. La preuve : comparez
`spring.kafka.producer.acks=all` avec `acks=all` ici.

## Exercices

1. Réglez `max.in.flight.requests.per.connection` et lisez sa relation avec `enable.idempotence`
   (pourquoi l'idempotence exige ≤ 5 ? que se passe-t-il sinon ?)
2. Provoquez volontairement un `batch.size` trop petit pour un gros message (> 16 Ko). Observez
   l'erreur exacte — où est-elle levée ?
3. Modifiez `compression.type` en `zstd` puis `gzip` et comparez la taille des segments sur disque
   (retour au TP rétention du module-01 pour la commande `ls`).

## Nettoyage

```bash
docker exec kafka rm -f /tmp/producer.properties /tmp/p-fast.conf /tmp/p-batch.conf /tmp/p-acks0.conf
```
