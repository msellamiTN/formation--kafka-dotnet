# Atelier 06 — Consumer applicatif java ☕

> ⏱️ 1 h · J2 matin — *« Consommer les transactions, commit manuel, gestion des offsets »*
> Objectif : écrire la moitié lecture du pipeline — avec le commit manuel,
> la décision de fiabilité la plus importante côté consumer.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
# topic + données de test
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3
for i in $(seq 1 20); do echo "CPT-00$((i % 3 + 1)):operation-$i"; done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

## 🚦 Environnement d'exécution

| Élément | Valeur |
|---------|--------|
| Port applicatif | **8080** |
| Image | buildée depuis le Dockerfile du lab |
| Réseau | `bhf-kafka-network` — broker joint par `kafka1:29092` |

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

## 2. Lancer le consumer java

### J1. Démarrer le consumer spring-boot

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/java

docker build -t atelier06-consumer-java .

docker run -d --name atelier06-java \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka1:29092 \
  atelier06-consumer-java
```

> 📌 Même pattern `docker build` + `docker run` que l'atelier 04 — Dockerfile
> multi-stage du lab, réseau du cluster, broker joint par `kafka1:29092`.
> Le cache des couches maven de l'atelier 04 accélère ce build.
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
> traitement — le pattern de fiabilité côté consumer. Retrouvez où
> l'ack est appelé et vérifiez : **après** la logique métier, jamais avant.

---

## 3. L'expérience de redémarrage — preuve du contrat d'offsets

Avec votre application java :

```bash
# 1. noter la position du groupe
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --describe --all-groups 2>/dev/null | grep -v console

# 2. arrêter l'application (docker stop atelier06-java / pkill uvicorn)

# 3. produire 5 nouveaux messages pendant que le consumer dort
for i in $(seq 21 25); do echo "CPT-001:pendant-le-sommeil-$i"; done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:

# 4. vérifier le LAG grandissant — personne ne lit
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --describe --all-groups 2>/dev/null | grep -v console

# 5. redémarrer l'application → les 5 messages rattrapés, LAG → 0
```

> 🎓 **C'est la résilience Kafka** : les messages ont attendu patiemment dans le
> log (cf. atelier 02 !). Le consumer reprend où il en était — ni perte ni
> relecture intégrale. Le commit d'offset est un marque-page distribué.

## 4. Nettoyage

```bash
docker stop atelier06-java 2>/dev/null; docker rm atelier06-java 2>/dev/null
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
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
| `partitions assigned` absent des logs | mauvais bootstrap (`localhost` au lieu de `kafka1:29092`) | vérifier l'env var du conteneur |
| rebalances en boucle | traitement trop long vs `max.poll.interval.ms` | symptôme de production classique — traitement doit être < 5 min par batch |
| doublons après restart | **normal** — c'est le contrat at-least-once | l'idempotence consumer est la réponse (module complémentaire) |
| le LAG ne descend pas malgré un consumer vivant | consumer crash-loop ou lent | lire les logs applicatifs — la cause y est toujours |
