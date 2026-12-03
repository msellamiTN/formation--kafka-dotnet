# Atelier 03 — Producer en ligne de commande & producer.properties

> ⏱️ 45 min · J1 après-midi — *« Créer un fichier producer.properties personnalisé »*
> (travaux pratiques officiels du programme)
> Objectif : maîtriser le producer avant d'écrire la moindre ligne de code —
> clés, partitions, batchs, compression — avec les outils CLI du broker lui-même.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'
```

**Attendu** : `Up X (healthy)`.

## 1. Production simple — le hello world du producer

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --if-not-exists --topic banking.transactions --partitions 3 --replication-factor 3

echo "premier-virement" | docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions
```

**Sortie attendue** : silence (succès). Vérification :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 1
```

**Attendu** : `premier-virement`

## 2. Messages avec clé — le routing devient visible

Le console-producer peut envoyer des clés avec `parse.key` :

```bash
printf 'CPT-001:virement-100-eur\nCPT-002:virement-250-eur\nCPT-001:virement-75-eur\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

Consommation avec les clés visibles :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 3 \
  --formatter-property print.key=true --formatter-property key.separator=" → "
```

**Sortie attendue** (l'ordre des partitions peut varier) :

```
CPT-001 → virement-100-eur
CPT-002 → virement-250-eur
CPT-001 → virement-75-eur
```

### 2.1 La preuve du déterminisme — quelle partition pour quelle clé ?

```bash
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --max-messages 3 \
  --formatter-property print.key=true --formatter-property print.partition=true \
  --formatter-property key.separator=":" 
```

**Sortie attendue** :

```
Partition:0	CPT-001:virement-100-eur
Partition:2	CPT-002:virement-250-eur
Partition:0	CPT-001:virement-75-eur
```

> 🎓 **La règle d'or** : même clé → même partition, **toujours** (`hash(clé) % 3`).
> Les deux virements de `CPT-001` sont dans la même partition, donc **ordonnés
> entre eux**. C'est la seule garantie d'ordre que Kafka offre : dans UNE partition.

## 3. Créer un fichier producer.properties personnalisé

Le cœur du TP officiel. Créez sur la VM :

```bash
cat > ~/producer.properties <<'EOF'
# ══ producer.properties — atelier 03 ══════════════════════════════════
# Bootstrap — les CLI lisent bootstrap.servers ici, plus besoin de le répéter
bootstrap.servers=localhost:9092

# Durabilité — le leader attend l'acquittement de tous les replicas ISR.
# En single-node c'est trivial ; en production c'est LA config anti-perte.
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
> pédagogique : il garantit qu'un retry ne crée jamais de doublon. La paire
> `batch.size`/`linger.ms` est le compromis latence/débit fondamental.

## 4. Utiliser le fichier — et le prouver

```bash
# copier dans le conteneur (le CLI s'y exécute)
docker cp ~/producer.properties kafka:/tmp/producer.properties

printf 'CPT-003:virement-batch-1\nCPT-003:virement-batch-2\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --producer.config /tmp/producer.properties --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:
```

**Sortie attendue** : silence (succès).

**La preuve que la config a été lue** — demandez au producer-performance-test
d'afficher son comportement avec cette config :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-producer-perf-test.sh \
  --topic banking.transactions --num-records 1000 --record-size 100 \
  --throughput -1 --producer.config /tmp/producer.properties 2>/dev/null | tail -3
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
# 30 messages avec 3 clés distinctes, distribution régulière
for i in $(seq 1 30); do echo "CPT-00$((i % 3 + 1)):msg-$i"; done | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --producer.config /tmp/producer.properties --topic banking.transactions \
  --reader-property parse.key=true --reader-property key.separator=:

# compter les messages par partition
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions \
  --from-beginning --formatter-property print.partition=true 2>/dev/null | \
  grep -o 'Partition:[0-9]' | sort | uniq -c
```

**Sortie attendue** : des compteurs **déséquilibrés** par partition — normal :
ce qui compte n'est pas l'équilibre des partitions mais que **chaque compte
bancaire garde ses opérations ordonnées**.

> 💡 Question de réflexion : un seul client « whale » (CPT-999) avec 1000× plus
> de transactions que les autres — quel problème cela pose-t-il ? (Réponse :
> hot partition — sa partition devient le goulot. Solution production : clés
> composées ou salage.)

## 6. Nettoyage

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic banking.transactions 2>/dev/null || true
rm ~/producer.properties
```

## ✅ Checklist de validation

- [ ] Message simple produit et consommé
- [ ] Clés envoyées avec `parse.key` et lues avec `print.key`
- [ ] Déterminisme observé : même clé → même partition (print.partition)
- [ ] `producer.properties` créé, copié dans le conteneur, utilisé par `--producer.config`
- [ ] Effet de `linger.ms` mesuré sur la latence du perf-test
- [ ] Environnement nettoyé

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| la clé n'apparaît pas à la consommation | `print.key` oublié côté consumer | ajouter les deux properties côté consumer |
| `:` mangé dans les messages | key.separator mal choisi | choisir un séparateur absent des données |
| producer pipé : messages tronqués/bizarres | `-it` au lieu de `-i` | en pipe : `-i` seul, jamais `-t` |
| `NoBrokersAvailable` / timeouts | bootstrap incorrect | dans le conteneur c'est `localhost:9092`, pas `kafka1:29092` |
| perf-test échoue à lire la config | fichier pas copié dans le conteneur | refaire le `docker cp` |
