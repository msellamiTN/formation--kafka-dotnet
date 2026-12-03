#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# down.sh — arrêter une stack Kafka de formation
# Usage : ./scripts/down.sh              → single-node (défaut)
#         ./scripts/down.sh single-node  → arrête la stack single-node
#         ./scripts/down.sh cluster      → arrête la stack cluster 3 nœuds
#         ./scripts/down.sh all          → arrête les deux (tout est down)
#
# Les volumes sont CONSERVÉS — les topics et données survivent à l'arrêt.
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

MODE="${1:-single-node}"
INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$INFRA_DIR"

down_one() {
    local compose="$1" label="$2"
    running=$(docker compose -f "$compose" ps -q 2>/dev/null | wc -l)
    if [ "$running" -gt 0 ]; then
        echo "▸ arrêt de la stack $label…"
        docker compose -f "$compose" down
        echo "   ✔ arrêtée — volumes conservés, aucune donnée perdue"
    else
        echo "   ℹ️  stack $label déjà arrêtée"
    fi
}

case "$MODE" in
    single-node|single|1)
        down_one "docker-compose.single-node.yml" "single-node"
        ;;
    cluster|3)
        down_one "docker-compose.cluster.yml" "cluster"
        ;;
    all)
        down_one "docker-compose.single-node.yml" "single-node"
        down_one "docker-compose.cluster.yml" "cluster"
        ;;
    *)
        echo "❌ mode inconnu : '$MODE' — attendu : single-node | cluster | all"
        exit 1
        ;;
esac
