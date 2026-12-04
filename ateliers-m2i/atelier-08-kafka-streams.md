# Atelier 08 — Kafka Streams : traitement en temps réel

> ⏱️ 1 h · J2 après-midi — *« Kafka Streams : topologies, transformations,
> agrégations avec état »* (programme officiel — piste java ☕)
> Objectif : faire tourner une vraie topologie Streams — branchements, enrichissement,
> agrégation fenêtrée — et observer ses topics intermédiaires.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
```

```mermaid
flowchart TB
    IN[("sales-events")] --> F{filter<br/>total > 100 €}
    F -->|oui| LS[("large-sales")]
    IN --> SK[selectKey → productId]
    SK --> GBK[groupByKey → aggregate]
    GBK --> ST["(sales-by-product-store<br/>RocksDB local)"]
    ST --> OUT[("sales-by-product")]
    ST -.->|replication| CHG[("…-changelog")]
    IN --> WIN["groupByKey 'all-sales'<br/>+ window 1 min"]
    WIN --> SPM[("sales-per-minute")]
    PT[("products<br/>KTable products-store")]
    SK --> J[join]
    PT --> J
    J --> ENR[("enriched-sales")]
```

## 1. La topologie que vous allez exécuter

```
sales-events (entrée)
     │
     ▼
[branch] ──► large-sales        (montants élevés — fraude/vigilance)
     │
     └──► all-sales ──► [join products] ──► enriched-sales
                             │
                             ▼
                     [groupByKey + aggregate]
                             │
                             ▼
                     sales-by-product   (KTable — état continu !)
                             │
                     [windowed 1 min]
                             ▼
                     sales-per-minute
```

> 🎓 Ce qui rend Streams différent d'un consumer : **l'état**. Une KTable
> matérialise un agrégat continu dans des state stores locaux (RocksDB) —
> et ce state est **sauvegardé dans des topics Kafka internes** (changelog).

## 2. Préparer les topics d'entrée

```bash
for t in sales-events products; do
  docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
    --create --if-not-exists --topic $t --partitions 3 --replication-factor 3
done

# le référentiel produits (clé = id produit — c'est un compact-candidate !)
printf 'P1:{"id":"P1","name":"Laptop","category":"informatique"}\nP2:{"id":"P2","name":"Souris","category":"informatique"}\nP3:{"id":"P3","name":"Bureau","category":"mobilier"}\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic products \
  --reader-property parse.key=true --reader-property key.separator=:
```

## 3. Démarrer la topologie — java en conteneur maven

```bash
cd ~/formation--kafka-dotnet/day-03-integration/module-05-kafka-streams-ksqldb/java

docker build -t atelier08-streams-java .

docker run -d --name atelier08-streams \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka1:29092 \
  -e APPLICATION_ID=sales-streams-app-atelier08 \
  atelier08-streams-java
```

> 📌 Même pattern `docker build` + `docker run`. Notez `APPLICATION_ID` :
> c'est l'identité du consumer group Streams — personnalisée pour l'atelier
> afin d'avoir vos propres topics internes.
>
> ⏳ Suivez : `docker logs -f atelier08-streams`

### Vérifier le démarrage

```bash
docker logs atelier08-streams 2>&1 | grep -iE "streams|REBALANCING|RUNNING" | tail -4
```

**Sortie attendue** : le client Streams passe de `REBALANCING` à `RUNNING` —
une application Streams EST un consumer group (l'`application-id` = le group.id).

## 4. Lire la topologie pendant qu'elle tourne

```bash
grep -A3 -E "branch|aggregate|windowed|join" src/main/java/com/data2ai/kafka/streams/SalesTopology.java | head -25
```

Retrouvez dans le code chaque étape du schéma de la section 1. Questions :
- où le seuil de `large-sales` est-il défini ?
- quel type de join avec `products` (KStream-KTable) et pourquoi ce choix ?

## 5. Produire des ventes — observer le flux

```bash
printf 'P1:{"productId":"P1","unitPrice":1200.00,"quantity":1}\nP2:{"productId":"P2","unitPrice":25.00,"quantity":3}\nP1:{"productId":"P1","unitPrice":1150.00,"quantity":1}\nP3:{"productId":"P3","unitPrice":450.00,"quantity":2}\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic sales-events \
  --reader-property parse.key=true --reader-property key.separator=:
```

> 📌 Le modèle `Sale` attend **`unitPrice`** (le montant total = `quantity × unitPrice`).
> Un champ `amount` serait **inconnu** → Jackson rejette tout le record → clé `unknown`,
> agrégat 0 : le poison pill Streams, invisible sans le state store. Vérifiez
> `Sale.java` si un champ semble ignoré.

### 5.1 Les grosses ventes isolées

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic large-sales \
  --from-beginning --timeout-ms 8000
```

**Attendu** : uniquement les ventes au-dessus du seuil — le `branch` a filtré.

### 5.2 L'agrégat par produit — la magie de la KTable

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic sales-by-product \
  --from-beginning --timeout-ms 8000 \
  --formatter-property print.key=true --formatter-property key.separator=" → "
```

**Attendu** : des lignes par clé produit avec des cumuls **qui évoluent** —
chaque nouvelle vente P1 met à jour l'agrégat P1. C'est un flux de **mises à jour**
(changelog), pas des événements indépendants.

> 🎓 Moment clé : le même produit apparaît **plusieurs fois** avec des valeurs
> croissantes. Le dernier message d'une clé est la vérité courante — c'est
> exactement la sémantique du topic compacté.

### 5.3 Bonus — interroger l'état par REST (Interactive Queries)

Le state store local n'est pas qu'un cache interne : `streams.store()` permet de
le **requêter directement** — l'API du lab l'expose :

```bash
# l'agrégat complet par produit — sans passer par un topic
curl -s http://localhost:8080/api/v1/stats/by-product | python3 -m json.tool

# la santé VUE par Streams (pas un ping HTTP naïf)
curl -s http://localhost:8080/api/v1/health

# n'importe quel store, n'importe quelle clé
curl -s http://localhost:8080/api/v1/stores/sales-by-product-store/all
curl -s http://localhost:8080/api/v1/stores/sales-by-product-store/P1
```

**Attendu** : `{"P1":{"count":…,"totalAmount":…,"totalQuantity":…}, …}` — la
vérité courante matérialisée, lue *dans* RocksDB local, pas depuis Kafka.
`health` répond `{"status":"UP","streamsState":"RUNNING"}` — c'est **ça** le
health check correct d'une app Streams : l'état du client, pas juste le process.

> 🎓 **Interactive Queries** = le feature Streams qui tue des bases de données
> intermédiaires : inutile de réécrire l'agrégat vers Redis ou Postgres pour
> l'exposer — le store local EST l'API. Limite en prod : une clé vit sur UNE
> instance précise — il faut router la requête vers le bon membre du groupe
> (metadata de `streams.metadataForKey()`).

## 6. Les topics internes — l'état rendu visible

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 --list | grep atelier08
```

**Sortie attendue** — des topics que VOUS n'avez pas créés :

```
sales-streams-app-atelier08-…-changelog
sales-streams-app-atelier08-…-repartition
```

| Topic interne | Rôle |
|---------------|------|
| `…-changelog` | sauvegarde du state store — si l'instance meurt, l'état se reconstruit |
| `…-repartition` | redistribution des clés avant un groupByKey |

> 🎓 **La tolérance de panne de Streams = Kafka lui-même.** Pas de base externe :
> l'état local est un cache, le changelog est la vérité durable. C'est pourquoi
> Streams scale : ajouter une instance = un consumer de plus dans le groupe.

## 7. L'expérience de redémarrage — l'état survit

```bash
docker stop atelier08-streams
# produire encore une vente pendant l'arrêt
printf 'P1:{"productId":"P1","unitPrice":999.00,"quantity":1}\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic sales-events \
  --reader-property parse.key=true --reader-property key.separator=:

docker start atelier08-streams
# reconsommer sales-by-product : l'agrégat P1 reprend là où il en était —
# la vente produite pendant l'arrêt est rattrapée, le cumul continue
```

## 8. Nettoyage

```bash
docker stop atelier08-streams 2>/dev/null; docker rm atelier08-streams 2>/dev/null
for t in sales-events products all-sales enriched-sales large-sales sales-by-product sales-per-minute; do
  docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
    --delete --topic $t 2>/dev/null
done; true
```

## ✅ Checklist de validation

- [ ] Application Streams `RUNNING` observée dans les logs
- [ ] `large-sales` contient uniquement les ventes filtrées par le branch
- [ ] `sales-by-product` montre des cumuls évolutifs par clé (sémantique changelog)
- [ ] Topics internes changelog/repartition identifiés et leur rôle compris
- [ ] Redémarrage : l'état survit et rattrape les messages
- [ ] Nettoyage effectué (y compris les topics internes orphelins acceptés)

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| coincé en `REBALANCING` | les topics d'entrée n'existent pas ou un autre membre du groupe traîne | créer les topics ; attendre l'expiration de l'ancien membre |
| aucune sortie malgré des entrées | JSON mal formé → record empoisonné | lire les logs : les erreurs de désérialisation y sont |
| store = `{"unknown":{"count":0,…}}` | champ JSON inconnu (ex. `amount` au lieu de `unitPrice`) — Jackson `FAIL_ON_UNKNOWN_PROPERTIES` rejette le record → `selectKey` catch → `"unknown"` | faire correspondre le JSON au modèle `Sale.java` — le poison pill de Streams |
| les agrégats ne bougent pas | clés JSON incohérentes entre ventes | même `productId` exact — la clé gouverne l'agrégation |
| `UNKNOWN_TOPIC` au démarrage | topics internes non auto-créés | `auto.create.topics.enable` doit être true — ou les créer |
| `UnsatisfiedLinkError librocksdbjni / libstdc++` puis `PENDING_ERROR` | image JRE **alpine** (musl) — RocksDB JNI exige **glibc** | base `eclipse-temurin:17-jre` (pas `-alpine`) ; règle : musl ok stateless, glibc obligatoire Streams/Flink |
| conteneur `Up` mais rien ne se traite | client Streams en état `ERROR`, seul le web Spring vit | `docker logs … \| grep "State transition"` — `PENDING_ERROR` = chercher l'exception au-dessus ; en prod, exposer `KafkaStreams#state()` au health check |
| port 8080 occupé | autre atelier java actif | stopper l'ancien ou `-p 8082:8080` |
