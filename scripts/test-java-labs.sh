#!/usr/bin/env bash
# Test end-to-end des labs Java (Spring Boot) — 12 apps contre le vrai cluster.
#
# Architecture : conteneur éphémère java-labtest (maven:3.9-eclipse-temurin-17)
# sur le réseau du cluster. Les sources sont copiées (sans target/), buildées
# avec mvn package, puis chaque jar Spring Boot est exercé par le runner
# python embarqué. Cache Maven persistant dans un volume docker.
#
# Usage :  bash scripts/test-java-labs.sh
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="java-labtest"
IMAGE="maven:3.9-eclipse-temurin-17"
M2_VOLUME="java-labtest-m2"

echo "═══════════════════════════════════════════════════════"
echo "  🧪 Test end-to-end des labs Java — $(date '+%Y-%m-%d %H:%M:%S')"
echo "═══════════════════════════════════════════════════════"

step() { echo "▸ $1"; }
ok()   { echo "  ✔ $1"; }
err()  { echo "  ✘ $1"; }

# ── [0/6] Vérification de la stack ─────────────────────────────────────────
step "[0/6] Vérification de la stack…"
missing=0
for c in kafka schema-registry; do
    if ! docker ps --format '{{.Names}}' | grep -qx "$c"; then
        err "conteneur '$c' absent — lancez d'abord up.sh"
        missing=1
    fi
done
[ "$missing" = "1" ] && exit 1
ok "kafka, schema-registry en cours d'exécution"

NETWORK=$(docker inspect kafka --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}' | grep -v '^$' | head -1)
ok "réseau : $NETWORK"

# ── [1/6] Image + conteneur ────────────────────────────────────────────────
step "[1/6] Préparation du conteneur java-labtest…"
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "  ⏳ pull de $IMAGE (~500 Mo, une seule fois)…"
    docker pull "$IMAGE" >/dev/null || { err "pull impossible"; exit 1; }
fi

docker rm -f "$CONTAINER" >/dev/null 2>&1
docker volume create "$M2_VOLUME" >/dev/null
docker run -d --name "$CONTAINER" \
    --network "$NETWORK" \
    -v "$M2_VOLUME":/root/.m2 \
    "$IMAGE" sleep infinity >/dev/null || { err "création conteneur impossible"; exit 1; }
ok "conteneur démarré (cache Maven persistant : $M2_VOLUME)"

cleanup() {
    docker rm -f "$CONTAINER" >/dev/null 2>&1
}
trap cleanup EXIT

# ── [2/6] python3 dans le conteneur ────────────────────────────────────────
step "[2/6] Vérification de python3 dans le conteneur…"
if ! docker exec "$CONTAINER" python3 --version >/dev/null 2>&1; then
    echo "  ⏳ installation de python3 (une fois, ~30 s)…"
    docker exec "$CONTAINER" bash -c "apt-get update -qq && apt-get install -y -qq python3 >/dev/null" \
        || { err "installation python3 impossible"; exit 1; }
fi
ok "python3 disponible"

# ── [3/6] Copie des sources (sans target/) ─────────────────────────────────
step "[3/6] Copie des sources Java dans le conteneur…"
docker exec "$CONTAINER" bash -c "rm -rf /src /labtest && mkdir -p /src /labtest"
PROJECT_DIRS="
day-01-foundations/module-02-producer/lab-1.2a-producer-basic/java
day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/java
day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/java
day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/java
day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/java
day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/java
day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/java
day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/java
day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/java
day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/java
day-03-integration/module-05-kafka-streams-ksqldb/java
day-03-integration/module-08-observability/java
"
tar cf - -C "$REPO_ROOT" --exclude='target' $PROJECT_DIRS \
    | docker exec -i "$CONTAINER" tar xf - -C /src
docker cp "$REPO_ROOT/scripts/labtest/run_tests_java.py" "$CONTAINER":/labtest/
ok "sources copiées"

# ── [4/6] Build + tests ────────────────────────────────────────────────────
step "[4/6] Build + exécution des tests (premier run : téléchargement deps Maven, long)…"
echo "───────────────────────────────────────────────────────"
docker exec "$CONTAINER" python3 /labtest/run_tests_java.py
rc=$?
echo "───────────────────────────────────────────────────────"

# ── [5/6] Rapport ──────────────────────────────────────────────────────────
step "[5/6] Rapport"
if docker exec "$CONTAINER" test -f /labtest/TEST-REPORT-JAVA.md 2>/dev/null; then
    mkdir -p "$REPO_ROOT/docs"
    docker cp "$CONTAINER":/labtest/TEST-REPORT-JAVA.md "$REPO_ROOT/docs/TEST-REPORT-JAVA.md" 2>/dev/null \
        && ok "copié dans docs/TEST-REPORT-JAVA.md"
    echo ""
    grep -E "Score global|RÉSULTAT" "$REPO_ROOT/docs/TEST-REPORT-JAVA.md" | head -2
    sed -n '/^| lab-\|^| module-/p' "$REPO_ROOT/docs/TEST-REPORT-JAVA.md" | head -15
else
    err "rapport introuvable"
fi

echo ""
if [ "$rc" = "0" ]; then
    echo "✅ Tous les labs Java passent"
else
    echo "⚠ Certains tests ont échoué — voir le rapport docs/TEST-REPORT-JAVA.md"
fi
exit $rc
