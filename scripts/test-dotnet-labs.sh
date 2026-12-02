#!/usr/bin/env bash
# Test end-to-end des labs .NET — 13 APIs ASP.NET contre le vrai cluster Kafka.
#
# Architecture : conteneur éphémère dotnet-labtest (mcr.microsoft.com/dotnet/sdk:8.0)
# sur le réseau du cluster. Les sources sont copiées (sans bin/obj) dans le
# conteneur, publiées une fois chacune, puis chaque API est exercée par le
# runner python embarqué (mêmes steps que le harnais Python = test de parité).
#
# Usage :  bash scripts/test-dotnet-labs.sh
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="dotnet-labtest"
IMAGE="mcr.microsoft.com/dotnet/sdk:8.0"
NUGET_VOLUME="dotnet-labtest-nuget"

echo "═══════════════════════════════════════════════════════"
echo "  🧪 Test end-to-end des labs .NET — $(date '+%Y-%m-%d %H:%M:%S')"
echo "═══════════════════════════════════════════════════════"

step() { echo "▸ $1"; }
ok()   { echo "  ✔ $1"; }
err()  { echo "  ✘ $1"; }

# ── [0/7] Vérification de la stack ─────────────────────────────────────────
step "[0/7] Vérification de la stack…"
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

# ── [1/7] Image + conteneur ────────────────────────────────────────────────
step "[1/7] Préparation du conteneur dotnet-labtest…"
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "  ⏳ pull de $IMAGE (~800 Mo, une seule fois)…"
    docker pull "$IMAGE" >/dev/null || { err "pull impossible"; exit 1; }
fi

docker rm -f "$CONTAINER" >/dev/null 2>&1
docker volume create "$NUGET_VOLUME" >/dev/null
docker run -d --name "$CONTAINER" \
    --network "$NETWORK" \
    -v "$NUGET_VOLUME":/root/.nuget \
    "$IMAGE" sleep infinity >/dev/null || { err "création conteneur impossible"; exit 1; }
ok "conteneur démarré (cache NuGet persistant : $NUGET_VOLUME)"

cleanup() {
    docker rm -f "$CONTAINER" >/dev/null 2>&1
}
trap cleanup EXIT

# ── [2/7] python3 dans le conteneur ────────────────────────────────────────
step "[2/7] Vérification de python3 dans le conteneur…"
if ! docker exec "$CONTAINER" python3 --version >/dev/null 2>&1; then
    echo "  ⏳ installation de python3 (une fois, ~30 s)…"
    docker exec "$CONTAINER" bash -c "apt-get update -qq && apt-get install -y -qq python3 >/dev/null" \
        || { err "installation python3 impossible"; exit 1; }
fi
ok "python3 disponible"

# ── [3/7] Copie des sources (sans bin/obj) ─────────────────────────────────
step "[3/7] Copie des sources .NET dans le conteneur…"
docker exec "$CONTAINER" bash -c "rm -rf /src /build /labtest && mkdir -p /src /build /labtest"
PROJECT_DIRS="
day-01-foundations/module-02-producer/lab-1.2a-producer-basic/EBankingProducerAPI
day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/EBankingKeyedProducerAPI
day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/EBankingResilientProducerAPI
day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/EBankingFraudDetectionAPI
day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/EBankingBalanceAPI
day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/EBankingAuditAPI
day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/dotnet
day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/dotnet
day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/dotnet
day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/dotnet
day-03-integration/module-05-kafka-streams-ksqldb/dotnet/M05StreamsApi
day-03-integration/module-05-kafka-streams-ksqldb/dotnet/BankingKsqlDBLab
day-03-integration/module-08-observability/dotnet
"
tar cf - -C "$REPO_ROOT" \
    --exclude='bin' --exclude='obj' --exclude='publish' \
    $PROJECT_DIRS \
    | docker exec -i "$CONTAINER" tar xf - -C /src
docker cp "$REPO_ROOT/scripts/labtest/run_tests_dotnet.py" "$CONTAINER":/labtest/
ok "sources copiées"

# ── [4/7] Build + tests ────────────────────────────────────────────────────
step "[4/7] Build + exécution des tests (premier run : restore NuGet, plusieurs minutes)…"
echo "───────────────────────────────────────────────────────"
docker exec "$CONTAINER" python3 /labtest/run_tests_dotnet.py
rc=$?
echo "───────────────────────────────────────────────────────"

# ── [5/7] Rapport ──────────────────────────────────────────────────────────
step "[5/7] Rapport"
if docker exec "$CONTAINER" test -f /labtest/TEST-REPORT-DOTNET.md; then
    mkdir -p "$REPO_ROOT/docs"
    docker cp "$CONTAINER":/labtest/TEST-REPORT-DOTNET.md "$REPO_ROOT/docs/TEST-REPORT-DOTNET.md" 2>/dev/null \
        && ok "copié dans docs/TEST-REPORT-DOTNET.md"
    echo ""
    grep -E "Score global|RÉSULTAT" "$REPO_ROOT/docs/TEST-REPORT-DOTNET.md" | head -2
    sed -n '/^| lab-\|^| module-/p' "$REPO_ROOT/docs/TEST-REPORT-DOTNET.md" | head -15
else
    err "rapport introuvable"
fi

# ── [6/7] synthèse ─────────────────────────────────────────────────────────
echo ""
if [ "$rc" = "0" ]; then
    echo "✅ Tous les labs .NET passent"
else
    echo "⚠ Certains tests ont échoué — voir le rapport docs/TEST-REPORT-DOTNET.md"
fi
exit $rc
