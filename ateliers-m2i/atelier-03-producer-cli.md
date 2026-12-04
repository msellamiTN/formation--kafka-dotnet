# Atelier 03 — Producer en ligne de commande & producer.properties

> ⏱️ 45 min · J1 après-midi — *« Créer un fichier producer.properties personnalisé »*
> (travaux pratiques officiels du programme)
> Objectif : maîtriser le producer avant d'écrire la moindre ligne de code —
> clés, partitions, batchs, compression — avec les outils CLI du broker lui-même.

## Prérequis

```bash
docker ps --filter name=kafka1 --format '{{.Names}} — {{.Status}}'
```

**Attendu** : `kafka1 — Up X (healthy)` (cluster 3 nœuds — voir atelier 01c).

> 📌 **Format unifié** : comme dans l'atelier 01c, toutes les transactions suivent
> le même modèle métier — clé = identifiant, valeur = JSON :
> `{"transactionId":"TXN-00001","account":"FR76…","operation":"DEBIT|CREDIT|VIREMENT","amount":…,"currency":"EUR"}`

## 1. Production simple — le hello world du producer

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3

echo '{"transactionId":"TXN-00001","account":"FR76300001","operation":"VIREMENT","amount":500.00,"currency":"EUR"}' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions
```

**Sortie attendue** : silence (succès). Vérification :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 1
```

**Attendu** : le JSON de TXN-00001

```mermaid
flowchart LR
    MSG["clé = FR76300003<br/>(le compte)"] --> H["fonction de hachage<br/>murmur2"]
    H -->|hash % 3| P0[partition 0]
    H -->|hash % 3| P1[partition 1]
    H -->|hash % 3| P2[partition 2]
    style P1 fill:#9f6
    NOTE["Même clé → TOUJOURS même partition<br/>→ ordre garanti par compte"]
    MSG -.-> NOTE
```

## 2. Messages avec clé — le routing devient visible

Le console-producer peut envoyer des clés avec `parse.key`. **En vraie core
banking, la clé c'est le compte** — ce qui doit être ordonné, ce sont les
opérations d'un même compte :

```bash
printf 'FR76300001:{"transactionId":"TXN-00010","account":"FR76300001","operation":"DEBIT","amount":100.00,"currency":"EUR"}\nFR76300002:{"transactionId":"TXN-00011","account":"FR76300002","operation":"CREDIT","amount":250.00,"currency":"EUR"}\nFR76300001:{"transactionId":"TXN-00012","account":"FR76300001","operation":"DEBIT","amount":75.00,"currency":"EUR"}\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

Consommation avec les clés visibles :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 4 \
  --formatter-property print.key=true --formatter-property key.separator=" → "
```

**Sortie attendue** (l'ordre des partitions peut varier) :

```
null → {"transactionId":"TXN-00001",…}
FR76300001 → {"transactionId":"TXN-00010",…}
FR76300002 → {"transactionId":"TXN-00011",…}
FR76300001 → {"transactionId":"TXN-00012",…}
```

> 💡 Le premier message (section 1) n'avait **pas de clé** — `null`. Kafka l'a
> routé au gré des partitions. Sans clé, pas de garantie d'ordonnancement.

### 2.1 La preuve du déterminisme — quelle partition pour quel compte ?

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 4 \
  --formatter-property print.key=true --formatter-property print.partition=true \
  --formatter-property key.separator=":"
```

**Sortie attendue** (le n° exact dépend du hachage, la répétition non) :

```
Partition:1	null:{"transactionId":"TXN-00001",…}
Partition:0	FR76300001:{"transactionId":"TXN-00010",…}
Partition:2	FR76300002:{"transactionId":"TXN-00011",…}
Partition:0	FR76300001:{"transactionId":"TXN-00012",…}
```

> 🎓 **La règle d'or** : même clé → même partition, **toujours** (`hash(clé) % 3`).
> Les deux débits de `FR76300001` sont dans la même partition, donc **ordonnés
> entre eux** — un solde ne sera jamais calculé dans le désordre. C'est la seule
> garantie d'ordre que Kafka offre : dans UNE partition. C'est pourquoi on clé
> par compte, pas par transaction.

## 3. Créer un fichier producer.properties personnalisé

Le cœur du TP officiel. Créez sur la VM :

```bash
cat > ~/producer.properties <<'EOF'
# ══ producer.properties — atelier 03 ══════════════════════════════════
# Bootstrap — les CLI lisent bootstrap.servers ici, plus besoin de le répéter.
# Ce fichier sert DANS les conteneurs : listener interne (règle d'or atelier 01c)
bootstrap.servers=localhost:29092

# Durabilité — le leader attend l'acquittement de tous les replicas ISR.
# Sur notre cluster RF=3, chaque transaction acquittée existe en 3 exemplaires.
acks=all

# Batchs — regrouper les messages pour le débit.
# batch.size : taille cible d'un batch par partition (octets)
# linger.ms  : délai d'attente avant d'envoyer un batch non plein
batch.size=32768
linger.ms=50

# Compression — réseau et disque divisés, CPU en plus.
compression.type=lz4

# Sérialiseurs — les CLI envoient des chaînes d'octets
key.serializer=org.apache.kafka.common.serialization.StringSerializer
value.serializer=org.apache.kafka.common.serialization.StringSerializer

# Sécurité de production (défauts modernes, explicités pour la formation)
retries=2147483647
enable.idempotence=true
EOF
```

> 💡 **`enable.idempotence=true` est le défaut depuis Kafka 3.0** — l'écrire est
> pédagogique : il garantit qu'un retry ne crée jamais de doublon — aucun virement
> exécuté deux fois. La paire `batch.size`/`linger.ms` est le compromis
> latence/débit fondamental.

## 4. Utiliser le fichier — et le prouver

```bash
# copier dans le conteneur (le CLI s'y exécute)
docker cp ~/producer.properties kafka1:/tmp/producer.properties

printf 'FR76300003:{"transactionId":"TXN-00020","account":"FR76300003","operation":"VIREMENT","amount":1200.00,"currency":"EUR"}\nFR76300003:{"transactionId":"TXN-00021","account":"FR76300003","operation":"CREDIT","amount":300.00,"currency":"EUR"}\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --command-config /tmp/producer.properties --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

**Sortie attendue** : silence (succès) — et **aucun `--bootstrap-server`** dans
la commande : c'est le fichier qui le fournit.

**La preuve que la config a été lue** — le producer-performance-test avec cette config :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-producer-perf-test.sh \
  --topic banking.transactions --num-records 1000 --record-size 100 \
  --throughput -1 --bootstrap-server localhost:29092 --command-config /tmp/producer.properties 2>/dev/null | tail -3
```

**Sortie attendue** (les chiffres varient) :

```
1000 records sent, 4523.4 records/sec (0.43 MB/sec), 12.4 ms avg latency, …
```

> 🎓 **Observez la latence moyenne** : elle inclut vos `linger.ms=50` quand les
> batchs ne se remplissent pas. Relancez avec `linger.ms=0` dans le fichier et
> comparez — vous venez de mesurer le compromis débit/latence de vos propres mains.

## 5. Effet des clés sur la répartition — l'expérience finale

```bash
# 30 transactions sur 3 comptes distincts, distribution régulière
for i in $(seq 1 30); do
  ACC="FR7630000$((i % 3 + 1))"
  echo "$ACC:{\"transactionId\":\"TXN-001$i\",\"account\":\"$ACC\",\"operation\":\"DEBIT\",\"amount\":$((i * 10)).00,\"currency\":\"EUR\"}"
done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --command-config /tmp/producer.properties --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:

# compter les messages par partition
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --formatter-property print.partition=true | \
  grep -o 'Partition:[0-9]' | sort | uniq -c
```

**Sortie attendue** : des compteurs **déséquilibrés** par partition — normal :
ce qui compte n'est pas l'équilibre des partitions mais que **chaque compte
garde ses opérations strictement ordonnées**.

> 💡 Question de réflexion : un seul client « whale » (FR77000001) avec 1000×
> plus de transactions que les autres — quel problème cela pose-t-il ? (Réponse :
> hot partition — sa partition devient le goulot d'étranglement. Solutions
> production : clés composées compte+agence, ou salage quand l'ordre global
> du compte n'est pas exigé.)

## 6. Nettoyage

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic banking.transactions 2>/dev/null || true
rm ~/producer.properties
```

## ✅ Checklist de validation

- [ ] Transaction simple produite et consommée (JSON visible)
- [ ] Clés-comptes envoyées avec `parse.key` et lues avec `print.key`
- [ ] Déterminisme observé : même compte → même partition (print.partition)
- [ ] Message sans clé identifié (`null` → routing aléatoire)
- [ ] `producer.properties` créé, copié dans le conteneur, utilisé par `--bootstrap-server localhost:29092 --command-config`
- [ ] Effet de `linger.ms` mesuré sur la latence du perf-test
- [ ] Environnement nettoyé

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| la clé n'apparaît pas à la consommation | `print.key` oublié côté consumer | ajouter les formatter-properties côté consumer |
| `:` mangé dans les messages | key.separator mal choisi | choisir un séparateur absent des données |
| producer pipé : messages tronqués/bizarres | `-it` au lieu de `-i` | en pipe : `-i` seul, jamais `-t` |
| `does not support METADATA` | bootstrap sur le listener HOST | dans les conteneurs : `localhost:29092` (règle d'or atelier 01c) |
| producer sans `--bootstrap-server` timeout | `bootstrap.servers` du fichier incorrect | dans le conteneur c'est `localhost:29092` — vérifier le fichier copié |
| perf-test échoue à lire la config | fichier pas copié dans le conteneur | refaire le `docker cp` vers **kafka1** |
