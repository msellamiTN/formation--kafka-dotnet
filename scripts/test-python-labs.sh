#!/usr/bin/env bash
#
# test-python-labs.sh — Test end-to-end des 12 labs Python.
#
# Principe : tout s'exécute dans le conteneur `python` de la stack (pas de
# venv/pip à installer sur l'hôte). Les labs sont copiés dans le volume
# partagé infra/python/labtest/, les dépendances installées une fois dans
# le conteneur, puis chaque app FastAPI est démarrée, testée endpoint par
# endpoint, et arrêtée. Rapport markdown : infra/python/labtest/TEST-REPORT.md
#
# Prérequis : stack démarrée (./scripts/up.sh) — kafka + schema-registry.
#
# Usage : bash scripts/test-python-labs.sh
#
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SHARED="$REPO_ROOT/day-01-foundations/module-01-cluster/infra/python"
STAGE="$SHARED/labtest"
INFRA_COMPOSE="$REPO_ROOT/day-01-foundations/module-01-cluster/infra/docker-compose.single-node.yml"

echo "═══════════════════════════════════════════════════════"
echo "  🧪 Test end-to-end des labs Python — $(date '+%F %T')"
echo "═══════════════════════════════════════════════════════"

# ── Étape 0 : prérequis ──────────────────────────────────
echo "▸ [0/5] Vérification de la stack…"
missing=0
for c in kafka python schema-registry; do
    if ! docker ps --format '{{.Names}}' | grep -q "^${c}$"; then
        echo "  ✘ conteneur '$c' absent — démarrez la stack : ./scripts/up.sh"
        missing=1
    fi
done
[ "$missing" = 1 ] && exit 1
echo "  ✔ kafka, python, schema-registry en cours d'exécution"

if ! docker ps --format '{{.Names}}' | grep -q '^python$'; then
    echo "  ✘ Le conteneur 'python' (docker-compose.single-node.yml) est requis."
    exit 1
fi

# ── Étape 1 : préparation du dossier partagé ─────────────
echo "▸ [1/5] Copie des labs dans infra/python/labtest/ …"
# Cleanup via le conteneur (root) — les __pycache__ créés par python sont
# root-owned et un rm côté hôte échoue, ce qui provoquait ensuite un
# nesting app/app au cp -r (cause du "Could not import module app.main").
docker exec -u root python rm -rf /app/labtest 2>/dev/null || rm -rf "$STAGE" 2>/dev/null || true
mkdir -p "$STAGE/labs"

copy_lab() {  # $1 = short name, $2 = lab python dir
    if [ ! -f "$REPO_ROOT/$2/app/main.py" ]; then
        echo "  ✘ $1 : $2/app/main.py introuvable"
        return 1
    fi
    mkdir -p "$STAGE/labs/$1"
    cp -r "$REPO_ROOT/$2/app" "$STAGE/labs/$1/app"
    echo "  ✔ $1"
}

copy_lab lab-1.2a day-01-foundations/module-02-producer/lab-1.2a-producer-basic/python
copy_lab lab-1.2b day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/python
copy_lab lab-1.2c day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/python
copy_lab lab-1.3a day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/python
copy_lab lab-1.3b day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/python
copy_lab lab-1.3c day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/python
copy_lab lab-2.1a day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/python
copy_lab lab-2.2  day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/python
copy_lab lab-2.2b day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/python
copy_lab lab-2.3a day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/python
copy_lab module-05 day-03-integration/module-05-kafka-streams-ksqldb/python
copy_lab module-08 day-03-integration/module-08-observability/python

cp "$REPO_ROOT/scripts/labtest/run_tests.py" "$STAGE/run_tests.py"

# ── Étape 2 : dépendances dans le conteneur python ───────
echo "▸ [2/5] Installation des dépendances dans le conteneur python (une fois)…"
# Versions pinnées — identiques aux requirements.txt des labs (un unpinned
# confluent-kafka casse le schema-registry client de lab-2.1a)
DEPS="fastapi==0.115.6 uvicorn==0.32.1 confluent-kafka==2.8.0 pydantic==2.10.4 httpx==0.28.1 fastavro==1.9.7 requests==2.32.3 attrs==24.2.0 cachetools==5.5.0 avro==1.12.0 prometheus-client==0.21.1 opentelemetry-sdk==1.29.0 opentelemetry-exporter-otlp-proto-http==1.29.0"
if ! docker exec python pip install --quiet --no-input $DEPS 2>/tmp/labtest-pip.err; then
    echo "  ⚠ installation complète échouée — tentative dépendances cœur seules"
    tail -3 /tmp/labtest-pip.err | sed 's/^/    /'
    docker exec python pip install --quiet --no-input "fastapi==0.115.6" "uvicorn==0.32.1" "confluent-kafka==2.8.0" "pydantic==2.10.4" "httpx==0.28.1" "fastavro==1.9.7" "requests==2.32.3" "attrs==24.2.0" "cachetools==5.5.0" "avro==1.12.0" 2>/dev/null \
        && echo "  ✔ cœur installé (module-08 risque d'échouer sans opentelemetry)" \
        || { echo "  ✘ pip install impossible"; exit 1; }
else
    echo "  ✔ dépendances installées"
fi

# ── Étape 3 : seed de messages pour les consumers ────────
echo "▸ [3/5] Seed de 8 transactions dans banking.transactions…"
SEED=''
for i in 1 2 3 4 5 6 7 8; do
    SEED="${SEED}{\"fromAccount\":\"FR763000100012345689\",\"toAccount\":\"FR763000100098765421\",\"amount\":$((100+i)).0,\"currency\":\"EUR\",\"type\":1,\"description\":\"seed-$i\",\"customerId\":\"CUST-001\"}\n"
done
printf '%b' "$SEED" | docker exec -i kafka /opt/kafka/bin/kafka-console-producer.sh \
    --bootstrap-server localhost:9092 --topic banking.transactions >/dev/null 2>&1 \
    && echo "  ✔ 8 messages produits" || echo "  ⚠ seed échoué (les tests consumers valideront les endpoints seuls)"

# ── Étape 4 : exécution du harnais ───────────────────────
echo "▸ [4/5] Exécution des tests (12 labs)…"
echo "───────────────────────────────────────────────────────"
docker exec -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
            -e SCHEMA_REGISTRY_URL=http://schema-registry:8081 \
            -e PYTHONDONTWRITEBYTECODE=1 \
            python python3 /app/labtest/run_tests.py
RC=$?
echo "───────────────────────────────────────────────────────"

# ── Étape 5 : rapport ────────────────────────────────────
echo "▸ [5/5] Rapport"
if [ -f "$STAGE/TEST-REPORT.md" ]; then
    cp "$STAGE/TEST-REPORT.md" "$REPO_ROOT/docs/TEST-REPORT.md" 2>/dev/null || true
    echo "  ✔ $STAGE/TEST-REPORT.md"
    echo "  ✔ copié dans docs/TEST-REPORT.md"
    echo ""
    grep -E "Score global|module|lab-1|lab-2" "$STAGE/TEST-REPORT.md" | head -20
else
    echo "  ✘ rapport non généré — voir logs ci-dessus"
fi

echo ""
[ "$RC" = 0 ] && echo "✅ Tous les labs passent" || echo "⚠ Certains tests ont échoué — voir le rapport"
exit "$RC"
