# Atelier 06 — Consumer applicatif : python 🐍 / java ☕

> ⏱️ 1 h · J2 matin — *« Consommer les transactions, commit manuel, gestion des offsets »*
> Objectif : écrire la moitié lecture du pipeline — avec le commit manuel,
> la décision de fiabilité la plus importante côté consumer.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
# topic + données de test
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 1
for i in $(seq 1 20); do echo "CPT-00$((i % 3 + 1)):operation-$i"; done | \
  docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic banking.transactions \
  --property parse.key=true --property key.separator=:
```

## 🚦 Rappel de la convention ports

| Piste | Port | Exécution |
|-------|------|-----------|
| 🐍 python | **8001** | conteneur `python` |
| ☕ java | **8080** | conteneur maven éphémère |

---

## 1. Le concept avant le code — pourquoi le commit manuel ?

```
auto-commit toutes les 5 s :
  poll → traitement long ──crash──▶ messages déjà commités = PERDUS

commit manuel après traitement :
  poll → traitement → commit ──crash avant commit──▶ messages RELUS au restart
```

> 🎓 Le commit manuel échange des **doublons** contre zéro **perte** —
> c'est pourquoi on enseigne ensuite l'idempotence (module complémentaire).
> Règle : traiter PUIS commiter, jamais l'inverse.

---

## 🐍 PISTE PYTHON

### P1. Déployer l'application consumer

```bash
cd ~/formation--kafka-dotnet
docker exec -u root python mkdir -p /app/atelier06
docker cp day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/python/app python:/app/atelier06/ 2>/dev/null || \
docker cp day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/app python:/app/atelier06/

docker exec python pip install --quiet fastapi==0.115.6 uvicorn==0.32.1 confluent-kafka==2.8.0 pydantic==2.10.4
```

### P2. Lire la configuration consumer dans le code

```bash
docker exec python find /app/atelier06 -name '*.py' | head -5
docker exec python grep -rE "group.id|enable.auto.commit|auto.offset" /app/atelier06/ 2>/dev/null | head -5
```

Retrouvez : `group.id`, et surtout `enable.auto.commit=False` suivi du
`consumer.commit()` **après** traitement dans la boucle.

### P3. Lancer et observer

```bash
docker exec -d python sh -c \
  'cd /app/atelier06 && KAFKA_BOOTSTRAP_SERVERS=kafka:29092 uvicorn app.main:app --host 0.0.0.0 --port 8001'
sleep 6

# l'API expose-t-elle les transactions consommées ?
docker exec python curl -s http://localhost:8001/docs -o /dev/null -w '%{http_code}\n'
```

**Attendu** : `200`. Explorez `/docs` — lancez la consommation selon les endpoints
exposés (généralement `/api/consumer/start` puis `/api/consumer/transactions` —
lisez les routes affichées dans Swagger).

### P4. La preuve par le LAG

```bash
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --describe --all-groups 2>/dev/null | head -8
```

**Sortie attendue** : votre groupe python avec `CURRENT-OFFSET` qui avance,
`LAG` qui fond vers 0.

---

## ☕ PISTE JAVA

### J1. Démarrer le consumer spring-boot

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/java

docker run -d --name atelier06-java \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -v java-labtest-m2:/root/.m2 \
  -v "$PWD:/app" -w /app \
  -e SERVER_PORT=8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
  maven:3.9-eclipse-temurin-17 \
  sh -c "mvn -q -B package -DskipTests && java -jar $(ls target/*.jar | grep -v original | head -1)"
```

> 📌 Même flux validé que l'atelier 04 — `mvn package` puis `java -jar`, cache
> maven partagé `java-labtest-m2` (déjà chaud si l'atelier 04 est passé : le
> build sera bien plus rapide).
>
> ⏳ `docker logs -f atelier06-java` — attendez `Started …Application`.

### J2. Observer la consommation dans les logs

```bash
docker logs atelier06-java 2>&1 | grep -iE "partitions assigned|consum" | head -5
```

**Sortie attendue** : `partitions assigned: [banking.transactions-0, …-1, …-2]` —
le listener spring-kafka a rejoint son groupe.

### J3. Retrouver le commit manuel dans le code

```bash
grep -rE "Acknowledgment|acknowledge|MANUAL" src/main/java/ | head -5
```

> 🎓 spring-kafka : `AckMode.MANUAL` + `acknowledgment.acknowledge()` après
> traitement — exactement le pattern python, autre syntaxe. Retrouvez où
> l'ack est appelé et vérifiez : **après** la logique métier, jamais avant.

---

## 2. L'expérience de redémarrage — preuve du contrat d'offsets

Quelle que soit votre piste :

```bash
# 1. noter la position du groupe
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --describe --all-groups 2>/dev/null | grep -v console

# 2. arrêter l'application (docker stop atelier06-java / pkill uvicorn)

# 3. produire 5 nouveaux messages pendant que le consumer dort
for i in $(seq 21 25); do echo "CPT-001:pendant-le-sommeil-$i"; done | \
  docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic banking.transactions \
  --property parse.key=true --property key.separator=:

# 4. vérifier le LAG grandissant — personne ne lit
docker exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --describe --all-groups 2>/dev/null | grep -v console

# 5. redémarrer l'application → les 5 messages rattrapés, LAG → 0
```

> 🎓 **C'est la résilience Kafka** : les messages ont attendu patiemment dans le
> log (cf. atelier 02 !). Le consumer reprend où il en était — ni perte ni
> relecture intégrale. Le commit d'offset est un marque-page distribué.

## 3. Nettoyage

```bash
docker stop atelier06-java 2>/dev/null; docker rm atelier06-java 2>/dev/null
docker exec python pkill -f 'uvicorn app.main' 2>/dev/null
docker exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --delete --topic banking.transactions 2>/dev/null || true
```

## ✅ Checklist de validation

- [ ] Le consumer de ma piste a rejoint son groupe (partitions assigned visibles)
- [ ] J'ai localisé le commit manuel dans le code — placé APRÈS le traitement
- [ ] Expérience de redémarrage faite : LAG monté pendant l'arrêt, rattrapé au restart
- [ ] Je sais expliquer doublons-vs-perte en une phrase
- [ ] Nettoyage effectué

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| consumer up mais rien ne se passe | groupe avec offsets déjà au bout | produire de nouveaux messages — ou recréer le topic |
| `partitions assigned` absent des logs | mauvais bootstrap (`localhost` au lieu de `kafka:29092`) | vérifier l'env var du conteneur |
| rebalances en boucle | traitement trop long vs `max.poll.interval.ms` | symptôme de production classique — traitement doit être < 5 min par batch |
| doublons après restart | **normal** — c'est le contrat at-least-once | l'idempotence consumer est la réponse (module complémentaire) |
| le LAG ne descend pas malgré un consumer vivant | consumer crash-loop ou lent | lire les logs applicatifs — la cause y est toujours |
