#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 02-configure.sh — installer le server.properties KRaft ET formater le storage
# Usage : bash 02-configure.sh
#
# Les 3 gestes d'installation KRaft (à connaître par cœur) :
#   1. installer server.properties   ← depuis ../config/server.properties du lab
#   2. kafka-storage.sh random-uuid  → générer l'ID du cluster
#   3. kafka-storage.sh format -t ID -c …  → graver l'ID dans le storage
#
# 📖 Ouvrez ../config/server.properties AVANT de lancer ce script —
#    chaque paramètre y est commenté : c'est exactement ce que le broker chargera.
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

KAFKA_HOME="$HOME/kafka"
# Répertoire de données HORS de l'arborescence d'installation —
# bonne pratique production : upgrader Kafka ne touche pas les données.
LOG_DIR="$HOME/kafka-data"

# Le fichier de config versionné du lab — commenté ligne par ligne
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_CONFIG="${SCRIPT_DIR}/../config/server.properties"

if [ ! -f "$SRC_CONFIG" ]; then
    echo "❌ config/server.properties introuvable — êtes-vous dans le clone du repo ?"
    echo "   attendu : ${SRC_CONFIG}"
    exit 1
fi

echo "── 1/4 Installation du server.properties (depuis le fichier du lab) ──"
# Sauvegarde du fichier d'origine de la distribution — toujours utile
# de pouvoir comparer avec ce que Apache livre par défaut.
DEFAULT_CFG="$KAFKA_HOME/config/kraft/server.properties"
if [ -f "$DEFAULT_CFG" ] && [ ! -f "${DEFAULT_CFG}.orig" ]; then
    cp "$DEFAULT_CFG" "${DEFAULT_CFG}.orig"
    echo "    sauvegarde de l'original → server.properties.orig"
fi

# Copie avec substitution du placeholder __HOME__ — le fichier du repo
# reste portable, le fichier installé contient vos vrais chemins absolus.
sed "s|__HOME__|${HOME}|g" "$SRC_CONFIG" > "$DEFAULT_CFG"
echo "    ✔ installé — inspectez : cat ${DEFAULT_CFG}"
echo "    diff avec l'original Apache : diff ${DEFAULT_CFG}.orig ${DEFAULT_CFG}"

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
        -c "$DEFAULT_CFG"
    echo "    ✔ storage formaté"
fi

echo "── 4/4 Preuve : le storage contient l'identité du cluster ──"
cat "${LOG_DIR}/meta.properties"
echo ""
echo "✅ Configuration terminée — passez à 03-start.sh"
echo "   Gardez le CLUSTER_ID sous la main : ${CLUSTER_ID}"
