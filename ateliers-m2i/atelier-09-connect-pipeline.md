# Atelier 09 — Kafka Connect : le pipeline CDC complet

> ⏱️ 1 h 30 · J2 après-midi — *« Kafka Connect : mode distribué, connecteurs,
> pipeline de bout en bout »* (travaux pratiques officiels — la démo finale)
> Objectif : une base PostgreSQL qui « parle » dans Kafka sans écrire une ligne
> de code applicatif — le CDC (Change Data Capture) par Debezium.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'   # healthy requis
```

> ⚠️ Cet atelier ajoute une **stack complémentaire** (connect worker + postgres).
> Compter ~2 Go RAM supplémentaires. Kafka doit rester healthy.

## 1. L'architecture que vous allez construire

```
┌──────────────────┐   WAL logical    ┌───────────────────────┐
│  PostgreSQL      │ ──replication──▶ │  Kafka Connect        │
│  banking         │   (Debezium)     │  (worker distribué)   │
│  ┌────────────┐  │                  └───────────┬───────────┘
│  │ comptes    │  │  INSERT/UPDATE/DELETE        │ publie
│  │ operations │  │                              ▼
│  └────────────┘  │                  ┌───────────────────────┐
└──────────────────┘                  │  topics :             │
   vous écrivez du SQL ──────────────▶│  pg.public.comptes    │
   les messages apparaissent          │  pg.public.operations │
   dans Kafka en temps réel           └───────────────────────┘
```

> 🎓 **CDC = lire le journal de transactions de la base** (le WAL), pas interroger
> les tables. Chaque commit SQL devient un événement Kafka — zéro impact sur la
> charge de la base, capture exhaustive garantie.

## 2. Démarrer la stack Connect

```bash
cd ~/formation--kafka-dotnet/day-03-integration/module-06-kafka-connect
docker compose -f docker-compose.module.yml up -d
```

**Sortie attendue** : `kafka-connect`, `postgres-banking` démarrés (sqlserver
est optionnel — la piste postgres suffit pour l'atelier).

Le worker met 1-2 minutes à être prêt :

```bash
for i in $(seq 1 12); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8083/connectors)
  [ "$code" = "200" ] && echo "✔ connect prêt" && break || sleep 10
done
curl -s http://localhost:8083/connectors
```

**Attendu final** : `[]` — l'API répond, aucun connecteur déployé pour l'instant.

## 3. Vérifier les connecteurs disponibles

```bash
curl -s http://localhost:8083/connector-plugins | python3 -m json.tool 2>/dev/null | grep class || \
  curl -s http://localhost:8083/connector-plugins
```

**Attendu** : `io.debezium.connector.postgresql.PostgresConnector` présent
(l'image `debezium/connect` embarque les plugins — pas d'installation manuelle).

## 4. Préparer la base — le WalLevel est déjà configuré

Le postgres de la stack démarre avec `wal_level=logical` (c'est **le** prérequis
CDC). Les scripts d'init ont créé le schéma bancaire. Vérifiez :

```bash
docker exec postgres-banking psql -U postgres -d banking -c '\dt' 2>/dev/null || \
docker exec postgres-banking psql -U postgres -l
```

**Attendu** : des tables métier (comptes/opérations selon les init-scripts) —
notez leur schéma exact (`public` typiquement) pour la configuration du connecteur.

## 5. Déployer le connecteur CDC — la configuration est le contrat

```bash
cat ~/formation--kafka-dotnet/day-03-integration/module-06-kafka-connect/connectors/postgres-cdc-connector.json
```

**Lisez ce fichier avant de le poster** — chaque clé compte :

| Clé | Rôle |
|-----|------|
| `connector.class` | le plugin Debezium postgres |
| `database.hostname` | `postgres-banking` — nom docker, pas localhost |
| `plugin.name` | `pgoutput` — le mécanisme de logical decoding natif |
| `slot.name` | le replication slot — la marque-page CDC côté base |
| `topic.prefix` | préfixe des topics créés (ex: `pg` → `pg.public.comptes`) |
| `table.include.list` | quelles tables capturer |
| `key.converter` / `value.converter` | JSON ou Avro pour la sortie Kafka |

Déploiement :

```bash
curl -s -X POST http://localhost:8083/connectors \
  -H 'Content-Type: application/json' \
  -d @~/formation--kafka-dotnet/day-03-integration/module-06-kafka-connect/connectors/postgres-cdc-connector.json
```

**Sortie attendue** : le JSON du connecteur créé avec son état.

```bash
# vérifier l'état — RUNNING exigé
curl -s http://localhost:8083/connectors/postgres-cdc-connector/status 2>/dev/null || \
  curl -s http://localhost:8083/connectors | python3 -m json.tool
```

> ⚠️ Si l'état est `FAILED` : `curl -s http://localhost:8083/connectors/<nom>/status`
> contient la `trace` — lisez-la, la cause y est littéralement écrite (voir dépannage).

## 6. La magie — écrire du SQL, lire du Kafka

### 6.1 Le snapshot initial

Debezium commence par photographier l'existant :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 --list | grep -i pg
```

**Attendu** : un topic par table capturée (ex: `pg.public.comptes`).

### 6.2 INSERT en direct

```bash
# écrire dans la base (adaptez la table au schéma réel — voir étape 4)
docker exec postgres-banking psql -U postgres -d banking -c \
  "INSERT INTO public.comptes (numero, titulaire, solde) VALUES ('CPT-CDC-001', 'Atelier Connect', 1000.00);" 2>/dev/null || \
docker exec postgres-banking psql -U postgres -d banking -c '\d public.comptes'
```

### 6.3 Lire l'événement dans Kafka

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic pg.public.comptes \
  --from-beginning --timeout-ms 8000 2>/dev/null | tail -1
```

**Sortie attendue** — l'enveloppe Debezium :

```json
{"schema":{…},"payload":{"before":null,"after":{"numero":"CPT-CDC-001",…},
 "op":"c","source":{"lsn":…,"table":"comptes"},"ts_ms":…}}
```

| Champ | Signification |
|-------|---------------|
| `op: "c"` | create — `u` update, `d` delete, `r` read (snapshot) |
| `before` / `after` | l'état avant/après — null selon l'opération |
| `source.lsn` | la position dans le WAL — la preuve que c'est du journal |

### 6.4 UPDATE et DELETE — complétez la boucle

```bash
docker exec postgres-banking psql -U postgres -d banking -c \
  "UPDATE public.comptes SET solde = 1500.00 WHERE numero = 'CPT-CDC-001';"
```

Reconsommez : `op: "u"` avec **before ET after** — comparez les soldes.

## 7. Standalone vs distribué — la question du programme

> 🎓 **Vous utilisez le mode distribué** — le worker est un service autonome
> (API REST 8083), les connecteurs sont des configurations postées, la tolérance
> de panne et le rebalancement des tâches sont gérés par le cluster de workers.
> En mode **standalone** (usage : dev/local), un seul process porte tout dans
> des fichiers properties — pas d'API, pas de répartition. Programme officiel :
> « différences mode autonome et distribué » — vous venez de les vivre.

## 8. Nettoyage

```bash
cd ~/formation--kafka-dotnet/day-03-integration/module-06-kafka-connect
docker compose -f docker-compose.module.yml down
# les topics pg.* peuvent être supprimés
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --list | grep '^pg\.' | while read t; do
  docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 --delete --topic "$t"
done 2>/dev/null; true
```

## ✅ Checklist de validation

- [ ] Worker connect prêt (API 200), plugin postgres listé
- [ ] Connecteur déployé en état `RUNNING`
- [ ] Snapshot initial : topics `pg.*` créés automatiquement
- [ ] INSERT SQL → événement `op:"c"` lu dans Kafka
- [ ] UPDATE SQL → événement `op:"u"` avec before/after
- [ ] Je sais expliquer standalone vs distribué en deux phrases
- [ ] Stack connect arrêtée — la stack principale reste up

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| connecteur FAILED : `slot already in use` | redéploiement sans cleanup | `SELECT pg_drop_replication_slot('debezium');` en SQL — ou changer `slot.name` |
| FAILED : `wal_level must be logical` | base non configurée CDC | le compose le fait — ne pas utiliser un postgres externe non préparé |
| FAILED : `password authentication` | credentials du JSON ≠ ceux du compose | aligner database.user/password avec POSTGRES_USER/PASSWORD |
| topics absents mais connecteur RUNNING | `table.include.list` ne matche rien | vérifier schéma.table exacts avec `\dt` |
| aucun événement à l'INSERT | consumer sur mauvais topic ou slot en retard | vérifier `--list` ; les événements arrivent en quelques secondes |
| 8083 ne répond pas après 2 min | worker crashé au boot | `docker logs kafka-connect --tail 30` — souvent le broker pas healthy au démarrage |
