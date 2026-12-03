#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 02-configure.sh — écrire le server.properties KRaft ET formater le storage
# Usage : bash 02-configure.sh
#
# Les 3 gestes d'installation KRaft (à connaître par cœur) :
#   1. configurer server.properties
#   2. kafka-storage.sh random-uuid        → générer l'ID du cluster
#   3. kafka-storage.sh format -t ID -c …  → graver l'ID dans le storage
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

KAFKA_HOME="$HOME/kafka"
# Répertoire de données HORS de l'arborescence d'installation —
# bonne pratique production : upgrader Kafka ne touche pas les données.
LOG_DIR="$HOME/kafka-data"

echo "── 1/4 Écriture de ${KAFKA_HOME}/config/kraft/server.properties ──"
# On RÉÉCRIT le fichier entier plutôt que de patcher celui de la distribution :
# ce que vous lisez ici est exactement ce que le broker charge — aucune magie.
cat > "$KAFKA_HOME/config/kraft/server.properties" <<EOF
# ══ server.properties — broker binaire KRaft, généré par 02-configure.sh ══

# Identité du nœud — unique dans le cluster
node.id=1
# KRaft combiné : ce processus est broker ET controller (single-node)
process.roles=broker,controller
# Le quorum Raft : voter 1 sur localhost:9093 — singleton pour un seul nœud
controller.quorum.voters=1@localhost:9093
controller.listener.names=CONTROLLER

# Réseau — 2 listeners seulement dans cette version simple :
#   PLAINTEXT :9092  → clients (producers/consumers)
#   CONTROLLER :9093 → trafic Raft interne, jamais de données client
listeners=PLAINTEXT://:9092,CONTROLLER://:9093
advertised.listeners=PLAINTEXT://localhost:9092
listener.security.protocol.map=PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT
inter.broker.listener.name=PLAINTEXT

# Stockage — HORS de l'installation (voir commentaire ci-dessus)
# log.dirs est LE paramètre critique : il décide où vivent segments et métadonnée
log.dirs=${LOG_DIR}

# Single-node : topics internes en RF=1 (production : 3)
offsets.topic.replication.factor=1
transaction.state.log.replication.factor=1
transaction.state.log.min.isr=1

# Durabilité — jamais de leader non synchronisé
unclean.leader.election.enable=false

# Confort formation
group.initial.rebalance.delay.ms=0
num.partitions=3
EOF
echo "    ✔ fichier écrit — inspectez-le : cat ${KAFKA_HOME}/config/kraft/server.properties"

echo "── 2/4 Génération du CLUSTER_ID ───────────────────────"
# Chaque cluster KRaft a une identité unique, générée UNE fois.
CLUSTER_ID=$("$KAFKA_HOME/bin/kafka-storage.sh" random-uuid)
echo "    CLUSTER_ID = ${CLUSTER_ID}"

echo "── 3/4 Formatage du storage ───────────────────────────"
# kafka-storage format = l'équivalent KRaft de "mkfs" :
# il écrit meta.properties dans log.dirs — l'ID du cluster y est GRAVÉ.
# Un broker refuse de démarrer si l'ID fourni ne correspond pas.
if [ -f "${LOG_DIR}/meta.properties" ]; then
    echo "    ⚠️  Storage déjà formaté (${LOG_DIR}/meta.properties existe)"
    echo "    Pour reformater : supprimez ${LOG_DIR} d'abord (données perdues !)"
else
    "$KAFKA_HOME/bin/kafka-storage.sh" format \
        -t "$CLUSTER_ID" \
        -c "$KAFKA_HOME/config/kraft/server.properties"
    echo "    ✔ storage formaté"
fi

echo "── 4/4 Preuve : le storage contient l'identité du cluster ──"
cat "${LOG_DIR}/meta.properties"
echo ""
echo "✅ Configuration terminée — passez à 03-start.sh"
echo "   Gardez le CLUSTER_ID sous la main : ${CLUSTER_ID}"
