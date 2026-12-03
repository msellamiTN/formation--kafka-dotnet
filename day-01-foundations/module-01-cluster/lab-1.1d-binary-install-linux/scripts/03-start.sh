#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 03-start.sh — démarrer le broker en daemon et vérifier sa santé
# Usage : bash 03-start.sh
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

KAFKA_HOME="$HOME/kafka"
LOG_FILE="$HOME/kafka-broker.log"

echo "── 1/3 Démarrage en daemon ────────────────────────────"
# -daemon : le processus se détache — contrairement à docker logs,
# la sortie part dans le fichier de log configuré (log4j) + console capturée ici.
"$KAFKA_HOME/bin/kafka-server-start.sh" -daemon \
    "$KAFKA_HOME/config/kraft/server.properties" \
    > "$LOG_FILE" 2>&1 || true

echo "    broker lancé — attente de l'ouverture des listeners…"
# Même règle qu'en docker : le processus lancé ≠ le broker prêt.
# On attend que le port 9092 réponde (max ~30 s).
for i in $(seq 1 30); do
    if (echo > /dev/tcp/localhost/9092) 2>/dev/null; then
        echo "    ✔ port 9092 ouvert après ${i}s"
        break
    fi
    [ "$i" = "30" ] && { echo "❌ le broker ne répond pas — voir les logs:"; tail -20 "$KAFKA_HOME/logs/server.log" 2>/dev/null || tail -20 "$LOG_FILE"; exit 1; }
    sleep 1
done

echo "── 2/3 Preuves de vie ─────────────────────────────────"
# kafka-broker-api-versions = le "ping" officiel : interroge l'API du broker
"$KAFKA_HOME/bin/kafka-broker-api-versions.sh" --bootstrap-server localhost:9092 | head -3

echo ""
echo "Le quorum KRaft (1 votant — single-node) :"
"$KAFKA_HOME/bin/kafka-metadata-quorum.sh" --bootstrap-server localhost:9092 \
    describe --status 2>/dev/null | head -6 || echo "    (quorum visible après quelques secondes)"

echo "── 3/3 Où regarder si ça ne va pas ────────────────────"
echo "    log principal : ${KAFKA_HOME}/logs/server.log"
echo "    log console   : ${LOG_FILE}"
echo ""
echo "✅ Broker binaire démarré — passez à 04-verify.sh"
