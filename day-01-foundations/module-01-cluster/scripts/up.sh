#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SINGLE_NODE_FILE="$ROOT_DIR/infra/docker-compose.single-node.yml"
CLUSTER_FILE="$ROOT_DIR/infra/docker-compose.cluster.yml"
PROJECT_NAME="bhf-kafka"

# Check for existing containers that would conflict
container_conflict() {
    local container=$1
    if docker ps -a --format '{{.Names}}' | grep -q "^${container}$"; then
        echo "Error: Container '${container}' already exists."
        echo "Run './scripts/down.sh' first to clean up, or remove it manually:"
        echo "  docker rm -f ${container}"
        exit 1
    fi
}

# Wait until a container is healthy (or running if it has no healthcheck)
wait_ready() {
    local name=$1
    for i in $(seq 1 60); do
        local st hl
        st=$(docker inspect -f '{{.State.Status}}' "$name" 2>/dev/null || echo "missing")
        hl=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$name" 2>/dev/null || echo "none")
        if [ "$hl" = "healthy" ] || { [ "$hl" = "none" ] && [ "$st" = "running" ]; }; then
            echo "  ✔ $name ready"
            return 0
        fi
        sleep 5
    done
    echo "  ⚠ $name not ready after 5 min (check: docker logs $name)"
    return 1
}

# Parse command line arguments
MODE=${1:-single-node}

if [ "$MODE" = "cluster" ]; then
    COMPOSE_FILE="$CLUSTER_FILE"
    CONTAINERS="kafka1 kafka2 kafka3 kafka-ui schema-registry python jupyterlab"
    WAIT_FOR="kafka1 kafka2 kafka3 kafka-ui schema-registry jupyterlab"
    echo "Starting Kafka KRaft CLUSTER (3 nodes)..."
elif [ "$MODE" = "single-node" ]; then
    COMPOSE_FILE="$SINGLE_NODE_FILE"
    CONTAINERS="kafka kafka-ui schema-registry python jupyterlab"
    WAIT_FOR="kafka kafka-ui schema-registry jupyterlab"
    echo "Starting Kafka KRaft SINGLE NODE..."
else
    echo "Usage: $0 [single-node|cluster]"
    echo "  single-node: Default mode, one Kafka broker (faster, less resources)"
    echo "  cluster:     Three Kafka brokers (full KRaft quorum, more realistic)"
    exit 1
fi

# ── Bascule automatique : si l'AUTRE stack tourne, l'arrêter d'abord ──────
# Les deux modes publient les mêmes ports (9092/8090/8081) et utilisent des
# noms de conteneurs distincts — on détecte le mode concurrent par ses brokers.
if [ "$MODE" = "cluster" ]; then
    OTHER_BROKERS="kafka"
    OTHER_COMPOSE="$SINGLE_NODE_FILE"
    OTHER_LABEL="single-node"
else
    OTHER_BROKERS="kafka1"
    OTHER_COMPOSE="$CLUSTER_FILE"
    OTHER_LABEL="cluster"
fi

switching=0
for b in $OTHER_BROKERS; do
    if docker ps --format '{{.Names}}' | grep -qx "$b"; then
        switching=1
    fi
done

if [ "$switching" = "1" ]; then
    echo "🔀 bascule détectée — arrêt propre de la stack $OTHER_LABEL…"
    docker compose -p "$PROJECT_NAME" -f "$OTHER_COMPOSE" down --remove-orphans 2>/dev/null || true
    for v in $(docker volume ls -q --filter "name=${PROJECT_NAME}_kafka"); do
        docker volume rm "$v" >/dev/null 2>&1 || true
    done
    echo "   ✔ arrêtée — données kafka remises à zéro (clean slate, comme down.sh)"
    echo ""
fi

# ── Redémarrage idempotent : si le mode demandé tourne déjà ────────────
# up.sh signifie "je veux cette stack, point final" — pas "erreur si elle
# existe". On arrête proprement l'existant avant de repartir.
FIRST_CONTAINER="${CONTAINERS%% *}"
if docker ps --format '{{.Names}}' | grep -qx "$FIRST_CONTAINER"; then
    echo "🔁 la stack $MODE tourne déjà — redémarrage propre…"
    docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" down --remove-orphans 2>/dev/null || true
    for v in $(docker volume ls -q --filter "name=${PROJECT_NAME}_kafka"); do
        docker volume rm "$v" >/dev/null 2>&1 || true
    done
    echo "   ✔ arrêtée — redémarrage sur données fraîches"
    echo ""
fi

# Check for conflicts before starting (Portainer excluded - persistent, shared with base stack)
echo "Checking for existing containers..."
for container in $CONTAINERS; do
    container_conflict "$container"
done

# Pre-create bind-mount dirs as the current user — otherwise Docker
# creates them as root:root and JupyterLab can't write into work/
mkdir -p "$ROOT_DIR/infra/python" "$ROOT_DIR/infra/notebooks"

# Portainer data lives in an external volume so `down -v` doesn't wipe it
docker volume create portainer_data >/dev/null

# Start the selected mode
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" up -d

# Wait for the Kafka-side services (tools without healthcheck count as ready when running)
echo "Waiting for services to be ready..."
for c in $WAIT_FOR; do
    wait_ready "$c" || true
done

echo ""
echo "✅ Kafka KRaft $MODE is ready!"
echo ""
echo "URLs :"
echo "  Kafka UI        : http://localhost:8090"
echo "  Schema Registry : http://localhost:8081"
echo "  JupyterLab      : http://localhost:8888/lab?token=kafka-lab"
echo "  Portainer       : https://localhost:9443"
echo ""
echo "Broker endpoints :"
if [ "$MODE" = "cluster" ]; then
    echo "  kafka1: localhost:9092   kafka2: localhost:9093   kafka3: localhost:9094"
    echo "  (containers) kafka1:29092 kafka2:29093 kafka3:29094"
else
    echo "  host       : localhost:9092"
    echo "  containers : kafka:29092"
fi
