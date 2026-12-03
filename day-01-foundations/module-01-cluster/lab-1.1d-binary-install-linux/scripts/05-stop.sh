#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 05-stop.sh — arrêt propre du broker (et nettoyage optionnel)
# Usage : bash 05-stop.sh [--purge]
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

KAFKA_HOME="$HOME/kafka"

echo "── Arrêt du broker ────────────────────────────────────"
# kafka-server-stop envoie SIGTERM : le broker ferme proprement ses segments,
# commite les offsets internes, se retire du quorum. JAMAIS de kill -9 en production :
# un arrêt brutal force une recovery longue au redémarrage.
"$KAFKA_HOME/bin/kafka-server-stop.sh" || true
sleep 3

if pgrep -f "kafka.Kafka" > /dev/null; then
    echo "⚠️  le processus tourne encore — arrêt en cours…"
    sleep 5
fi
pgrep -f "kafka.Kafka" > /dev/null && echo "❌ toujours actif" || echo "✔ broker arrêté proprement"

if [ "${1:-}" = "--purge" ]; then
    echo "── Purge complète (données + installation) ──────────"
    echo "   /!\\ irréversible — les segments et la métadonnée seront supprimés"
    rm -rf "$HOME/kafka-data" "$HOME/kafka-broker.log"
    echo "   ✔ données supprimées (l'installation ~/kafka est conservée)"
    echo "   Pour tout retirer : rm -rf ~/kafka ~/kafka_2.13-*.tgz"
fi

echo "✅ Terminé"
