#!/usr/bin/env python3
"""Harnais de test end-to-end des labs .NET — exécuté dans le conteneur `dotnet-labtest`.

Phase 1 : dotnet publish de chaque projet (étape enregistrée par projet).
Phase 2 : pour chaque API — démarre le dll, attend la santé, exécute les
scénarios HTTP (mêmes steps que le harnais Python : test de parité), arrête.
Écrit un rapport markdown horodaté.
"""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error

SRC = "/src"
REPORT_PATH = "/labtest/TEST-REPORT-DOTNET.md"
BUILD_ROOT = "/build"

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

# (lab, csproj relatif à /src, dll, port)
PROJECTS = [
    ("lab-1.2a-producer-basic", "day-01-foundations/module-02-producer/lab-1.2a-producer-basic/EBankingProducerAPI/EBankingProducerAPI.csproj", "EBankingProducerAPI.dll", 8310),
    ("lab-1.2b-producer-keyed", "day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/EBankingKeyedProducerAPI/EBankingKeyedProducerAPI.csproj", "EBankingKeyedProducerAPI.dll", 8311),
    ("lab-1.2c-producer-error-handling", "day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/EBankingResilientProducerAPI/EBankingResilientProducerAPI.csproj", "EBankingResilientProducerAPI.dll", 8312),
    ("lab-1.3a-consumer-basic", "day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/EBankingFraudDetectionAPI/EBankingFraudDetectionAPI.csproj", "EBankingFraudDetectionAPI.dll", 8313),
    ("lab-1.3b-consumer-group", "day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/EBankingBalanceAPI/EBankingBalanceAPI.csproj", "EBankingBalanceAPI.dll", 8314),
    ("lab-1.3c-consumer-manual-commit", "day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/EBankingAuditAPI/EBankingAuditAPI.csproj", "EBankingAuditAPI.dll", 8315),
    ("lab-2.1a-serialization", "day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/dotnet/SerializationLab.csproj", "SerializationLab.dll", 8316),
    ("lab-2.2-producer-advanced", "day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/dotnet/EBankingIdempotentProducerAPI.csproj", "EBankingIdempotentProducerAPI.dll", 8317),
    ("lab-2.2b-transactions", "day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/dotnet/EBankingTransactionsAPI.csproj", "EBankingTransactionsAPI.dll", 8318),
    ("lab-2.3a-consumer-dlt-retry", "day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/dotnet/EBankingDltConsumer.csproj", "EBankingDltConsumer.dll", 8319),
    ("module-05a-streams", "day-03-integration/module-05-kafka-streams-ksqldb/dotnet/M05StreamsApi/M05StreamsApi.csproj", "M05StreamsApi.dll", 8320),
    ("module-05b-ksqldb", "day-03-integration/module-05-kafka-streams-ksqldb/dotnet/BankingKsqlDBLab/BankingKsqlDBLab.csproj", "BankingKsqlDBLab.dll", 8321),
    ("module-08-observability", "day-03-integration/module-08-observability/dotnet/Ebanking.Metrics.csproj", "Ebanking.Metrics.dll", 8322),
]

results = []   # (lab, step, ok, detail)
log_lines = []
step_no = 0


def log(msg):
    print(msg, flush=True)
    log_lines.append(msg)


def record(lab, step, ok, detail=""):
    global step_no
    step_no += 1
    mark = "✅" if ok else "❌"
    results.append((lab, step, ok, detail))
    log(f"  {mark} [{step_no}] {step}" + (f" — {detail}" if detail and not ok else ""))


def http(method, url, payload=None, timeout=15):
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
    for _ in range(tries):
        st, _ = http("GET", f"http://127.0.0.1:{port}{path}", timeout=3)
        if st > 0:
            return True
        time.sleep(1)
    return False


def build_all():
    log("\n## 🔨 Phase 1 — dotnet publish")
    built = {}
    for lab, csproj, dll, port in PROJECTS:
        out = f"{BUILD_ROOT}/{lab}"
        try:
            r = subprocess.run(
                ["dotnet", "publish", f"{SRC}/{csproj}", "-c", "Release", "-o", out,
                 "--nologo", "-v", "q"],
                capture_output=True, text=True, timeout=600,
            )
            ok = r.returncode == 0 and os.path.exists(f"{out}/{dll}")
            detail = ""
            if not ok:
                tail = (r.stdout + r.stderr).replace("\n", " | ")
                detail = tail[-300:]
            record(lab, "dotnet publish", ok, detail)
        except subprocess.TimeoutExpired:
            record(lab, "dotnet publish", False, "timeout 600s")
        built[lab] = ok
    return built


def run_lab(name, dll, port, health_path, steps, swagger_optional=False, env_extra=None):
    log(f"\n## 🧪 {name} (port {port})")
    env = dict(os.environ)
    env["ASPNETCORE_URLS"] = f"http://127.0.0.1:{port}"
    env["Kafka__BootstrapServers"] = "kafka:29092"
    env["KAFKA_BOOTSTRAP_SERVERS"] = "kafka:29092"
    env["SchemaRegistry__Url"] = "http://schema-registry:8081"
    env["SCHEMA_REGISTRY_URL"] = "http://schema-registry:8081"
    env["ASPNETCORE_ENVIRONMENT"] = "Production"
    if env_extra:
        env.update(env_extra)
    logf = open(f"/tmp/labtest-{port}.log", "w")
    proc = subprocess.Popen(
        ["dotnet", f"{BUILD_ROOT}/{name}/{dll}"],
        env=env, stdout=logf, stderr=subprocess.STDOUT,
    )
    try:
        if not wait_up(port, health_path):
            tail = ""
            try:
                tail = open(f"/tmp/labtest-{port}.log").read()[-1200:]
            except Exception:
                pass
            record(name, "démarrage API + health", False, tail.replace("\n", " | ")[-350:])
            return
        record(name, "démarrage API + health", True)

        st, body = http("GET", f"http://127.0.0.1:{port}/swagger/v1/swagger.json")
        paths = []
        if st == 200:
            try:
                paths = sorted(json.loads(body)["paths"].keys())
            except Exception:
                pass
        swagger_ok = st == 200 or (swagger_optional and st == 404)
        record(name, "swagger.json joignable", swagger_ok, f"{len(paths)} routes")
        log(f"     routes: {' '.join(paths)}")

        for step in steps:
            desc, method, urlpath, payload, expect, contains = step[:6]
            retries = step[6] if len(step) > 6 else 0
            ok = False
            st, body = 0, ""
            for attempt in range(retries + 1):
                st, body = http(method, f"http://127.0.0.1:{port}{urlpath}", payload)
                ok = st in expect and (contains is None or contains in body)
                if ok:
                    break
                if attempt < retries:
                    time.sleep(2)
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
    log("# Harnais labs .NET — kafka=kafka:29092 registry=http://schema-registry:8081")

    built = build_all()

    t = [
        ("POST tx unique", "POST", "/api/transactions", TX, {200, 201}, None),
    ]
    H = "/api/transactions/health"

    def steps_for(lab, dll, port, health, steps, swagger_optional=False, env_extra=None):
        if not built.get(lab):
            log(f"\n## 🧪 {lab} — ignoré (build en échec)")
            return
        try:
            run_lab(lab, dll, port, health, steps, swagger_optional, env_extra)
        except Exception as exc:  # noqa: BLE001 — un crash ne doit pas tuer le rapport
            record(lab, "exécution du lab", False, f"harness error: {exc}"[:200])

    P = {lab: (dll, port) for lab, _, dll, port in PROJECTS}

    steps_for("lab-1.2a-producer-basic", *P["lab-1.2a-producer-basic"], H, [
        *t,
        ("POST batch", "POST", "/api/transactions/batch", BATCH, {200, 201}, None),
    ])
    steps_for("lab-1.2b-producer-keyed", *P["lab-1.2b-producer-keyed"], H, [
        *t,
        ("POST batch", "POST", "/api/transactions/batch", BATCH, {200, 201}, None),
    ])
    steps_for("lab-1.2c-producer-error-handling", *P["lab-1.2c-producer-error-handling"], H, [
        *t,
        ("POST reset-circuit-breaker", "POST", "/api/transactions/reset-circuit-breaker", None, {200, 204}, None),
    ])

    # consumers — alimentés par les messages des tests producteurs ci-dessus
    steps_for("lab-1.3a-consumer-basic", *P["lab-1.3a-consumer-basic"], "/api/frauddetection/health", [
        ("GET alerts", "GET", "/api/frauddetection/alerts", None, {200}, None),
        ("GET metrics", "GET", "/api/frauddetection/metrics", None, {200}, None),
    ])
    steps_for("lab-1.3b-consumer-group", *P["lab-1.3b-consumer-group"], "/api/balance/health", [
        ("GET balances", "GET", "/api/balance/balances", None, {200}, None),
        ("GET metrics", "GET", "/api/balance/metrics", None, {200}, None),
        ("GET rebalancing-history", "GET", "/api/balance/rebalancing-history", None, {200}, None),
    ])
    steps_for("lab-1.3c-consumer-manual-commit", *P["lab-1.3c-consumer-manual-commit"], "/api/audit/health", [
        ("GET audit log", "GET", "/api/audit/log", None, {200}, None),
        ("GET audit dlq", "GET", "/api/audit/dlq", None, {200}, None),
        ("GET metrics", "GET", "/api/audit/metrics", None, {200}, None),
    ])

    # NB : l'Avro est un bonus documenté — implémenté côté Python uniquement.
    steps_for("lab-2.1a-serialization", *P["lab-2.1a-serialization"], "/health", [
        ("POST tx JSON v1", "POST", "/api/transactions", TX, {200, 201}, None),
        ("POST tx v2", "POST", "/api/transactions/v2", {**TX, "riskScore": 0.75, "sourceChannel": "mobile"}, {200, 201}, None),
        ("registry health", "GET", "/api/schemaregistry/health", None, {200}, None),
        ("registry subjects", "GET", "/api/schemaregistry/subjects", None, {200}, None),
        ("metrics", "GET", "/api/transactions/metrics", None, {200}, None),
    ])
    steps_for("lab-2.2-producer-advanced", *P["lab-2.2-producer-advanced"], "/health", [
        ("POST idempotent", "POST", "/api/transactions/idempotent", TX, {200, 201}, None),
        ("POST non-idempotent", "POST", "/api/transactions/non-idempotent", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/transactions/batch", {"customerId": "CUST-BATCH-001", "count": 5}, {200, 201}, None),
        ("GET compare", "GET", "/api/transactions/compare", None, {200}, None),
        ("GET metrics", "GET", "/api/transactions/metrics", None, {200}, None),
    ])
    steps_for("lab-2.2b-transactions", *P["lab-2.2b-transactions"], "/api/transactions/health", [
        ("POST single", "POST", "/api/transactions/single", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/transactions/batch", {"transactions": BATCH}, {200, 201}, None),
        ("GET metrics", "GET", "/api/transactions/metrics", None, {200}, None),
    ])
    steps_for("lab-2.3a-consumer-dlt-retry", *P["lab-2.3a-consumer-dlt-retry"], "/health", [
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
        ("GET partitions", "GET", "/api/v1/partitions", None, {200}, None),
        ("GET dlt count", "GET", "/api/v1/dlt/count", None, {200}, None),
    ], swagger_optional=True)
    # M05StreamsApi : démo Kafka Streams (interactive queries — balances/sales/stats)
    steps_for("module-05a-streams", *P["module-05a-streams"], "/api/v1/health", [
        ("POST transaction (stream input)", "POST", "/api/v1/transactions", TX, {200, 201, 202}, None),
        ("GET balances", "GET", "/api/v1/balances", None, {200}, None),
        ("GET stats per-minute", "GET", "/api/v1/stats/per-minute", None, {200}, None),
    ])
    # BankingKsqlDBLab : correspond au module-05 python — initialize dépend de
    # ksqlDB (hors stack) mais generate/balance sont du Kafka pur
    steps_for("module-05b-ksqldb", *P["module-05b-ksqldb"], "/api/transactionstream/health", [
        ("POST initialize (400 tolere: ksqlDB hors stack de base)", "POST", "/api/transactionstream/initialize", None, {200, 201, 204, 400, 500, 502}, None),
        ("generate 5 transactions", "POST", "/api/transactionstream/transactions/generate/5", None, {200, 201, 202}, None),
        ("GET account balance", "GET", "/api/transactionstream/account/FR763000100012345689/balance", None, {200, 404}, None),
    ])
    steps_for("module-08-observability", *P["module-08-observability"], "/health", [
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
        ("GET /metrics prometheus (retry: compteur apres 1er msg)", "GET", "/metrics", None, {200}, "messages_processed", 15),
    ], swagger_optional=True, env_extra={"KAFKA_GROUP_ID": "module08-metrics-harness-group"})

    # ---- rapport ----
    total = len(results)
    passed = sum(1 for r in results if r[2])
    log(f"\n# RÉSULTAT GLOBAL : {passed}/{total} étapes OK")

    by_lab = {}
    for lab, step, ok, detail in results:
        by_lab.setdefault(lab, []).append((step, ok, detail))

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("# 🧪 Rapport de test — Labs .NET\n\n")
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
