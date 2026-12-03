#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SINGLE_NODE_FILE="$ROOT_DIR/infra/docker-compose.single-node.yml"
CLUSTER_FILE="$ROOT_DIR/infra/docker-compose.cluster.yml"
PROJECT_NAME="bhf-kafka"

# Parse command line arguments
MODE=${1:-single-node}

if [ "$MODE" = "cluster" ]; then
    COMPOSE_FILE="$CLUSTER_FILE"
    CONTAINERS="kafka1 kafka2 kafka3 kafka-ui schema-registry python jupyterlab"
    echo "Stopping Kafka KRaft CLUSTER..."
elif [ "$MODE" = "single-node" ]; then
    COMPOSE_FILE="$SINGLE_NODE_FILE"
    CONTAINERS="kafka kafka-ui schema-registry python jupyterlab"
    echo "Stopping Kafka KRaft SINGLE NODE..."
elif [ "$MODE" = "all" ]; then
    echo "Stopping BOTH stacks..."
    "$0" single-node
    "$0" cluster
    echo "✅ Tout est arrêté."
    exit 0
else
    echo "Usage: $0 [single-node|cluster|all]"
    echo "  single-node: Stop single node setup"
    echo "  cluster:     Stop 3-node cluster setup"
    echo "  all:         Stop both"
    exit 1
fi

# Bring down the stack
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" down --remove-orphans

# Wipe Kafka data for a clean slate on next up — portainer_data survives
# (named volume, keeps your admin account across up/down cycles)
for v in $(docker volume ls -q --filter "name=${PROJECT_NAME}_kafka"); do
    docker volume rm "$v" >/dev/null 2>&1 || true
done

# Defensive cleanup for fixed container names (Portainer excluded - persistent)
for container in $CONTAINERS; do
    docker rm -f "$container" 2>/dev/null || true
done

echo "✅ Kafka KRaft $MODE stopped and cleaned up!"
