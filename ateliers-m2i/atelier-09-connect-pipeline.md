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
│  │ customers  │  │  INSERT/UPDATE/DELETE        │ publie
│  │ accounts … │  │                              ▼
│  └────────────┘  │                  ┌───────────────────────┐
└──────────────────┘                  │  topics :             │
   vous écrivez du SQL ──────────────▶│  banking.postgres.    │
   les messages apparaissent          │    public.customers   │
   dans Kafka en temps réel           └───────────────────────┘
```

> 🎓 **CDC = lire le journal de transactions de la base** (le WAL), pas interroger
> les tables. Chaque commit SQL devient un événement Kafka — zéro impact sur la
> charge de la base, capture exhaustive garantie.

```mermaid
flowchart LR
    subgraph PG["postgres-banking"]
        TBL["(customers<br/>accounts<br/>transactions<br/>transfers)"]
        WAL["(WAL — wal_level=logical<br/>slot: debezium_slot<br/>publication: dbz_publication)"]
        TBL --> WAL
    end
    WAL -->|pgoutput<br/>logical decoding| DBZ["kafka-connect<br/>Debezium PostgresConnector<br/>+ SMT unwrap"]
    DBZ -->|"banking.postgres.public.{table}"| TOPICS[("topics CDC<br/>messages aplatis<br/>__op / __table / __source_ts_ms")]
    TOPICS --> CONS((consumers<br/>métier))
```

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
docker exec postgres-banking psql -U banking -d core_banking -c '\dt'
```

**Attendu** : `customers`, `accounts`, `transactions`, `transfers`, `audit_log` —
le schéma `core_banking` du script `init-scripts/postgres/01-banking-schema.sql`,
avec données d'exemple (5 clients, 6 comptes) → **le snapshot initial émettra
des événements immédiatement**. Identifiants : user `banking`, db `core_banking`
(pas `postgres` — cf. `POSTGRES_USER` du compose).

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
| `topic.prefix` | préfixe des topics : `banking.postgres` → `banking.postgres.public.<table>` |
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
curl -s http://localhost:8083/connectors/postgres-banking-cdc/status 2>/dev/null || \
  curl -s http://localhost:8083/connectors | python3 -m json.tool
```

> ⚠️ Si l'état est `FAILED` : `curl -s http://localhost:8083/connectors/<nom>/status`
> contient la `trace` — lisez-la, la cause y est littéralement écrite (voir dépannage).

## 6. La magie — écrire du SQL, lire du Kafka

### 6.1 Le snapshot initial

Debezium commence par photographier l'existant :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 --list | grep banking.postgres
```

**Attendu** : un topic par table **non vide** — `banking.postgres.public.customers`,
`…accounts`, `…transactions`. Mais **pas `…transfers`** : la table est vide dans
les données d'exemple → zéro événement au snapshot → Debezium ne crée le topic
qu'à la première écriture réelle. Vérifiez :

```bash
# insérez un transfer → le topic apparaît sous vos yeux
docker exec postgres-banking psql -U banking -d core_banking -c "
INSERT INTO transfers (transfer_reference, from_account_id, to_account_id, amount, status)
SELECT 'TRF-CDC-001', a1.account_id, a2.account_id, 500.00, 'PENDING'
FROM accounts a1, accounts a2
WHERE a1.account_number='FR7612345000010001234567890'
  AND a2.account_number='FR7612345000010001234567891';"

docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --list | grep transfers     # → banking.postgres.public.transfers
```

> 🎓 **Le topic CDC matérialise les données, pas le schéma** — une table
> silencieuse n'a pas de topic. En audit prod : topic manquant ≠ connecteur cassé,
> possiblement juste table sans écriture.

### 6.2 INSERT en direct

```bash
docker exec postgres-banking psql -U banking -d core_banking -c \
  "INSERT INTO public.customers (customer_number, first_name, last_name, email, city) "
  "VALUES ('CUST-CDC-001', 'Atelier', 'Connect', 'atelier.connect@email.fr', 'Paris');"
```

### 6.3 Lire l'événement dans Kafka

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.postgres.public.customers \
  --from-beginning --timeout-ms 8000 | tail -1
```

**Sortie attendue** — attention, le connecteur applique `ExtractNewRecordState`
(transform `unwrap`) : **pas d'enveloppe complète**, le message est l'enregistrement
aplati + les champs ajoutés par `add.fields` :

```json
{"customer_id":"…","customer_number":"CUST-CDC-001","first_name":"Atelier",
 "last_name":"Connect","city":"Paris",…,
 "__op":"c","__table":"customers","__source_ts_ms":"…"}
```

| Champ | Signification |
|-------|---------------|
| `__op: "c"` | create — `u` update, `d` delete, `r` read (snapshot) |
| `__table` | la table d'origine |
| `__source_ts_ms` | timestamp de la source — preuve que c'est du WAL |

> 💡 **Sans `unwrap`**, Debezium enveloppe tout dans `{"before":…,"after":…,"source":{…},"op":…}`.
> L'unwrap produit des messages propres pour les consumers métier — mais on perd
> `before` (sauf `delete.handling.mode=rewrite` qui le conserve en `__before`).

### 6.3b Le replication slot — la marque-page qui garantit tout

```bash
docker exec postgres-banking psql -U banking -d core_banking -c   "SELECT slot_name, active, restart_lsn, confirmed_flush_lsn FROM pg_replication_slots;"
```

**Sortie réelle** : `debezium_slot | t | 0/19DE8F0 | 0/19DEE58`

- `confirmed_flush_lsn` → jusqu'où Debezium a accusé réception (WAL purgeable avant)
- `restart_lsn` → point de reprise si le connecteur redémarre (WAL conservé depuis)
- `active: t` → le connecteur lit le WAL *en ce moment*

> ⚠️ **Le risque de production** : connecteur arrêté = `restart_lsn` figé = postgres
> retient le WAL indéfiniment → disque qui gonfle. Métrique à monitorer :
> `pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)`. Un slot orphelin est une
> cause classique d'incident espace disque postgres.

### 6.4 UPDATE et DELETE — complétez la boucle

```bash
docker exec postgres-banking psql -U banking -d core_banking -c \
  "UPDATE public.customers SET city = 'Lyon' WHERE customer_number = 'CUST-CDC-001';"
```

Reconsommez : `__op: "u"`, le `city` passé à `Lyon`. Avec `unwrap`, pas de
`before` dans le payload — c'est le prix de l'aplatissement ; la comparaison
avant/après se fait via le changelog des versions du même `customer_id`.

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
| `psql: role "postgres" does not exist` | mauvais user | `-U banking -d core_banking` — voir `POSTGRES_USER/POSTGRES_DB` du compose |
| `curl 8083` vide / connection refused | stack module pas démarrée | `cd day-03-integration/module-06-kafka-connect && docker compose -f docker-compose.module.yml up -d`, puis attendre ~1 min |
| `GET /status` → 404 juste après le POST | task pas encore assignée (`"tasks":[]`) | réessayez après `sleep 3` — la création est asynchrone |
| connecteur `FAILED` « Connection refused » au broker | `BOOTSTRAP_SERVERS` pointe `kafka:` (single-node) | le compose utilise `kafka1:29092,…` sur le cluster 3 nœuds |
| 8083 ne répond pas après 2 min | worker crashé au boot | `docker logs kafka-connect --tail 30` — souvent le broker pas healthy au démarrage |
