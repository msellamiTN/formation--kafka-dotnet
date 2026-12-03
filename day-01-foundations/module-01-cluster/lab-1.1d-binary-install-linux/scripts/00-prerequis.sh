#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 00-prerequis.sh — vérifier (et installer) Java 17+, le prérequis de Kafka 4.x
# Kafka 4.x EXIGE Java 17 minimum — c'est nouveau vs Kafka 3.x (Java 8/11).
# Usage : bash 00-prerequis.sh
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail   # arrêt au premier échec + variables non définies interdites

echo "── 1/3 Détection de Java ──────────────────────────────"
if command -v java >/dev/null 2>&1; then
    JAVA_VER=$(java -version 2>&1 | head -1 | cut -d'"' -f2 | cut -d'.' -f1)
    echo "Java détecté : version majeure $JAVA_VER"
    if [ "$JAVA_VER" -ge 17 ]; then
        echo "✅ Java $JAVA_VER ≥ 17 — prérequis satisfait"
        exit 0
    else
        echo "⚠️  Java $JAVA_VER < 17 — Kafka 4.x refuse de démarrer avec"
    fi
else
    echo "Aucun Java détecté"
fi

echo "── 2/3 Installation d'OpenJDK 17 ──────────────────────"
if command -v apt-get >/dev/null 2>&1; then
    # Debian/Ubuntu — la VM de formation
    sudo apt-get update -qq
    sudo apt-get install -y openjdk-17-jre-headless
elif command -v dnf >/dev/null 2>&1; then
    # RHEL/Fedora/Rocky
    sudo dnf install -y java-17-openjdk-headless
else
    echo "❌ Gestionnaire de paquets non reconnu — installez Java 17 manuellement"
    echo "   https://adoptium.net/temurin/releases/?version=17"
    exit 1
fi

echo "── 3/3 Vérification finale ────────────────────────────"
java -version 2>&1 | head -1
echo "✅ Prérequis OK — passez à 01-download.sh"
