# Atelier 04 — Producer applicatif : python 🐍 / java ☕

> ⏱️ 1 h 30 · J1 après-midi — *« Développer un producer Kafka en python ou java »*
> Objectif : une API REST bancaire qui produit des transactions dans Kafka —
> dans **votre** langage, avec une bascule de piste **sans conflit de ports**.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 1
```

## 🚦 Choisissez votre piste — et notez votre port

| Piste | Port applicatif | Conteneur d'exécution |
|-------|----------------|----------------------|
| 🐍 python | **8001** | le conteneur `python` de la stack |
| ☕ java | **8080** | un conteneur maven éphémère |

> 📌 **Zéro conflit** : vous pouvez même faire les deux pistes en parallèle —
> les ports sont distincts. Les deux applications parlent au broker via
> `kafka:29092` (adresse **interne** docker — pas localhost !).

---

## 🐍 PISTE PYTHON — FastAPI + confluent-kafka

### P1. Copier l'application dans le conteneur python

```bash
cd ~/formation--kafka-dotnet
# l'application existe dans le repo — on la déploie dans le conteneur python
docker exec -u root python mkdir -p /app/atelier04
docker cp day-01-foundations/module-02-producer/lab-1.2a-producer-basic/python/app python:/app/atelier04/
docker exec python ls /app/atelier04/app/
```

**Sortie attendue** : `main.py` (+ les autres modules : `models.py`, `producer.py`…).

### P2. Installer les dépendances

```bash
docker exec python pip install --quiet \
  fastapi==0.115.6 uvicorn==0.32.1 confluent-kafka==2.8.0 pydantic==2.10.4
```

**Sortie attendue** : silence ou warnings de version — pas d'erreur rouge.

### P3. Lire le code avant de le lancer (5 min)

```bash
docker exec python cat /app/atelier04/app/producer.py 2>/dev/null | head -40 || \
  docker exec python ls /app/atelier04/app/
```

Retrouvez dans le code : la création du `Producer` confluent-kafka, le
`bootstrap.servers` lu depuis l'environnement, le `produce()` avec callback
`delivery_report`. **C'est le même contrat que le CLI de l'atelier 03** —
clés, acks, callbacks d'acquittement — en python.

### P4. Démarrer l'API

```bash
docker exec -d python sh -c \
  'cd /app/atelier04 && KAFKA_BOOTSTRAP_SERVERS=kafka:29092 uvicorn app.main:app --host 0.0.0.0 --port 8001'

sleep 5 && docker exec python curl -s http://localhost:8001/docs -o /dev/null -w '%{http_code}\n'
```

**Sortie attendue** : `200`

> ⚠️ Le port 8001 n'est pas publié par défaut sur l'hôte — l'application est
> joignable **depuis l'intérieur** ou ajoutez `-p 8001:8001` au service python
> du compose si vous voulez y accéder depuis la VM. Pour l'atelier, les tests
> se font avec `docker exec python curl` — simple et sans modification de stack.

### P5. Produire une transaction via l'API

```bash
docker exec python curl -s -X POST http://localhost:8001/api/transactions \
  -H 'Content-Type: application/json' \
  -d '{
    "fromAccount": "FR763000100012345",
    "toAccount": "FR763000100098765",
    "amount": 1500.00,
    "currency": "EUR",
    "type": "VIREMENT",
    "description": "Virement mensuel",
    "customerId": "CUST-001"
  }'
```

**Sortie attendue** : un JSON de confirmation avec un `transactionId` généré.

### P6. La preuve dans Kafka

```bash
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic banking.transactions \
  --from-beginning --max-messages 1 --timeout-ms 5000
```

**Attendu** : votre transaction en JSON. **Le code que vous avez lu est dans le
chemin de données** — pas une démo opaque.

---

## ☕ PISTE JAVA — Spring Boot + spring-kafka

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
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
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
> au broker par son nom docker `kafka:29092` — jamais `host.docker.internal`
> (qui n'existe pas nativement sur Linux).

### J2. Vérifier la santé

```bash
curl -s http://localhost:8080/api/v1/health
```

**Sortie attendue** : un JSON `{"status":"UP",…}`.

### J3. Produire une transaction

```bash
curl -s -X POST http://localhost:8080/api/v1/transactions \
  -H 'Content-Type: application/json' \
  -d '{
    "fromAccount": "FR763000100012345",
    "toAccount": "FR763000100098765",
    "amount": 2300.00,
    "currency": "EUR",
    "type": "VIREMENT",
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
langage — **comparez mentalement avec la version python**.

---

## 🔄 Basculer de piste sans douleur

```
python tourne sur 8001 (conteneur python)  ──┐
                                              ├── AUCUN conflit, jamais
java tourne sur 8080 (conteneur maven)     ──┘
```

Pour arrêter une piste proprement :

```bash
# java
docker stop atelier04-java && docker rm atelier04-java

# python — tuer le process uvicorn dans le conteneur
docker exec python pkill -f 'uvicorn app.main' 2>/dev/null || true
```

## 5. Ce que les deux pistes ont en commun — la synthèse

| Concept | python (confluent-kafka) | java (spring-kafka) |
|---------|--------------------------|---------------------|
| client | `Producer({...})` | `KafkaTemplate` |
| sérialisation | `StringSerializer` / JSON manuel | `JsonSerializer` configuré |
| acks | `'acks': 'all'` | `spring.kafka.producer.acks=all` |
| callback d'acquittement | `delivery_report` | `ListenableFuture`/completable |
| bootstrap interne | `kafka:29092` | `kafka:29092` |

> 🎓 **Le protocole est le même** — seul le SDK change. Un sysadmin Kafka ne
> sait pas (et n'a pas à savoir) dans quel langage vos producers sont écrits.

## 6. Nettoyage

```bash
docker stop atelier04-java 2>/dev/null; docker rm atelier04-java 2>/dev/null
docker exec python pkill -f 'uvicorn app.main' 2>/dev/null
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --delete --topic banking.transactions 2>/dev/null || true
```

## ✅ Checklist de validation

- [ ] Ma piste (python ou java) a produit une transaction visible dans Kafka
- [ ] J'ai lu le code producer et retrouvé les concepts du CLI (clé, acks, callback)
- [ ] Je comprends pourquoi le bootstrap est `kafka:29092` et pas `localhost:9092`
- [ ] (bonus) Les deux pistes ont tourné **en même temps** sans conflit de ports
- [ ] Conteneurs applicatifs arrêtés, topic supprimé

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| java : logs vides longtemps | premier build maven — téléchargement | patience, `docker logs -f atelier04-java` |
| java : `Connection to node -1` | mauvais bootstrap | `KAFKA_BOOTSTRAP_SERVERS=kafka:29092` — vérifiez l'env var |
| java : port 8080 occupé | un autre lab tourne | `docker ps` → arrêter l'ancien, ou changer le mapping `-p 8082:8080` |
| python : `ModuleNotFoundError` | pip install pas fait dans CE conteneur | refaire P2 — le conteneur python est recréé vierge à chaque stack reset |
| python : curl 000 | uvicorn pas démarré | `docker exec python ps aux \| grep uvicorn` — relancer P4 |
| la transaction n'arrive pas dans Kafka | vérifier les logs applicatifs | java : `docker logs atelier04-java` ; python : relancer uvicorn sans `-d` pour voir les erreurs |
