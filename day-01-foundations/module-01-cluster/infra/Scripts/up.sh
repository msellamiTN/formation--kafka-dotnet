#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# up.sh — démarrer la stack Kafka de formation
# Usage : ./scripts/up.sh              → single-node (défaut)
#         ./scripts/up.sh single-node  → 1 broker
#         ./scripts/up.sh cluster      → 3 brokers KRaft + full stack
#
# Bascule automatique : si l'AUTRE stack tourne, elle est arrêtée proprement
# d'abord — les deux publient les mêmes ports (9092/8090/8081) et ne peuvent
# pas cohabiter. Les volumes de chaque stack sont distincts : aucune donnée
# n'est perdue lors d'une bascule.
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

MODE="${1:-single-node}"
INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$INFRA_DIR"

case "$MODE" in
    single-node|single|1)
        COMPOSE="docker-compose.single-node.yml"
        OTHER="docker-compose.cluster.yml"
        BROKERS="kafka"
        LABEL="single-node (1 broker)"
        ;;
    cluster|3)
        COMPOSE="docker-compose.cluster.yml"
        OTHER="docker-compose.single-node.yml"
        BROKERS="kafka1 kafka2 kafka3"
        LABEL="cluster (3 brokers KRaft)"
        ;;
    *)
        echo "❌ mode inconnu : '$MODE' — attendu : single-node | cluster"
        exit 1
        ;;
esac

# ── 1. Bascule : arrêter l'autre stack si elle tourne ──────────────────
other_running=$(docker compose -f "$OTHER" ps -q 2>/dev/null | wc -l)
if [ "$other_running" -gt 0 ]; then
    echo "🔀 bascule détectée — arrêt propre de l'autre stack ($OTHER)…"
    docker compose -f "$OTHER" down
    echo "   ✔ arrêtée — les volumes sont conservés, aucune donnée perdue"
fi

# ── 2. Démarrage de la stack demandée ──────────────────────────────────
echo "▸ démarrage de la stack $LABEL…"
docker compose -f "$COMPOSE" up -d

# ── 3. Attente active de la santé des brokers ──────────────────────────
echo "▸ attente de la santé des brokers (peut prendre 30-45 s)…"
deadline=$((SECONDS + 90))
all_healthy=0
while [ $SECONDS -lt $deadline ]; do
    all_healthy=1
    for b in $BROKERS; do
        status=$(docker inspect --format '{{.State.Health.Status}}' "$b" 2>/dev/null || echo "absent")
        if [ "$status" != "healthy" ]; then
            all_healthy=0
            break
        fi
    done
    [ "$all_healthy" = "1" ] && break
    sleep 3
done

echo ""
if [ "$all_healthy" = "1" ]; then
    echo "✅ stack $LABEL opérationnelle :"
    docker compose -f "$COMPOSE" ps --format '   {{.Name}} — {{.Status}}' 2>/dev/null | head -8
    echo ""
    echo "   Kafka UI        : http://localhost:8090"
    echo "   Schema Registry : http://localhost:8081/apis/ccompat/v7/subjects"
    if [ "$MODE" = "cluster" ] || [ "$MODE" = "3" ]; then
        echo "   Bootstrap VM    : localhost:9092 (kafka1), localhost:9093, localhost:9094"
        echo "   Quorum Raft     : docker exec kafka1 /opt/kafka/bin/kafka-metadata-quorum.sh --bootstrap-server localhost:9092 describe --status"
    else
        echo "   Bootstrap VM    : localhost:9092"
    fi
else
    echo "⚠️  brokers pas tous healthy après 90 s — diagnostic :"
    for b in $BROKERS; do
        echo "   docker logs $b --tail 30"
    done
    exit 1
fi
