#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 04-verify.sh — preuve end-to-end : topic, produce, consume, segments
# Usage : bash 04-verify.sh
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

KAFKA_HOME="$HOME/kafka"
BROKER="localhost:9092"
TOPIC="atelier.binaire"

echo "── 1/4 Création du topic ──────────────────────────────"
"$KAFKA_HOME/bin/kafka-topics.sh" --bootstrap-server "$BROKER" \
    --create --if-not-exists --topic "$TOPIC" --partitions 3 --replication-factor 1

"$KAFKA_HOME/bin/kafka-topics.sh" --bootstrap-server "$BROKER" --describe --topic "$TOPIC"

echo "── 2/4 Production de 3 messages ───────────────────────"
# printf pipé dans le console-producer : pas besoin de mode interactif en script
printf 'premier message binaire\ndeuxième message\ntroisième message\n' | \
    "$KAFKA_HOME/bin/kafka-console-producer.sh" --bootstrap-server "$BROKER" --topic "$TOPIC"
echo "    ✔ 3 messages produits"

echo "── 3/4 Consommation depuis le début ───────────────────"
# --timeout-ms : le consumer console quitte après inactivité — sinon il attendrait
"$KAFKA_HOME/bin/kafka-console-consumer.sh" --bootstrap-server "$BROKER" \
    --topic "$TOPIC" --from-beginning --timeout-ms 3000 2>/dev/null

echo "── 4/4 Les segments sur disque — la preuve physique ───"
# Relire le lab 1.1b : ce sont les mêmes triplets .log/.index/.timeindex,
# mais cette fois écrits par un broker que VOUS avez installé à la main.
ls "$HOME/kafka-data/${TOPIC}-0/" | head -6
echo ""
echo "Contenu brut du segment (visible en clair — JSON ou texte) :"
strings "$HOME/kafka-data/${TOPIC}-0/"*.log 2>/dev/null | grep -i message | head -3 || \
    echo "    (données binaires — utilisez kafka-dump-log.sh pour inspecter)"
echo ""
echo "✅ Preuve complète — vous avez installé Kafka à la main, de zéro"
echo "   Arrêt propre : bash 05-stop.sh"
