#!/usr/bin/env bash

set -euo pipefail

KAFKA_BIN="/opt/kafka/bin"

# Core services (KRaft: no zookeeper)
docker ps --format '{{.Names}}' | grep -q '^kafka$'        || { echo "FAIL: kafka not running"; exit 1; }
docker ps --format '{{.Names}}' | grep -q '^kafka-ui$'     || { echo "FAIL: kafka-ui not running"; exit 1; }

# Broker answers
docker exec kafka "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server localhost:9092 --list >/dev/null \
  || { echo "FAIL: broker not answering on :9092"; exit 1; }

# Web UIs (kafka-ui :8090 — :8080 is reserved for lab APIs)
curl -fsS http://localhost:8090 >/dev/null \
  || { echo "FAIL: kafka-ui not reachable on :8090"; exit 1; }

# Optional tooling — warn only
docker ps --format '{{.Names}}' | grep -q '^schema-registry$' \
  && curl -fsS http://localhost:8081 >/dev/null \
  && echo "  ✔ schema-registry :8081" || echo "  ⚠ schema-registry absent (required for lab 2.1a)"
docker ps --format '{{.Names}}' | grep -q '^jupyterlab$' \
  && echo "  ✔ jupyterlab :8888" || echo "  ⚠ jupyterlab not running"

echo "OK"
