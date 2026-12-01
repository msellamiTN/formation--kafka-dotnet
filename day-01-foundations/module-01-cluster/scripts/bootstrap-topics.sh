#!/usr/bin/env bash

set -euo pipefail

KAFKA_BIN="/opt/kafka/bin"

# Canonical topics used by the labs (banking.* namespace)
TOPICS=(
  "banking.transactions:3"
  "banking.transactions.dlq:3"
  "banking.transactions.audit-dlq:3"
  "banking.transactions.avro:3"
  "banking.transaction-results:3"
  "bhf-demo:3"
)

for entry in "${TOPICS[@]}"; do
  topic="${entry%%:*}"
  partitions="${entry##*:}"

  docker exec kafka "$KAFKA_BIN/kafka-topics.sh" \
    --bootstrap-server localhost:9092 \
    --create \
    --if-not-exists \
    --topic "$topic" \
    --partitions "$partitions" \
    --replication-factor 1 >/dev/null

  echo "  ✔ $topic ($partitions partitions)"
done

echo "Topics ready."
