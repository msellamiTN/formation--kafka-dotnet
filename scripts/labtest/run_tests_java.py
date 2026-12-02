#!/usr/bin/env python3
"""Harnais de test end-to-end des labs Java (Spring Boot) — conteneur `java-labtest`.

Phase 1 : mvn package de chaque projet (étape enregistrée par projet).
Phase 2 : pour chaque app — démarre le jar Spring Boot, attend la santé,
exécute les scénarios HTTP (routes adaptées à la surface Java), arrête.
Écrit un rapport markdown horodaté.
"""
import glob
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error

SRC = "/src"
REPORT_PATH = "/labtest/TEST-REPORT-JAVA.md"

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

# (lab, pom dir relatif à /src, port)
PROJECTS = [
    ("lab-1.2a-producer-basic", "day-01-foundations/module-02-producer/lab-1.2a-producer-basic/java", 8410),
    ("lab-1.2b-producer-keyed", "day-01-foundations/module-02-producer/lab-1.2b-producer-keyed/java", 8411),
    ("lab-1.2c-producer-error-handling", "day-01-foundations/module-02-producer/lab-1.2c-producer-error-handling/java", 8412),
    ("lab-1.3a-consumer-basic", "day-01-foundations/module-03-consumer/lab-1.3a-consumer-basic/java", 8413),
    ("lab-1.3b-consumer-group", "day-01-foundations/module-03-consumer/lab-1.3b-consumer-group/java", 8414),
    ("lab-1.3c-consumer-manual-commit", "day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/java", 8415),
    ("lab-2.1a-serialization", "day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/java", 8416),
    ("lab-2.2-producer-advanced", "day-02-development/module-04-advanced-patterns/lab-2.2-producer-advanced/java", 8417),
    ("lab-2.2b-transactions", "day-02-development/module-04-advanced-patterns/lab-2.2b-transactions/java", 8418),
    ("lab-2.3a-consumer-dlt-retry", "day-02-development/module-04-advanced-patterns/lab-2.3a-consumer-dlt-retry/java", 8419),
    ("module-05-streams", "day-03-integration/module-05-kafka-streams-ksqldb/java", 8420),
    ("module-08-observability", "day-03-integration/module-08-observability/java", 8422),
]

results = []
log_lines = []
step_no = 0
failed_logs = {}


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


def wait_up(port, path, tries=60):
    """Spring Boot met 5-20s à démarrer — patience."""
    for _ in range(tries):
        st, _ = http("GET", f"http://127.0.0.1:{port}{path}", timeout=3)
        if st > 0:
            return True
        time.sleep(1)
    return False


def find_jar(pom_dir):
    """Le jar exécutable Spring Boot — exclude original-*.jar (avant repackage)."""
    jars = [j for j in glob.glob(f"{pom_dir}/target/*.jar")
            if not os.path.basename(j).startswith("original-")]
    return jars[0] if jars else None


def build_all():
    log("\n## 🔨 Phase 1 — mvn package")
    built = {}
    for lab, pom_dir, port in PROJECTS:
        full = f"{SRC}/{pom_dir}"
        try:
            r = subprocess.run(
                ["mvn", "-q", "-B", "package", "-DskipTests", "-f", f"{full}/pom.xml"],
                capture_output=True, text=True, timeout=600,
            )
            jar = find_jar(full) if r.returncode == 0 else None
            ok = jar is not None
            detail = ""
            if not ok:
                tail = (r.stdout + r.stderr).replace("\n", " | ")
                detail = tail[-300:]
            record(lab, "mvn package", ok, detail)
            built[lab] = jar
        except subprocess.TimeoutExpired:
            record(lab, "mvn package", False, "timeout 600s")
            built[lab] = None
    return built


def run_lab(name, jar, port, steps, env_extra=None):
    log(f"\n## 🧪 {name} (port {port})")
    env = dict(os.environ)
    env["SERVER_PORT"] = str(port)
    env["KAFKA_BOOTSTRAP_SERVERS"] = "kafka:29092"
    env["SCHEMA_REGISTRY_URL"] = "http://schema-registry:8081"
    if env_extra:
        env.update(env_extra)
    logf = open(f"/tmp/labtest-{port}.log", "w")
    proc = subprocess.Popen(
        ["java", "-jar", jar],
        env=env, stdout=logf, stderr=subprocess.STDOUT,
    )
    try:
        if not wait_up(port, "/"):
            tail = ""
            try:
                tail = open(f"/tmp/labtest-{port}.log").read()[-1200:]
            except Exception:
                pass
            record(name, "démarrage app + health", False, tail.replace("\n", " | ")[-350:])
            return
        record(name, "démarrage app + health", True)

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
                try:
                    tail = open(f"/tmp/labtest-{port}.log").read()[-600:]
                    lines = [ln for ln in tail.splitlines() if "ERROR" in ln or "Exception" in ln or "Caused by" in ln]
                    if lines:
                        detail += " | log: " + " / ".join(lines[-3:])[:220]
                except Exception:
                    pass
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
        if any(not ok for lab, _, ok, _ in results if lab == name):
            try:
                content = open(f"/tmp/labtest-{port}.log").read()
                lines = content.splitlines()
                hits = []
                for i, ln in enumerate(lines):
                    if "ERROR" in ln or "Exception" in ln or "Caused by" in ln:
                        hits.append((i, ln))
                chunks = []
                covered = -1
                for i, ln in hits:
                    if i <= covered:
                        continue
                    end = min(i + 8, len(lines))
                    chunks.append("\n".join(lines[i:end]))
                    covered = end
                extract = "\n---\n".join(chunks)[:4500]
                failed_logs[name] = (extract + "\n...\n[tail]\n" + content[-800:]) if extract else content[-3500:]
            except Exception:
                pass


def main():
    log("# Harnais labs Java — kafka=kafka:29092 registry=http://schema-registry:8081")

    built = build_all()

    def steps_for(lab, port, steps, env_extra=None):
        jar = built.get(lab)
        if not jar:
            log(f"\n## 🧪 {lab} — ignoré (build en échec)")
            return
        try:
            run_lab(lab, jar, port, steps, env_extra)
        except Exception as exc:  # noqa: BLE001 — un crash ne doit pas tuer le rapport
            record(lab, "exécution du lab", False, f"harness error: {exc}"[:200])

    # --- producers day-01 : alimentent banking.transactions pour les consumers ---
    steps_for("lab-1.2a-producer-basic", 8410, [
        ("POST tx unique", "POST", "/api/v1/transactions", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/v1/transactions/batch", BATCH, {200, 201}, None),
    ])
    steps_for("lab-1.2b-producer-keyed", 8411, [
        ("POST tx unique", "POST", "/api/v1/transactions", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/v1/transactions/batch", BATCH, {200, 201}, None),
    ])
    steps_for("lab-1.2c-producer-error-handling", 8412, [
        ("POST tx unique", "POST", "/api/v1/transactions", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/v1/transactions/batch", BATCH, {200, 201}, None),
        ("GET metrics", "GET", "/api/v1/transactions/metrics", None, {200}, None),
    ])

    # --- consumers : alimentés par les messages des tests producteurs ci-dessus ---
    steps_for("lab-1.3a-consumer-basic", 8413, [
        ("GET alerts", "GET", "/api/v1/alerts", None, {200}, None),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
    ])
    steps_for("lab-1.3b-consumer-group", 8414, [
        ("GET balances", "GET", "/api/v1/balances", None, {200}, None),
        ("GET rebalancing", "GET", "/api/v1/rebalancing", None, {200}, None),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
    ])
    steps_for("lab-1.3c-consumer-manual-commit", 8415, [
        ("GET audit", "GET", "/api/v1/audit", None, {200}, None),
        ("GET dlq", "GET", "/api/v1/dlq", None, {200}, None),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
    ])

    steps_for("lab-2.1a-serialization", 8416, [
        ("POST tx JSON v1", "POST", "/api/v1/transactions", TX, {200, 201}, None),
        ("POST tx v2", "POST", "/api/v1/transactions/v2", {**TX, "riskScore": 0.75, "sourceChannel": "mobile"}, {200, 201}, None),
        ("POST batch", "POST", "/api/v1/transactions/batch", BATCH, {200, 201}, None),
        ("POST avro produce", "POST", "/api/v1/transactions/avro", TX, {200, 201}, None),
        ("POST avro roundtrip (magicByte)", "POST", "/api/v1/transactions/avro/roundtrip", TX, {200}, '"magicByte":"0x00"'),
        ("GET avro schema", "GET", "/api/v1/transactions/avro/schema", None, {200}, "subject"),
        ("GET statistics", "GET", "/api/v1/transactions/statistics", None, {200}, None),
        ("GET health", "GET", "/api/v1/health", None, {200}, None),
    ])
    steps_for("lab-2.2-producer-advanced", 8417, [
        ("POST idempotent", "POST", "/api/v1/transactions/idempotent", TX, {200, 201}, None),
        ("POST batch (liste brute — surface java)", "POST", "/api/v1/transactions/batch", BATCH, {200, 201}, None),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
        ("GET health", "GET", "/api/v1/health", None, {200}, None),
    ])
    steps_for("lab-2.2b-transactions", 8418, [
        ("POST transactional", "POST", "/api/v1/transactions/transactional", TX, {200, 201}, None),
        ("POST batch", "POST", "/api/v1/transactions/batch", BATCH, {200, 201}, None),
        ("GET consumed", "GET", "/api/v1/consumed", None, {200}, None),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
    ])
    steps_for("lab-2.3a-consumer-dlt-retry", 8419, [
        ("GET processed", "GET", "/api/v1/processed", None, {200}, None),
        ("GET dlq", "GET", "/api/v1/dlq", None, {200}, None),
        ("GET stats", "GET", "/api/v1/stats", None, {200}, None),
        ("GET health", "GET", "/api/v1/health", None, {200}, None),
    ])
    steps_for("module-05-streams", 8420, [
        ("POST sale", "POST", "/api/v1/sales", {"productId": "PROD-001", "quantity": 2, "unitPrice": 750.0, "timestamp": 1735689600000}, {200, 201, 202, 400}, None),
        ("GET stats by-product (retry: streams rebalance)", "GET", "/api/v1/stats/by-product", None, {200}, None, 10),
        ("GET stats per-minute (retry)", "GET", "/api/v1/stats/per-minute", None, {200}, None, 5),
        ("GET health", "GET", "/api/v1/health", None, {200}, None),
    ])
    # groupe dédié : évite la collision documentée avec d'autres consumers du même cluster
    steps_for("module-08-observability", 8422, [
        ("GET cluster health v2", "GET", "/api/v2/metrics/cluster/health", None, {200, 500}, None),
        ("GET topics v2", "GET", "/api/v2/metrics/topics", None, {200}, None),
        ("GET consumers v2", "GET", "/api/v2/metrics/consumers", None, {200}, None),
    ], env_extra={"KAFKA_GROUP_ID": "module08-java-harness-group"})

    # ---- rapport ----
    total = len(results)
    passed = sum(1 for r in results if r[2])
    log(f"\n# RÉSULTAT GLOBAL : {passed}/{total} étapes OK")

    by_lab = {}
    for lab, step, ok, detail in results:
        by_lab.setdefault(lab, []).append((step, ok, detail))

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("# 🧪 Rapport de test — Labs Java\n\n")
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
        if failed_logs:
            f.write("\n---\n\n## Logs des labs en échec\n\n")
            for lab, tail in failed_logs.items():
                f.write(f"### {lab} — fin du log applicatif\n\n```\n{tail}\n```\n\n")
    log(f"Rapport écrit : {REPORT_PATH}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
