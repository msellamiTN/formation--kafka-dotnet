# Atelier 04 — Producer applicatif java ☕

> ⏱️ 1 h 30 · J1 après-midi — *« Développer un producer Kafka »* (programme officiel)
> Objectif : une API REST bancaire Spring Boot qui produit des transactions dans
> le cluster — dans un conteneur sur le réseau docker, comme en production.

## Prérequis — cluster 3 nœuds en bonne santé

```bash
docker ps --filter name=kafka1 --format '{{.Names}} — {{.Status}}'   # healthy requis

docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3

# la vérification qui ne ment jamais (leçon de l'atelier 02) :
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions | grep PartitionCount
```

**Attendu** : `PartitionCount: 3  ReplicationFactor: 3`.

## 🚦 Environnement d'exécution

| Élément | Valeur |
|---------|--------|
| Port applicatif | **8080** |
| Image | buildée depuis le Dockerfile multi-stage du lab |
| Réseau | `bhf-kafka-network` — broker joint par `kafka1:29092` |
| Lab source | `day-01-foundations/module-02-producer/lab-1.2a-producer-basic/java` |

```mermaid
flowchart LR
    subgraph APP["atelier04-java (conteneur)"]
        EP["POST /api/v1/transactions<br/>POST /api/v1/transactions/batch"]
        KT["KafkaTemplate<br/>spring-kafka"]
        EP --> KT
    end
    KT -->|KAFKA_BOOTSTRAP_SERVERS<br/>kafka1:29092| K1
    subgraph CLUSTER["cluster"]
        K1[kafka1] --- K2[kafka2] --- K3[kafka3]
    end
    K1 --> T[("banking.transactions<br/>3 partitions / RF 3")]
```

## 1. Lancer le producer java

### J1. Build et run — tout en docker

Pas besoin de maven sur la VM — le Dockerfile multi-stage fait tout :

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-02-producer/lab-1.2a-producer-basic/java

# 1. construire l'image (étape maven = build du jar, étape JRE = runtime léger)
docker build -t atelier04-producer-java .

# 2. exécuter sur le réseau du cluster
docker run -d --name atelier04-java \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka1:29092 \
  atelier04-producer-java
```

> 📌 **Lisez le `Dockerfile` du lab avant de builder** — c'est un modèle à
> réutiliser : `FROM maven:… AS build` compile le jar (deps en cache docker,
> rebuild rapide si seul le code change), `FROM eclipse-temurin:17-jre` produit
> une image finale **sans maven ni sources**, et
> `ENTRYPOINT ["java","-jar","/app/app.jar"]` lance le jar repackagé.
>
> ⏳ Premier build : 3 à 8 minutes. Suivez : `docker logs -f atelier04-java` —
> attendez `Started ProducerBasicApplication`.
>
> ⚠️ **Pas de localhost entre conteneurs** : le broker est joint par son nom
> docker `kafka1:29092` — jamais `host.docker.internal` (inexistant sur Linux).

### J2. Vérifier la santé — avec le réflexe `-w`

```bash
curl -s -w "\n→ code=%{http_code} temps=%{time_total}s\n" http://localhost:8080/actuator/health
```

**Sortie attendue** : `{"status":"UP"}` puis `→ code=200`.

> 💡 **Diagnostic aveugle = `curl -s` nu** : une connexion refusée affiche… rien.
> Ajoutez toujours `-w` ou `-v`. Et un 404 en JSON est une **bonne** nouvelle :
> il vient de Spring Boot — l'app répond, c'est le chemin qui est faux.
> L'index des endpoints : `curl -s http://localhost:8080/`

### J3. Produire une transaction

```bash
curl -s -w "\n→ code=%{http_code}\n" -X POST http://localhost:8080/api/v1/transactions \
  -H 'Content-Type: application/json' \
  -d '{
    "fromAccount": "FR763000100012345",
    "toAccount": "FR763000100098765",
    "amount": 2300.00,
    "currency": "EUR",
    "type": "TRANSFER",
    "description": "Loyer",
    "customerId": "CUST-002"
  }'
```

**Sortie attendue** — la réponse riche en métadonnées Kafka :

```json
{"status":"PRODUCED","topic":"banking.transactions","partition":0,"offset":0,"timestamp":"…"}
→ code=200
```

> ⚠️ **`type` est un enum en anglais métier** : `TRANSFER`, `WITHDRAWAL`,
> `DEPOSIT`, `PAYMENT`, `CARD_PAYMENT`, `INTERNATIONAL_TRANSFER`, `BILL_PAYMENT`.
> `VIREMENT` n'existe pas → 400 `Cannot deserialize TransactionType`.
>
> 🎓 **Lisez `partition` et `offset`** : le service retourne les métadonnées
> d'acquittement du broker — la preuve d'écriture réelle, pas un accusé applicatif.
> `acks=all` signifie que les 3 replicas ont confirmé avant cette réponse.

### J4. Produire un batch — l'autre endpoint

```bash
curl -s -w "\n→ code=%{http_code}\n" -X POST http://localhost:8080/api/v1/transactions/batch \
  -H 'Content-Type: application/json' \
  -d '[
    {"fromAccount":"FR763000100012345","toAccount":"FR763000100011111","amount":45.90,"currency":"EUR","type":"CARD_PAYMENT","description":"Courses","customerId":"CUST-002"},
    {"fromAccount":"FR763000100012345","toAccount":"FR763000100022222","amount":800.00,"currency":"EUR","type":"BILL_PAYMENT","description":"Électricité","customerId":"CUST-002"},
    {"fromAccount":"FR763000100033333","toAccount":"FR763000100012345","amount":3200.00,"currency":"EUR","type":"DEPOSIT","description":"Salaire","customerId":"CUST-007"}
  ]'
```

**Attendu** : `{"status":"PRODUCED","count":3}` — trois sends parallèles,
`CompletableFuture.allOf` n'attend que le plus lent.

## 2. La vérification croisée — le moment fort

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 4 \
  --formatter-property print.key=true --formatter-property key.separator=" → "
```

**Sortie attendue** :

```
5166d000-… → {"transactionId":"5166d000-…","fromAccount":"FR76…","type":"TRANSFER",…,"riskScore":0,"status":"PENDING"}
```

### Deux observations à faire verbaliser

1. **Clé = transactionId** — comparez la clé à gauche de la flèche avec le
   `transactionId` dans le payload : identiques. Le code utilise
   `tx.getTransactionId()` comme clé (lab 1.2A). La variante 1.2B utilise
   `customerId` — pour **garantir l'ordre par client**, la leçon de l'atelier 03.
   Ici la clé est un UUID aléatoire → distribution uniforme, ordre perdu.
2. **Le message stocké ≠ ce que vous avez POSTé** — l'app a enrichi :
   `transactionId` (UUID généré), `timestamp` serveur, `riskScore: 0`,
   `status: "PENDING"`. Le producer est une frontière de confiance, pas un tuyau.
   Ce `PENDING` n'attend qu'un consumer pour évoluer — transition vers l'atelier 06.

## 3. Lire le code producer (10 min)

```bash
cat src/main/java/com/data2ai/kafka/producer/basic/service/*.java | head -60
cat src/main/java/com/data2ai/kafka/producer/basic/config/*.java
```

Retrouvez-y les concepts du CLI (atelier 03), traduits en java :

| Concept CLI | java (spring-kafka) |
|-------------|---------------------|
| `--command-property acks=all` | `ProducerConfig.ACKS_CONFIG` dans `KafkaProducerConfig` |
| `--reader-property parse.key=true` + clé avant `:` | `kafkaTemplate.send(topic, key, payload)` — key explicite |
| StringSerializer (défaut CLI) | `StringSerializer` pour clé **et** valeur — la sérialisation JSON est faite **à la main** par `ObjectMapper` dans le service |
| callback d'acquittement | `CompletableFuture<Map>` — `.thenApply(this::toResponse)` |
| bootstrap interne | `spring.kafka.bootstrap-servers=${KAFKA_BOOTSTRAP_SERVERS:…}` |

> 🎓 `KafkaTemplate<String, String>` — pas de magie de sérialisation ici : le
> service contrôle exactement ce qui part sur le fil. Le protocole est le même
> que le CLI — un sysadmin Kafka ne sait pas dans quel langage vos producers
> sont écrits, et n'a pas à le savoir.

## 4. Nettoyage

```bash
docker stop atelier04-java 2>/dev/null; docker rm atelier04-java 2>/dev/null
```

> 📌 **On ne supprime PAS le topic** : les messages serviront aux ateliers
> consumer (05/06) — c'est plus réaliste de consommer de vraies transactions
> d'API que des fixtures. Le port 8080 est libéré pour les prochains labs.

## ✅ Checklist de validation

- [ ] Application buildée en docker, `Started` visible dans les logs, health UP
- [ ] Transaction unitaire produite — `partition`/`offset` lus dans la réponse
- [ ] Batch de 3 produit, `count:3` retourné
- [ ] Clé = transactionId vérifiée visuellement côté consumer
- [ ] Enrichissement constaté : transactionId/timestamp/riskScore/status ajoutés par l'app
- [ ] Concepts CLI ↔ java retrouvés dans le code (acks, clé, callback)
- [ ] Conteneur arrêté, topic conservé pour les ateliers consumer

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| curl ne répond rien du tout | `curl -s` avale les erreurs de connexion | toujours `-w "code=%{http_code}"` — `code=000` = port non publié ou conteneur mort |
| POST retourne 400 « Cannot deserialize TransactionType » | l'enum est en anglais métier | types valides : TRANSFER, WITHDRAWAL, DEPOSIT, PAYMENT, CARD_PAYMENT, INTERNATIONAL_TRANSFER, BILL_PAYMENT |
| POST pend indéfiniment | l'app ne joint pas Kafka — le send n'acquitte jamais | `docker logs atelier04-java` → `Connection to node -1` = bootstrap ou réseau incorrect |
| `Connection to node -1` dans les logs | mauvais bootstrap | `KAFKA_BOOTSTRAP_SERVERS=kafka1:29092` + conteneur sur `bhf-kafka-network` |
| port 8080 occupé | un autre lab tourne | `docker ps` → arrêter l'ancien, ou `-p 8082:8080` |
| logs vides longtemps au build | premier pull maven | patience — les deps sont cachées en couche docker pour les rebuilds |
