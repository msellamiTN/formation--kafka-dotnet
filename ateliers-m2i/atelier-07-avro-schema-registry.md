# Atelier 07 — Avro & Schema Registry

> ⏱️ 1 h 30 · J2 matin — *« Formats JSON vs Avro, Schema Registry, compatibilité »*
> Objectif : comprendre le contrat de données — pourquoi JSON ne suffit pas en
> production, comment le registry gouverne l'évolution des schémas.
> **Piste de cet atelier : java ☕** (spring-kafka + serializers Avro custom câblés).

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'          # healthy
curl -s http://localhost:8081/apis/ccompat/v7/subjects        # attendu : [] ou liste
```

> 📌 Le registry est **Apicurio** en mode compatible Confluent — l'API est sous
> `/apis/ccompat/v7`. Toutes les URLs de cet atelier incluent ce préfixe.

## 1. Le problème en une démonstration — JSON n'a pas de contrat

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 1 --replication-factor 3

# un producer écrit du JSON sain
echo '{"transactionId":"TX-1","amount":100.0,"currency":"EUR"}' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions

# …et RIEN ne l'empêche d'écrire n'importe quoi ensuite :
echo '{"montant":"cent euros","devise":"EUR"}' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions

echo 'ceci-nest-meme-pas-du-json' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions
```

**Tout est accepté.** Kafka transporte des octets — le contrat est une convention.
Le Schema Registry transforme cette convention implicite en **contrat vérifié à
l'écriture**.

## 2. Enregistrer un schéma — l'API du registry

```bash
curl -s -X POST http://localhost:8081/apis/ccompat/v7/subjects/banking.transactions-value/versions \
  -H 'Content-Type: application/vnd.schemaregistry.v1+json' \
  -d '{
    "schema": "{\"type\":\"record\",\"name\":\"Transaction\",\"namespace\":\"com.data2ai.banking\",\"fields\":[{\"name\":\"transactionId\",\"type\":\"string\"},{\"name\":\"amount\",\"type\":\"double\"},{\"name\":\"currency\",\"type\":\"string\"},{\"name\":\"timestamp\",\"type\":\"long\"}]}"
  }'
```

**Sortie attendue** : `{"id":N}` — l'**id est global** et incrémental ; sur un registry où une application a déjà auto-enregistré son schéma, le vôtre reçoit l'id suivant (ex. `{"id":2}`). Ce n'est pas une erreur — c'est la preuve que l'id est une référence globale, pas un numéro de version.

```bash
# relire les versions du sujet
curl -s http://localhost:8081/apis/ccompat/v7/subjects/banking.transactions-value/versions
# attendu : [1]

# relire le schéma par id — utilisez l'id RÉELLEMENT retourné ci-dessus
curl -s http://localhost:8081/apis/ccompat/v7/schemas/ids/2
```

> 🎓 **Vocabulaire** : `subject` = le canal de versioning (convention :
> `<topic>-value`). Chaque évolution crée une **version** nouvelle ; l'**id** est
> global et c'est lui qui voyage dans chaque message.

```mermaid
sequenceDiagram
    participant P as Producer Avro
    participant R as Schema Registry
    participant K as Topic Kafka
    participant C as Consumer
    P->>R: schéma connu ? (register / lookup)
    R-->>P: schema_id = 2
    P->>K: [0x00 | id=2 | payload Avro binaire]
    K-->>C: livraison du message
    C->>R: GET /schemas/ids/2 (1re fois, puis cache)
    R-->>C: schéma complet
    Note over C: désérialise le binaire<br/>avec le contrat téléchargé
```

## 3. Le wire format — ce qui circule vraiment dans Kafka

```
┌──────────────┬──────────────────────┬─────────────────────────┐
│ magic byte   │ schema id — 4 octets │ payload Avro binaire    │
│    0x00      │   big-endian         │ (sans le schéma !)      │
└──────────────┴──────────────────────┴─────────────────────────┘
```

Le message ne contient **pas** le schéma — juste son id. Le consumer télécharge
le schéma une fois, le cache, et désérialise. C'est pourquoi Avro est si compact.

## 4. Produire et consommer en Avro — l'application java ☕

Le lab du repo embarque des **serializers Avro écrits pour la formation** —
vous allez les lire puis les voir fonctionner.

### J1. Démarrer l'application dans un conteneur maven

```bash
cd ~/formation--kafka-dotnet/day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/java

docker build -t atelier07-serialization-java .

docker run -d --name atelier07-java \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka1:29092 \
  -e SCHEMA_REGISTRY_URL=http://schema-registry:8081 \
  atelier07-serialization-java
```

> 📌 Même pattern `docker build` + `docker run` — le lab embarque son Dockerfile
> multi-stage. Notez l'URL du registry **sans préfixe** : le code de
> l'application ajoute lui-même `/apis/ccompat/v7` si absent (retrouvez ce
> correctif dans `AvroSerializationService.java` — un marqueur de robustesse
> face aux configurations réelles).
>
> ⏳ `docker logs -f atelier07-java` — attendez `Started EBankingSerializationApplication`.

### J2. Vérifier la santé et le schéma exposé

```bash
curl -s http://localhost:8080/actuator/health
curl -s http://localhost:8080/api/v1/transactions/avro/schema | python3 -m json.tool
```

**Sortie attendue** : health `UP`, et la réponse du schema endpoint — structure `{"schema": {...}, "subject": "banking.transactions.avro-value"}`. Deux détails à faire remarquer aux apprenants dans le schéma retourné :

- le champ `type` est sérialisé en **`int`** — l'enum java devient un ordinal Avro (la API JSON accepte `"TRANSFER"`, le binaire stocke sa position) ;
- le sujet de l'application est `banking.transactions.avro-value` : l'app écrit dans un **topic dédié** `banking.transactions.avro`, distinct du topic JSON des ateliers précédents. Les deux sujets cohabiteront dans le registry — le vôtre, enregistré à la main en section 2, et le sien, auto-enregistré au démarrage.

### J3. Lire le serializer avant de l'utiliser (10 min)

```bash
cat src/main/java/com/data2ai/kafka/serializer/TransactionSerializer.java
```

Retrouvez les points clés de l'implémentation câblée dans le lab :

```java
public byte[] serialize(String topic, Headers headers, Transaction data) {
    // ⚠️ la signature à 2 args ne peut PAS attacher de headers —
    // celle-ci (3 args) est la bonne : schema-version voyage DANS le record
    headers.add("schema-version", "1.0".getBytes(StandardCharsets.UTF_8));
    …
}
```

- validation métier **avant** sérialisation (champs requis, amount > 0)
- header `schema-version` attaché au record — la versioning visible
- le pendant `TransactionDeserializer` lit ce header pour choisir le schéma

### J4. Produire une transaction Avro

```bash
curl -s -X POST http://localhost:8080/api/v1/transactions/avro \
  -H 'Content-Type: application/json' \
  -d '{
    "fromAccount": "FR763000100012345",
    "toAccount": "FR763000100098765",
    "amount": 1500.00,
    "currency": "EUR",
    "type": "TRANSFER",
    "description": "Virement Avro",
    "customerId": "CUST-001"
  }'
```

**Sortie réelle** (validée en session) :

```json
{"partition":0,"offset":0,"subject":"banking.transactions.avro-value",
 "topic":"banking.transactions.avro","message":"Avro transaction produced",
 "transactionId":"4b705100-…"}
```

L'API répond la partition, l'offset **et le sujet registry** utilisé — relisez-le :

```bash
curl -s http://localhost:8081/apis/ccompat/v7/subjects
```

**Attendu** : `banking.transactions.avro-value` figure dans la liste, aux côtés de
votre sujet manuel `banking.transactions-value`. Le mode `auto.register` — pratique
en dev, **interdit en production**.

### J5. Le roundtrip — preuve complète avec headers

```bash
curl -s -X POST http://localhost:8080/api/v1/transactions/avro/roundtrip \
  -H 'Content-Type: application/json' \
  -d '{"fromAccount":"FR763000100012345","toAccount":"FR763000100098765","amount":250.00,"currency":"EUR","type":"TRANSFER","description":"Roundtrip","customerId":"CUST-001"}'
```

**Sortie attendue** : le détail de l'aller-retour sérialisation → désérialisation,
avec comparaison de tailles JSON/Avro — typiquement Avro **3 à 10× plus compact**,
car les noms de champs ne sont pas répétés dans chaque message.

### J6. Inspecter les headers dans Kafka — la preuve tangible

⚠️ **Le bon topic compte** : le serializer à headers (`schema-version`,
`content-type`) est câblé sur le chemin **JSON** (`POST /api/v1/transactions` →
`banking.transactions`). Le chemin Avro (`AvroSerializationService`) envoie un
`ProducerRecord` nu — pas de headers custom : sur `.avro` vous lirez
`NO_HEADERS`, et c'est *correct*.

```bash
# produire d'abord un message JSON — le serializer ajoute ses headers
curl -s -X POST http://localhost:8080/api/v1/transactions \
  -H 'Content-Type: application/json' \
  -d '{"fromAccount":"FR763000100012345","toAccount":"FR763000100098765","amount":250.00,"currency":"EUR","type":"TRANSFER","description":"Headers demo","customerId":"CUST-001"}'

# puis lire les headers — sur banking.transactions (JSON), pas .avro
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 1 --timeout-ms 5000 \
  --formatter-property print.headers=true | tail -2
```

**Attendu** : `schema-version:1.0,content-type:application/json` — **votre
serializer custom est dans le chemin de données**, ce n'est pas de la théorie.

> 🎓 **Deux stratégies de versioning côte à côte** : le chemin JSON transporte la
> version du schéma dans un **header** ; le chemin Avro la transporte dans le
> **payload** (magic byte + schema id, §3). Même but, deux emplacements — c'est
> pourquoi `.avro` affiche `NO_HEADERS` sans que rien ne soit cassé.

## 5. L'évolution de schéma — le cœur du sujet

> 📌 Les exercices de cette section manipulent **votre sujet manuel** `banking.transactions-value` — pas celui de l'application (`banking.transactions.avro-value`). En production, évoluer le schéma applicatif demande de redeployer les producers/consumers concernés ; ici on entraîne le geste sur un sujet de test, c'est plus sûr.

### 5.1 Une évolution compatible (ajout de champ AVEC défaut)

```bash
curl -s -X POST http://localhost:8081/apis/ccompat/v7/subjects/banking.transactions-value/versions \
  -H 'Content-Type: application/vnd.schemaregistry.v1+json' \
  -d '{
    "schema": "{\"type\":\"record\",\"name\":\"Transaction\",\"namespace\":\"com.data2ai.banking\",\"fields\":[{\"name\":\"transactionId\",\"type\":\"string\"},{\"name\":\"amount\",\"type\":\"double\"},{\"name\":\"currency\",\"type\":\"string\"},{\"name\":\"timestamp\",\"type\":\"long\"},{\"name\":\"channel\",\"type\":[\"null\",\"string\"],\"default\":null}]}"
  }'
```

**Sortie attendue** : nouvelle version acceptée — le champ `channel` a un
**défaut** (`null`) : les vieux messages restent lisibles → **BACKWARD compatible**.

### 5.2 Une évolution incompatible (suppression de champs)

```bash
curl -s -X POST "http://localhost:8081/apis/ccompat/v7/compatibility/subjects/banking.transactions-value/versions/latest" \
  -H 'Content-Type: application/vnd.schemaregistry.v1+json' \
  -d '{
    "schema": "{\"type\":\"record\",\"name\":\"Transaction\",\"namespace\":\"com.data2ai.banking\",\"fields\":[{\"name\":\"transactionId\",\"type\":\"string\"},{\"name\":\"amount\",\"type\":\"double\"}]}"
  }'
```

**Sortie attendue** : `{"is_compatible":false}` — supprimer `currency` et
`timestamp` casse les consumers existants, le registry **le sait et le dit**.

> 🎓 **Le registry est un gardien, pas une paperasse** : en production, mode
> strict — le CI/CD teste la compatibilité AVANT déploiement, `auto.register`
> désactivé. Les règles d'or :
> - ajouter un champ → toujours avec `default`
> - ne jamais renommer/supprimer — déprécier
> - les types ne changent pas, sauf promotions Avro légales (int→long)

## 6. Nettoyage

```bash
docker stop atelier07-java 2>/dev/null; docker rm atelier07-java 2>/dev/null
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic banking.transactions.avro 2>/dev/null || true
# supprimer les DEUX sujets du registry (pédagogique — en prod on ne supprime pas)
curl -s -X DELETE http://localhost:8081/apis/ccompat/v7/subjects/banking.transactions-value
curl -s -X DELETE http://localhost:8081/apis/ccompat/v7/subjects/banking.transactions.avro-value
```

## ✅ Checklist de validation

- [ ] JSON sans contrat démontré (messages incohérents acceptés)
- [ ] Schéma enregistré par API, relu par version et par id
- [ ] Wire format compris : magic + schema-id + payload sans schéma
- [ ] Serializer java lu — signature 3 args avec headers comprise
- [ ] Roundtrip Avro exécuté, comparaison de taille JSON/Avro observée
- [ ] Header `schema-version` vu dans un vrai message Kafka
- [ ] Évolution compatible acceptée / incompatible rejetée — et je sais pourquoi

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| roundtrip → 405 | endpoint en POST, pas GET | `curl -X POST` — comme tous les endpoints d'action de cette API |
| POST avro → 400 | 'VIREMENT' n'existe pas dans l'enum | types valides : TRANSFER, WITHDRAWAL, DEPOSIT, PAYMENT, CARD_PAYMENT, INTERNATIONAL_TRANSFER, BILL_PAYMENT |
| 404 sur toutes les URLs registry | préfixe manquant | `/apis/ccompat/v7` — pas la racine |
| java : logs vides longtemps | premier build maven | patience — `docker logs -f atelier07-java` |
| java : `Connection to node -1` | bootstrap incorrect | `kafka1:29092` dans les env vars, pas localhost |
| sérialisation rejetée côté app | validation métier du serializer | champs requis + `amount > 0` — c'est le custom qui parle |
| le header n'apparaît pas | mauvaise signature serialize (2 args) | le bug classique — la version à 3 args est la correction du lab |
| `NO_HEADERS` sur `.avro` | normal — headers custom = chemin JSON uniquement | lire `banking.transactions` après un `POST /api/v1/transactions` |
| port 8080 déjà pris | autre atelier java en cours | `docker ps` → stopper, ou `-p 8082:8080` |
