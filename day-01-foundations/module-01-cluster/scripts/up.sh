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

wipe_kafka_data() {
    for v in $(docker volume ls -q --filter "name=${PROJECT_NAME}_kafka"); do
        docker volume rm "$v" >/dev/null 2>&1 || true
    done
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
    WAIT_FOR="kafka kafka-ui schema-registry python jupyterlab"
    echo "Starting Kafka KRaft SINGLE NODE..."
else
    echo "Usage: $0 [single-node|cluster]"
    echo "  single-node: Default mode, one Kafka broker (faster, less resources)"
    echo "  cluster:     Three Kafka brokers (full KRaft quorum, more realistic)"
    exit 1
fi

# ── Détection des restes de stack — dans TOUS les états (running ET stoppés) ──
# Un conteneur stoppé (docker kill en atelier, crash, reboot) bloque le compose
# exactement comme un running. docker ps -a est donc obligatoire partout.
single_leftover=0
cluster_leftover=0
docker ps -a --format '{{.Names}}' | grep -qx "kafka"  && single_leftover=1 || true
for b in kafka1 kafka2 kafka3; do
    docker ps -a --format '{{.Names}}' | grep -qx "$b" && cluster_leftover=1 || true
done

# ── Cas 1 : l'AUTRE mode traîne → bascule ──
if [ "$MODE" = "cluster" ] && [ "$single_leftover" = "1" ]; then
    echo "🔀 bascule détectée — arrêt propre de la stack single-node…"
    docker compose -p "$PROJECT_NAME" -f "$SINGLE_NODE_FILE" down --remove-orphans 2>/dev/null || true
    wipe_kafka_data
    echo "   ✔ arrêtée — données kafka remises à zéro (clean slate, comme down.sh)"
    echo ""
fi
if [ "$MODE" = "single-node" ] && [ "$cluster_leftover" = "1" ]; then
    echo "🔀 bascule détectée — arrêt propre de la stack cluster…"
    docker compose -p "$PROJECT_NAME" -f "$CLUSTER_FILE" down --remove-orphans 2>/dev/null || true
    wipe_kafka_data
    echo "   ✔ arrêtée — données kafka remises à zéro (clean slate, comme down.sh)"
    echo ""
fi

# ── Cas 2 : le mode demandé tourne (même partiellement) → redémarrage idempotent ──
# up.sh signifie "je veux cette stack, point final" — pas "erreur si elle existe".
# Un reste partiel (ex: kafka2 tué dans l'atelier de tolérance de panne) déclenche
# aussi le redémarrage propre.
if { [ "$MODE" = "cluster" ] && [ "$cluster_leftover" = "1" ]; } || \
   { [ "$MODE" = "single-node" ] && [ "$single_leftover" = "1" ]; }; then
    echo "🔁 la stack $MODE existe déjà — redémarrage propre…"
    docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" down --remove-orphans 2>/dev/null || true
    # suppression défensive : les conteneurs stoppés hors projet compose
    for c in $CONTAINERS; do
        docker rm -f "$c" 2>/dev/null || true
    done
    wipe_kafka_data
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
  echo "  Conduktor Console: http://localhost:8082"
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
