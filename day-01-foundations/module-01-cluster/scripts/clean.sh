#!/usr/bin/env bash
#
# clean.sh — Full teardown of the training environment.
#
# Default: stops/removes ALL formation containers, Kafka volumes and the
#          bhf-kafka-network. Keeps portainer_data (admin account), images,
#          and your work in infra/python + infra/notebooks.
#
# Usage:
#   ./scripts/clean.sh           interactive confirmation, standard cleanup
#   ./scripts/clean.sh --yes     skip confirmation
#   ./scripts/clean.sh --hard    also wipe portainer_data + module databases
#                                (postgres/sqlserver/grafana) — factory reset
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
INFRA_DIR="$ROOT_DIR/infra"
PROJECT_NAME="bhf-kafka"
HARD=false
ASSUME_YES=false

for arg in "$@"; do
    case "$arg" in
        --hard) HARD=true ;;
        --yes|-y) ASSUME_YES=true ;;
        -h|--help)
            echo "Usage: $0 [--hard] [--yes]"
            echo "  --hard  also wipe portainer_data + module database volumes"
            echo "  --yes   skip the confirmation prompt"
            exit 0
            ;;
        *) echo "Unknown flag: $arg (see --help)"; exit 1 ;;
    esac
done

CORE_CONTAINERS="kafka kafka1 kafka2 kafka3 kafka-ui schema-registry python jupyterlab portainer"
MODULE_CONTAINERS="kafka-connect postgres-banking sqlserver-banking sqlserver-init prometheus grafana jmx-exporter m04-serialization-api m04-idempotent-api m04-dlt-consumer m05-streams-app"

echo "⚠  This will tear down the whole training environment:"
echo "   - containers: core stack (kafka, kafka-ui, schema-registry, python, jupyterlab, portainer)"
echo "   - containers: module services (connect, postgres, sqlserver, prometheus, grafana, m04/m05 apps)"
echo "   - volumes   : bhf-kafka kafka data (topics/messages wiped)"
echo "   - network   : bhf-kafka-network"
if [ "$HARD" = true ]; then
    echo "   - volumes   : portainer_data + postgres/sqlserver/grafana data (--hard)"
else
    echo "   (kept: portainer_data, images, infra/python + infra/notebooks content — use --hard to wipe DBs)"
fi
echo ""

if [ "$ASSUME_YES" = false ]; then
    read -r -p "Continue? [y/N] " answer
    case "$answer" in
        y|Y|yes|YES) ;;
        *) echo "Aborted."; exit 0 ;;
    esac
fi

# 1. Compose down for every stack variant (errors ignored — some may not exist)
echo "▸ docker compose down…"
for f in docker-compose.single-node.yml docker-compose.cluster.yml docker-compose.base.yml; do
    docker compose -p "$PROJECT_NAME" -f "$INFRA_DIR/$f" down --remove-orphans >/dev/null 2>&1 || true
done

# 2. Defensive container cleanup by fixed name
echo "▸ removing containers…"
removed=0
for c in $CORE_CONTAINERS $MODULE_CONTAINERS; do
    if docker ps -a --format '{{.Names}}' | grep -q "^${c}$"; then
        docker rm -f "$c" >/dev/null 2>&1 && removed=$((removed+1)) || true
    fi
done
echo "  ✔ $removed container(s) removed"

# 3. Volumes — kafka data always (clean slate), portainer/module DBs only with --hard
echo "▸ removing volumes…"
vols_removed=0
for v in $(docker volume ls -q --filter "name=${PROJECT_NAME}_kafka" 2>/dev/null); do
    docker volume rm "$v" >/dev/null 2>&1 && vols_removed=$((vols_removed+1)) || true
done
if [ "$HARD" = true ]; then
    for v in portainer_data postgres-banking-data sqlserver-banking-data grafana-data \
             $(docker volume ls -q --filter "name=postgres-banking" 2>/dev/null) \
             $(docker volume ls -q --filter "name=sqlserver-banking" 2>/dev/null) \
             $(docker volume ls -q --filter "name=grafana" 2>/dev/null); do
        docker volume rm "$v" >/dev/null 2>&1 && vols_removed=$((vols_removed+1)) || true
    done
fi
echo "  ✔ $vols_removed volume(s) removed"

# 4. Network
echo "▸ removing network…"
docker network rm bhf-kafka-network >/dev/null 2>&1 \
    && echo "  ✔ bhf-kafka-network removed" \
    || echo "  ℹ bhf-kafka-network absent or still in use"

echo ""
echo "✅ Environment cleaned. Start fresh with: ./scripts/up.sh"
[ "$HARD" = false ] && echo "   (portainer_data kept — Portainer admin account preserved)"
