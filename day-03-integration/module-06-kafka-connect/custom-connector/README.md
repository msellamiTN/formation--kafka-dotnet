# TP — Développer un connecteur simple en Java

> 🎯 **Programme M2i — Jour 2 après-midi** : *« Développement d'un connecteur simple »*.
> Vous allez écrire, packager et déployer un **SourceConnector custom** qui génère des
> transactions bancaires factices — puis comprendre exactement ce que Kafka Connect
> vous apporte par rapport à un producer écrit à la main.
>
> ⏱️ Durée : 1h — stack module-06 démarrée (`docker compose -f docker-compose.module.yml up -d`).

## 1. L'anatomie d'un connecteur

```
┌─────────────────────────────────────────────────────────┐
│  Connect Worker (JVM — mode distribué dans notre stack) │
│                                                         │
│  ┌──────────────────────┐      ┌────────────────────┐   │
│  │ Connector            │─────▶│ Task(s)            │   │
│  │ (orchestration)      │      │ (le vrai travail)  │   │
│  │ • taskClass()        │      │ • poll() en boucle │   │
│  │ • taskConfigs(n)     │      │ • 1 par partition  │   │
│  │ • config()           │      │   de travail       │   │
│  └──────────────────────┘      └────────────────────┘   │
│           │                            │                │
│           ▼                            ▼                │
│     Converters  ──▶  JSON/Avro  ──▶  Kafka topics       │
└─────────────────────────────────────────────────────────┘
```

**Le point clé** : le connecteur ne produit jamais de données — il *répartit* le travail.
Seules les **tasks** appellent `poll()` et émettent des `SourceRecord`.

## 2. Écrire le code — étude du squelette fourni

Le squelette complet est dans `src/main/java/com/data2ai/kafka/connect/` — **lisez-le avant de
continuer** :

| Fichier | Rôle | À observer |
|---------|------|------------|
| `BankingTransactionSourceConnector.java` | orchestration | `taskConfigs()` retourne toujours **1 task** — pourquoi ? (une source sans état n'est pas partitionnable) |
| `BankingTransactionSourceTask.java` | génération | `poll()` non-bloquant, pacing par `interval.ms`, valeur = `Map` Java schemaless |
| `pom.xml` | build | `connect-api` en scope **`provided`** — jamais dans le jar final |

**Question 1** — pourquoi `connect-api` doit-il être en `provided` ? Que se passerait-il si le jar
embarquait sa propre copie ? (Indice : même classe chargée par deux classloaders différents =
`ClassCastException` au démarrage du plugin.)

## 3. Builder le plugin

```bash
cd day-03-integration/module-06-kafka-connect/custom-connector
mvn clean package
# → target/banking-transaction-source-connector-1.0.0.jar
```

## 4. Déployer dans le worker distribué

Le worker de la stack (`debezium/connect`) charge ses plugins depuis `/kafka/connect/<plugin>/` —
**un sous-répertoire par connecteur** :

```bash
# Copier le jar dans son propre répertoire de plugin
docker exec kafka-connect mkdir -p /kafka/connect/banking-source
docker cp target/banking-transaction-source-connector-1.0.0.jar \
  kafka-connect:/kafka/connect/banking-source/

# Redémarrer le worker pour qu'il scanne le plugin path
docker restart kafka-connect && sleep 15

# Vérifier que le connecteur est découvert
curl -s http://localhost:8083/connector-plugins | python -m json.tool | grep -i banking
# → "class": "com.data2ai.kafka.connect.BankingTransactionSourceConnector"
```

> 💡 En production on ne copie pas dans un conteneur en cours — on construit une image dérivée
> (`FROM debezium/connect` + `COPY`) ou on monte un volume. C'est ce que fait le compose du module
> pour Debezium ; à vous de l'étendre (exercice 3).

## 5. Enregistrer et observer le connecteur

```bash
# En mode DISTRIBUÉ, tout passe par l'API REST — aucun fichier properties de connecteur
curl -X POST http://localhost:8083/connectors \
  -H "Content-Type: application/json" \
  -d '{
    "name": "banking-transactions-source",
    "config": {
      "connector.class": "com.data2ai.kafka.connect.BankingTransactionSourceConnector",
      "tasks.max": "1",
      "topic": "connect.transactions",
      "interval.ms": "2000",
      "key.converter": "org.apache.kafka.connect.storage.StringConverter",
      "value.converter": "org.apache.kafka.connect.json.JsonConverter",
      "value.converter.schemas.enable": "false"
    }
  }'

# Statut du connecteur et de sa task
curl -s http://localhost:8083/connectors/banking-transactions-source/status | python -m json.tool

# Les transactions arrivent — une toutes les 2 secondes
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic connect.transactions \
  --from-beginning --max-messages 3 --timeout-ms 8000
```

**Question 2** — dans la config REST, où sont passés `topic` et `interval.ms` ? Ce ne sont pas des
propriétés standard de Connect : relisez `config()` dans le connecteur — c'est le `ConfigDef` qui
les déclare et les valide (essayez `interval.ms=50` : la validation `Range.atLeast(100)` rejette).

## 6. Ce que Connect vous a offert gratuitement

Comparez avec un producer Java écrit à la main (comme les labs du jour 1) :

| Fonctionnalité | Producer maison | Connect |
|----------------|-----------------|---------|
| API de supervision | à écrire | ✅ REST intégrée (`/status`, `/pause`, `/restart`) |
| Reprise après crash | à gérer | ✅ offsets persistés dans `connect-offsets` |
| Passage à l'échelle | re-déploiement | ✅ `tasks.max` + workers ajoutés à chaud |
| Sérialisation | codée en dur | ✅ converters interchangeables (JSON ↔ Avro sans toucher au code) |
| Configuration centralisée | fichiers locaux | ✅ topic `connect-configs`, partagée par le cluster |

## Exercices

1. **Stateful** : ajoutez un compteur `sequence` à chaque transaction, persisté via le
   `SourceTaskContext.offsetStorageReader()` — la task doit reprendre au bon numéro après un
   `docker restart kafka-connect`. (C'est exactement le mécanisme de reprise des connecteurs CDC.)
2. **Sink** : écrivez le `SinkConnector` symétrique qui archive chaque transaction dans un fichier
   local du worker. Quelles méthodes remplace `poll()` côté sink ?
3. **Propre** : ajoutez au `docker-compose.module.yml` un volume montant votre jar dans le plugin
   path, au lieu du `docker cp` manuel.
4. **Résilience** : pendant que le connecteur tourne, faites `docker stop kafka` puis redémarrez-le
   30 s plus tard. Observez les erreurs de la task, sa reprise automatique — combien de
   transactions sont perdues ? (Réponse : aucune — il n'y a pas de source externe à rater,
   mais réfléchissez au cas d'un vrai CDC.)

## Nettoyage

```bash
curl -X DELETE http://localhost:8083/connectors/banking-transactions-source
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --delete --topic connect.transactions 2>/dev/null
```
