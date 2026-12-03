# Atelier 06 — Consumer applicatif java ☕

> ⏱️ 1 h · J2 matin — *« Consommer les transactions, commit manuel, gestion des offsets »*
> Objectif : la moitié lecture du pipeline — un service de **détection de fraude**
> qui consomme les transactions bancaires, avec la décision de fiabilité la plus
> importante côté consumer.

## Prérequis

```bash
docker ps --filter name=kafka1 --format '{{.Names}} — {{.Status}}'   # healthy requis
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --describe --topic banking.transactions | grep PartitionCount     # 3 / RF 3 exigé
```

> 💡 Le topic contient déjà les transactions des ateliers 04/05 — le service
> les consommera toutes au premier démarrage. Sinon, une vague fraîche au
> format unifié (clé = compte, JSON métier) :

```bash
for i in $(seq 1 20); do
  ACC="FR7630000$((i % 3 + 1))"
  case $((RANDOM % 3)) in 0) OP="DEBIT";; 1) OP="CREDIT";; *) OP="VIREMENT";; esac
  echo "$ACC:{\"transactionId\":\"TXN-06-$i\",\"account\":\"$ACC\",\"operation\":\"$OP\",\"amount\":$((i * 250)).00,\"currency\":\"EUR\"}"
done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

## 🚦 Environnement d'exécution

| Élément | Valeur |
|---------|--------|
| Port applicatif | **8080** (arrêtez `atelier04-java` d'abord, ou `-p 8083:8080`) |
| Image | buildée depuis le Dockerfile multi-stage du lab |
| Réseau | `bhf-kafka-network` — broker joint par `kafka1:29092` |
| Consumer group | `fraud-detection-service-java` |
| Endpoints | `GET /api/v1/alerts` · `GET /api/v1/stats` |

```mermaid
flowchart TB
    POLL["poll() → records"] --> PARSE{JSON<br/>valide ?}
    PARSE -->|oui| RISK["computeRiskScore()<br/>≥5000 → alerte"]
    RISK --> COMMIT["commitSync()<br/>→ offset avance"]
    PARSE -->|"non — poison pill"| SKIP["log + processingErrors++<br/>→ offset avance quand même"]
    COMMIT --> POLL
    SKIP --> POLL
    SKIP -.->|"escalade prod"| DLT[["DLT topic / alerte"]]
    style SKIP fill:#f96
```

## 1. Le concept avant le code — pourquoi le commit manuel ?

```
auto-commit toutes les 5 s :
  poll → traitement long ──crash──▶ messages déjà commités = PERDUS

commit manuel après traitement :
  poll → traitement → commit ──crash avant commit──▶ messages RELUS au restart
```

> 🎓 Le commit manuel échange des **doublons** contre zéro **perte** —
> en détection de fraude, rater une transaction suspecte est inacceptable,
> la traiter deux fois est gérable. Règle : traiter PUIS commiter, jamais l'inverse.

## 2. Lancer la détection de fraude

### J1. Build et run

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/java

docker build -t atelier06-consumer-java .

docker run -d --name atelier06-java \
  --network bhf-kafka-network \
  -p 8080:8080 \
  -e KAFKA_BOOTSTRAP_SERVERS=kafka1:29092 \
  atelier06-consumer-java
```

> ⏳ `docker logs -f atelier06-java` — attendez `Started …Application`.
> Le cache maven de l'atelier 04 accélère fortement ce build.

### J2. Observer la consommation

```bash
docker logs atelier06-java 2>&1 | grep -iE "partitions assigned" | head -3
docker logs atelier06-java 2>&1 | grep -iE "fraud alert|processing error" | head -5
```

**Sorties possibles** — et toutes sont instructives :

- `partitions assigned: [banking.transactions-0, …-1, …-2]` — le listener a
  rejoint `fraud-detection-service-java` sur les 3 partitions
- `Fraud alert: txId=… riskScore=…` — une transaction à montant élevé détectée
- `Processing error … Unrecognized token` — des messages **non-JSON** traînent
  dans le topic ? Ne corrigez rien : c'est la section 4.

### J3. Le métier en direct — alertes et stats

```bash
curl -s http://localhost:8080/api/v1/stats
curl -s http://localhost:8080/api/v1/alerts
```

**`/stats` attendu** — les compteurs vivants du service :

```json
{"messagesConsumed":47,"fraudAlerts":3,"processingErrors":2,"avgRiskScore":…}
```

> 🎓 **`processingErrors` est un compteur de première classe** — le service
> mesure ses propres poison pills. En production, cette métrique part en
> alerting : un consumer qui avale des erreurs en silence est un incident
> qui se prépare.

### J4. Le contrat de données — ce que le service reçoit vraiment

Rappelez-vous l'atelier 04 : le producer a **enrichi** le message. Le consumer
reçoit les 10 champs, pas les 7 postés :

```json
{"transactionId":"5166d000-…","fromAccount":"FR76…","amount":2300.00,
 "type":"TRANSFER","customerId":"CUST-002",
 "timestamp":"…","riskScore":0,"status":"PENDING"}   ← enrichissements du producer
```

Le service utilise `riskScore` s'il est présent, sinon **calcule** le sien
(heuristique montant — lisez `computeRiskScore` dans le code). Question de
réflexion : que se passe-t-il quand producer et consumer calculent le risque
différemment ? Voilà pourquoi l'atelier 07 impose un contrat de schéma.

### J5. Retrouver le commit manuel dans le code

```bash
grep -rE "Acknowledgment|acknowledge|MANUAL" src/main/java/ | head -5
```

> 🎓 spring-kafka : `AckMode.MANUAL` + `acknowledge()` **après** traitement.
> Vérifiez la position de l'ack dans le code — jamais avant la logique métier.

## 3. L'expérience de redémarrage — preuve du contrat d'offsets

```bash
# 1. arrêter le service
docker stop atelier06-java

# 2. produire 5 transactions pendant son sommeil — format unifié, montants élevés
for i in $(seq 1 5); do
  echo "FR76300009:{\"transactionId\":\"TXN-SLEEP-$i\",\"account\":\"FR76300009\",\"operation\":\"VIREMENT\",\"amount\":9500.00,\"currency\":\"EUR\"}"
done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:

# 3. vérifier le LAG grandissant — personne ne lit
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --group fraud-detection-service-java --describe

# 4. redémarrer — observer le rattrapage en rafale dans les logs
docker start atelier06-java
docker logs -f atelier06-java    # les 5 messages passent d'un coup, peut-être des alertes !

# 5. re-vérifier : LAG → 0
docker exec kafka1 /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:29092 --group fraud-detection-service-java --describe
```

> 🎓 **C'est la résilience Kafka** : les messages ont patiemment attendu dans le
> log (atelier 02 !). Ni perte ni relecture intégrale — le commit d'offset est
> un marque-page distribué. Notez au passage : les montants de 9 500 € devraient
> déclencher des fraud alerts — vérifiez `curl -s http://localhost:8080/api/v1/alerts`.

## 4. 💊 L'expérience poison pill — le consumer face aux messages pourris

Provoquons délibérément ce que vous avez peut-être déjà vu en vrai :

```bash
# un message qui n'est PAS du JSON — simule un producer mal configuré
echo "ceci-nest-pas-du-json" | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions

docker logs atelier06-java 2>&1 | grep -i "processing error" | tail -2
curl -s http://localhost:8080/api/v1/stats | grep -o '"processingErrors":[0-9]*'
```

**Ce qui doit se passer** : `Processing error` logué, `processingErrors` incrémenté,
**et le consumer continue** — l'offset avance, le lag reste à 0, les messages
suivants sont traités.

> 🎓 **La leçon de résilience** : sans ce try/catch métier, le consumer
> bouclerait **indéfiniment** sur le message pourri — la partition entière
> bloquée, le lag explosant, plus aucune fraude détectée. C'est la poison pill
> classique. Le niveau au-dessus : la Dead Letter Topic (module avancé) —
> au lieu de juste loguer, on republie le message dans `banking.transactions.DLT`
> pour analyse. Et la prévention : le Schema Registry de l'atelier 07, qui
> interdit l'écriture même de ces messages.

## 5. Nettoyage

```bash
docker stop atelier06-java 2>/dev/null; docker rm atelier06-java 2>/dev/null
```

> 📌 Topic conservé — les ateliers Avro/Streams/Connect en ont besoin.

## ✅ Checklist de validation

- [ ] Service démarré, `partitions assigned` sur les 3 partitions
- [ ] `/api/v1/stats` et `/api/v1/alerts` interrogés — compteurs compris
- [ ] Enrichissement producer vérifié (10 champs reçus vs 7 postés)
- [ ] Commit manuel localisé — ack **après** le traitement
- [ ] Expérience redémarrage : LAG monté pendant l'arrêt, rattrapé en rafale
- [ ] Poison pill provoquée : erreur loguée, compteur incrémenté, consumer indemne
- [ ] Je sais expliquer doublons-vs-perte et poison pill en une phrase chacun

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| `Bind for 0.0.0.0:8080 failed` | atelier04-java tourne encore | `docker stop atelier04-java && docker rm atelier04-java` — ou `-p 8083:8080` |
| `Conflict. The container name is already in use` | un run en échec a créé le conteneur | `docker rm atelier06-java` avant de relancer |
| consumer up mais rien ne se passe | offsets déjà au bout du topic | produire de nouveaux messages — la preuve par le lag |
| `partitions assigned` absent | mauvais bootstrap | `KAFKA_BOOTSTRAP_SERVERS=kafka1:29092` + réseau `bhf-kafka-network` |
| `Processing error … Unrecognized token` | messages non-JSON dans le topic (vieilles fixtures) | **c'est la section 4** — comportement correct, pas une panne |
| rebalances en boucle | traitement trop long vs `max.poll.interval.ms` | le traitement doit rester < 5 min par batch |
| doublons après restart | **normal** — contrat at-least-once | l'idempotence consumer est la réponse (module complémentaire) |
