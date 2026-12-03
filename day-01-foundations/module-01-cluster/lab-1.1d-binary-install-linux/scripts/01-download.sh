#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 01-download.sh — télécharger et extraire la distribution binaire Kafka
# Usage : bash 01-download.sh [version]   (défaut : 4.0.0)
#
# La distribution binaire = l'installation "à la main" historique :
# un .tgz contenant bin/ (les outils), config/ (les properties), libs/.
# C'est CE que Docker embarque — ici on le fait soi-même.
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

# Version épinglée pour la reproductibilité de la formation.
# Les versions binaires portent le nom scala 2.13 par convention historique
# (le broker est écrit en Scala, même si vous n'écrivez jamais de Scala).
KAFKA_VERSION="${1:-4.0.0}"
SCALA_VERSION="2.13"
ARCHIVE="kafka_${SCALA_VERSION}-${KAFKA_VERSION}.tgz"
URL="https://archive.apache.org/dist/kafka/${KAFKA_VERSION}/${ARCHIVE}"
INSTALL_DIR="$HOME/kafka"

echo "── 1/3 Téléchargement de Kafka ${KAFKA_VERSION} ───────"
echo "    Source : ${URL}  (archive.apache.org = miroir officiel permanent)"
if [ ! -f "$ARCHIVE" ]; then
    wget -q --show-progress "$URL" || curl -fLO "$URL"
else
    echo "    Archive déjà présente — pas de re-téléchargement"
fi

echo "── 2/3 Extraction vers ${INSTALL_DIR} ─────────────────"
# --strip-components 1 : on aplatit le dossier racine kafka_2.13-x.y.z/
# → ~/kafka/bin, ~/kafka/config directement, chemins stables pour la suite
mkdir -p "$INSTALL_DIR"
tar -xzf "$ARCHIVE" -C "$INSTALL_DIR" --strip-components=1

echo "── 3/3 Inspection de ce qu'on vient d'installer ───────"
echo "Contenu de ${INSTALL_DIR} :"
ls "$INSTALL_DIR"
echo ""
echo "Les outils essentiels dans bin/ :"
ls "$INSTALL_DIR/bin" | grep -E "kafka-storage|kafka-server-start|kafka-topics|kafka-console" | head -6
echo ""
echo "✅ Kafka ${KAFKA_VERSION} installé dans ${INSTALL_DIR}"
echo "   Notez config/kraft/server.properties — LA config KRaft de la distribution"
