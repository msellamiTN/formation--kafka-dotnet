# Atelier 04 — Producer applicatif java ☕

> ⏱️ 1 h 30 · J1 après-midi — *« Développer un producer Kafka »* (piste java)
> Objectif : une API REST bancaire qui produit des transactions dans Kafka —
> dans **votre** langage, avec une bascule de piste **sans conflit de ports**.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3
```

## 🚦 Environnement d'exécution

| Élément | Valeur |
|---------|--------|
| Port applicatif | **8080** |
| Image | buildée depuis le Dockerfile du lab |
| Réseau | `bhf-kafka-network` — broker joint par `kafka1:29092` |

> 📌 L'application tourne **en conteneur sur le réseau du cluster** — comme en
> production. Jamais de localhost entre conteneurs.

## 1. Lancer le producer java — Spring Boot + spring-kafka

### J1. Démarrer l'application dans un conteneur maven

Pas besoin de maven sur la VM — tout se passe en docker :

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-02-producer/lab-1.2a-producer-basic/java

# 1. construire l'image — le Dockerfile multi-stage du lab fait TOUT :
#    étape maven (build du jar) puis étape JRE (runtime léger, pas de maven)
docker build -t atelier04-producer-java .

# 2. exécuter le conteneur sur le réseau du cluster
docker run -d --name atelier04-java \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka1:29092 \
  atelier04-producer-java
```

> 📌 **Lisez le `Dockerfile` du lab avant de builder** — c'est un modèle à
> réutiliser dans vos projets :
> - `FROM maven:… AS build` → compile le jar (les deps sont mises en cache
>   dans une couche docker : rebuild rapide si seul le code change)
> - `FROM eclipse-temurin:17-jre` → image finale **sans maven ni sources** —
>   légère et propre pour la production
> - `ENTRYPOINT ["java","-jar","/app/app.jar"]` — le jar repackagé, exactement
>   l'artefact que la certification exécute
>
> ⏳ Premier build : 3 à 8 minutes (téléchargement deps maven dans le build).
> Suivez le démarrage : `docker logs -f atelier04-java` — attendez `Started …Application`.
>
> ⚠️ **Pas de localhost ici** : le conteneur joint `bhf-kafka-network` et parle
> au broker par son nom docker `kafka1:29092` — jamais `host.docker.internal`
> (qui n'existe pas nativement sur Linux).

### J2. Vérifier la santé

```bash
curl -s http://localhost:8080/actuator/health
```

**Sortie attendue** : `{"status":"UP"}`.

> 💡 Un 404 en JSON est une **bonne** nouvelle : il vient de Spring Boot — l'app
> répond, c'est juste le chemin qui est faux. L'index complet des endpoints :
> `curl -s http://localhost:8080/` — l'API expose `/api/v1/transactions`
> (POST unitaire) et `/api/v1/transactions/batch` (POST batch).

### J3. Produire une transaction

```bash
curl -s -X POST http://localhost:8080/api/v1/transactions \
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

### J4. Lire le code producer (5 min)

```bash
cat src/main/java/com/data2ai/kafka/producer/basic/service/*.java | head -60
```

Retrouvez : le `KafkaTemplate<String, Transaction>`, la sérialisation JSON
configurée dans `KafkaConfig`, la clé de partitionnement. Même contrat, autre
langage — les mêmes concepts que le CLI de l'atelier 03, en java.

---

## 2. Les concepts producer à retenir — synthèse

| Concept | java (spring-kafka) |
|---------|---------------------|
| client | `KafkaTemplate` |
| sérialisation | `JsonSerializer` configuré dans KafkaConfig |
| acks | `spring.kafka.producer.acks=all` |
| callback d'acquittement | `CompletableFuture` du send |
| bootstrap interne | `kafka1:29092` |

> 🎓 **Le protocole est le même que le CLI de l'atelier 03** — seul le SDK change.
> Un sysadmin Kafka ne sait pas (et n'a pas à savoir) dans quel langage vos
> producers sont écrits : retrouvez dans le code les concepts clés/acks/callback
> que vous avez manipulés en CLI.

## 6. Nettoyage

```bash
docker stop atelier04-java 2>/dev/null; docker rm atelier04-java 2>/dev/null
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic banking.transactions 2>/dev/null || true
```

## ✅ Checklist de validation

- [ ] L'application java a produit une transaction visible dans Kafka
- [ ] J'ai lu le code producer et retrouvé les concepts du CLI (clé, acks, callback)
- [ ] Je comprends pourquoi le bootstrap est `kafka1:29092` et pas `localhost:9092`
- [ ] Conteneurs applicatifs arrêtés, topic supprimé

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| POST retourne 400 « Cannot deserialize TransactionType » | l'enum est en anglais métier | types valides : TRANSFER, WITHDRAWAL, DEPOSIT, PAYMENT, CARD_PAYMENT, INTERNATIONAL_TRANSFER, BILL_PAYMENT |
| java : logs vides longtemps | premier build maven — téléchargement | patience, `docker logs -f atelier04-java` |
| java : `Connection to node -1` | mauvais bootstrap | `KAFKA_BOOTSTRAP_SERVERS=kafka1:29092` — vérifiez l'env var |
| java : port 8080 occupé | un autre lab tourne | `docker ps` → arrêter l'ancien, ou changer le mapping `-p 8082:8080` |
| la transaction n'arrive pas dans Kafka | erreur applicative | `docker logs atelier04-java` — la cause y est toujours |
