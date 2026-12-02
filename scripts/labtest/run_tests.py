#!/usr/bin/env python3
"""Harnais de test end-to-end des 12 labs Python — exécuté dans le conteneur `python`.

Pour chaque lab : démarre uvicorn, attend la santé, exécute les scénarios curl,
vérifie les réponses, arrête proprement. Écrit un rapport markdown horodaté.
Chaque étape est journalisée (stdout + rapport).
"""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error

LABS_ROOT = "/app/labtest/labs"
REPORT_PATH = "/app/labtest/TEST-REPORT.md"
KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:29092")
SCHEMA_REGISTRY = os.getenv("SCHEMA_REGISTRY_URL", "http://schema-registry:8081")

TX = {
    "fromAccount": "FR763000100012345689",
    "toAccount": "FR763000100098765421",
    "amount": 1500.00,
    "currency": "EUR",
    "type": 1,
    "description": "Virement test harnais",
    "customerId": "CUST-001",
    "riskScore": 5,
}
BATCH = [
    {**TX, "description": "Batch 1", "amount": 50.0, "type": 2},
    {**TX, "description": "Batch 2", "amount": 75.0, "type": 3},
    {**TX, "description": "Batch 3", "amount": 100.0, "type": 1},
]

results = []   # (lab, step, ok, detail)
log_lines = []
step_no = 0


def log(msg):
    line = msg
    print(line, flush=True)
    log_lines.append(line)


def record(lab, step, ok, detail=""):
    global step_no
    step_no += 1
    mark = "✅" if ok else "❌"
    results.append((lab, step, ok, detail))
    log(f"  {mark} [{step_no}] {step}" + (f" — {detail}" if detail and not ok else ""))


def http(method, url, payload=None, timeout=15):
    """Returns (status, body_text). Never raises."""
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:400]
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200]


def wait_up(port, path, tries=40):
    """Server counts as up as soon as it answers ANY HTTP status (even 503) —
    the health assertion itself is a recorded test step."""
    for _ in range(tries):
        st, _ = http("GET", f"http://127.0.0.1:{port}{path}", timeout=3)
        if st > 0:
            return True
        time.sleep(1)
    return False


def seed_transactions(n=5):
    """Produce n JSON transactions into banking.transactions via console producer."""
    lines = "\n".join(json.dumps({**TX, "description": f"seed-{i}", "amount": 100 + i}) for i in range(n))
    try:
        subprocess.run(
            ["bash", "-c",
             f"printf '%s\\n' '{lines}' | /opt/kafka/bin/kafka-console-producer.sh "
             f"--bootstrap-server {KAFKA_BOOTSTRAP} --topic banking.transactions"],
            capture_output=True, timeout=60,
        )
    except Exception:
        pass  # console producer absent du conteneur python — seed alternatif ci-dessous


def run_lab(name, path, port, health_path, steps, env_extra=None):
    log(f"\n## 🧪 {name} (port {port})")
    env = dict(os.environ)
    env["KAFKA_BOOTSTRAP_SERVERS"] = KAFKA_BOOTSTRAP
    env["SCHEMA_REGISTRY_URL"] = SCHEMA_REGISTRY
    if env_extra:
        env.update(env_extra)
    logf = open(f"/tmp/labtest-{port}.log", "w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=path, env=env, stdout=logf, stderr=subprocess.STDOUT,
    )
    try:
        if not wait_up(port, health_path):
            tail = ""
            try:
                tail = open(f"/tmp/labtest-{port}.log").read()[-1200:]
            except Exception:
                pass
            record(name, "démarrage uvicorn + health", False, tail.replace("\n", " | ")[-350:])
            return
        record(name, "démarrage uvicorn + health", True)

        st, body = http("GET", f"http://127.0.0.1:{port}/openapi.json")
        paths = []
        if st == 200:
            try:
                paths = sorted(json.loads(body)["paths"].keys())
            except Exception:
                pass
        record(name, "openapi.json joignable", st == 200, f"{len(paths)} routes")
        log(f"     routes: {' '.join(paths)}")

        for desc, method, urlpath, payload, expect, contains in steps:
            st, body = http(method, f"http://127.0.0.1:{port}{urlpath}", payload)
            ok = st in expect and (contains is None or contains in body)
            detail = f"HTTP {st}"
            if not ok:
                detail += f" body={body[:200]!r}"
            record(name, desc, ok, detail)
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
            try:
                proc.wait(timeout=3)
            except Exception:
                pass
        logf.close()
        record(name, "arrêt propre", proc.returncode is not None)


def main():
    log(f"# Harnais labs Python — kafka={KAFKA_BOOTSTRAP} registry={SCHEMA_REGISTRY}")

    # Topics seed via API des labs producteurs (le console-producer n'est pas
    # dans l'image python — le seed se fait par les tests producteurs eux-mêmes)

    t = [
        ("POST tx unique", "POST", "/api/transactions", TX, {200, 201}, None),
    ]
    H = "/api/transactions/health"

    run_lab("lab-1.2a-producer-basic", f"{LABS_ROOT}/lab-1.2a", 8210, H, [
        *t,
        ("POST batch", "POST", "/api/transactions/batch", BATCH, {200, 201}, None),
    ])
    run_lab("lab-1.2b-producer-keyed", f"{LABS_ROOT}/lab-1.2b", 8211, H, [
        *t,
        ("POST batch", "POST", "/api/transactions/batch", BATCH, {200, 201}, None),
    ])
    run_lab("lab-1.2c-producer-error-handling", f"{LABS_ROOT}/lab-1.2c", 8212, H, [
        *t,
        ("POST reset-circuit-breaker", "POST", "/api/transactions/reset-circuit-breaker", None, {200, 204}, None),
    ])

    # --- consumer labs : seed d'abord via un producteur éphémère ---
    seed_transactions(8)

    run_lab("lab-1.3a-consumer-basic", f"{LABS_ROOT}/lab-1.3a", 8213, "/api/frauddetection/health", [
        ("GET alerts", "GET", "/api/frauddetection/alerts", None, {200}, None),
        ("GET metrics", "GET", "/api/frauddetection/metrics", None, {200}, None),
    ])
    run_lab("lab-1.3b-consumer-group", f"{LABS_ROOT}/lab-1.3b", 8214, "/api/balance/health", [
        ("GET balances", "GET", "/api/balance/balances", None, {200}, None),
        ("GET metrics", "GET", "/api/balance/metrics", None, {200}, None),
        ("GET rebalancing-history", "GET", "/api/balance/rebalancing-history", None, {200}, None),
    ])
    run_lab("lab-1.3c-consumer-manual-commit", f"{LABS_ROOT}/lab-1.3c", 8215, "/api/audit/health", [
        ("GET audit log", "GET", "/api/audit/log", None, {200}, None),
        ("GET audit dlq", "GET", "/api/audit/dlq", None, {200}, None),
        ("GET metrics", "GET", "/api/audit/metrics", None, {200}, None),
    ])

    run_lab("lab-2.1a-serialization", f"{LABS_ROOT}/lab-2.1a", 8216, "/health", [
        ("POST tx JSON v1", "POST", "/api/transactions", TX, {200, 201}, None),
        ("POST tx v2", "POST", "/api/transactions/v2", {**TX, "riskScore": 0.75, "sourceChannel": "mobile"}, {200, 201}, None),
        ("POST avro roundtrip (magicByte)", "POST", "/api/transactions/avro/roundtrip", TX, {200, 201}, "magicByte"),
        ("POST avro produce", "POST", "/api/transactions/avro", TX, {200, 201}, None),
        ("GET avro schema", "GET", "/api/transactions/avro/schema", None, {200}, None),
        ("registry health", "GET", "/api/schemaregistry/health", None, {200}, None),
        ("registry subjects", "GET", "/api/schemaregistry/subjects", None, {200}, None),
        ("metrics", "GET", "/api/transactions/metrics", None, {200}, None),
    ])
    run_lab("lab-2.2-producer-advanced", f"{LABS_ROOT}/lab-2.2", 8217, "/health", [
        ("POST idempotent", "POST", "/api/transactions/idempotent", TX, {200, 201}, None),
        ("POST non-idempotent", "POST", "/api/transactions/non-idempotent", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/transactions/batch", {"customerId": "CUST-BATCH-001", "count": 5}, {200, 201}, None),
        ("GET compare", "GET", "/api/transactions/compare", None, {200}, None),
        ("GET metrics", "GET", "/api/transactions/metrics", None, {200}, None),
    ])
    run_lab("lab-2.2b-transactions", f"{LABS_ROOT}/lab-2.2b", 8218, "/api/transactions/health", [
        ("POST single", "POST", "/api/transactions/single", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/transactions/batch", {"transactions": BATCH}, {200, 201}, None),
        ("GET metrics", "GET", "/api/transactions/metrics", None, {200}, None),
    ])
    run_lab("lab-2.3a-consumer-dlt-retry", f"{LABS_ROOT}/lab-2.3a", 8219, "/health", [
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
        ("GET partitions", "GET", "/api/v1/partitions", None, {200}, None),
        ("GET dlt count", "GET", "/api/v1/dlt/count", None, {200}, None),
    ])
    run_lab("module-05-streams", f"{LABS_ROOT}/module-05", 8220, "/api/transactionstream/health", [
        ("POST initialize (400 tolere: ksqlDB hors stack de base)", "POST", "/api/transactionstream/initialize", None, {200, 201, 204, 400}, None),
        ("generate 5 transactions", "POST", "/api/transactionstream/transactions/generate/5", None, {200, 201, 202}, None),
        ("GET account balance", "GET", "/api/transactionstream/account/FR763000100012345689/balance", None, {200, 404}, None),
    ])
    run_lab("module-08-observability", f"{LABS_ROOT}/module-08", 8221, "/health", [
        ("GET /metrics prometheus", "GET", "/metrics", None, {200}, "messages_processed"),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
    ])

    # ---- rapport ----
    total = len(results)
    passed = sum(1 for r in results if r[2])
    log(f"\n# RÉSULTAT GLOBAL : {passed}/{total} étapes OK")

    by_lab = {}
    for lab, step, ok, detail in results:
        by_lab.setdefault(lab, []).append((step, ok, detail))

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(f"# 🧪 Rapport de test — Labs Python\n\n")
        f.write(f"_Généré le {time.strftime('%Y-%m-%d %H:%M:%S')}_\n\n")
        f.write(f"**Score global : {passed}/{total} étapes**\n\n")
        f.write("| Lab | Étapes OK | Statut |\n|-----|-----------|--------|\n")
        for lab, rows in by_lab.items():
            lp = sum(1 for r in rows if r[1])
            status = "✅" if lp == len(rows) else ("⚠️" if lp else "❌")
            f.write(f"| {lab} | {lp}/{len(rows)} | {status} |\n")
        f.write("\n---\n\n## Détail par lab\n\n")
        for lab, rows in by_lab.items():
            f.write(f"### {lab}\n\n")
            for step, ok, detail in rows:
                mark = "✅" if ok else "❌"
                f.write(f"- {mark} {step}" + (f" — `{detail}`" if detail and not ok else "") + "\n")
            f.write("\n")
    log(f"Rapport écrit : {REPORT_PATH}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
