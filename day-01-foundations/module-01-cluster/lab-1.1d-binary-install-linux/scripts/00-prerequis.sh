#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
# 00-prerequis.sh — vérifier et installer TOUS les prérequis de l'atelier
# Usage : bash 00-prerequis.sh
#
# Inventaire exact des besoins pour installer Kafka binaire :
#   java 17+   → le broker est une JVM — EXIGENCE Kafka 4.x (nouveau vs 3.x)
#   wget|curl  → télécharger la distribution
#   tar        → extraire le .tgz (présent partout mais on vérifie)
#   scala      → ⚠️ PAS NÉCESSAIRE ! La runtime Scala est dans libs/scala-library.
#               Le nom "kafka_2.13-4.0.0.tgz" désigne la version de compilation,
#               pas une dépendance à installer. Ne PAS installer Scala.
# ═══════════════════════════════════════════════════════════════════════
set -euo pipefail

# ── Détection du gestionnaire de paquets — une seule fois ──
PKG=""
if command -v apt-get >/dev/null 2>&1; then PKG="apt"
elif command -v dnf >/dev/null 2>&1; then PKG="dnf"
elif command -v yum >/dev/null 2>&1; then PKG="yum"
fi

install_pkg() {
    # install_pkg <paquet-apt> <paquet-dnf>
    case "$PKG" in
        apt) sudo apt-get install -y "$1" ;;
        dnf|yum) sudo "$PKG" install -y "$2" ;;
        *) echo "❌ pas de gestionnaire reconnu — installez $1 manuellement"; return 1 ;;
    esac
}

NEED_APT_UPDATE=0
maybe_update() {
    if [ "$PKG" = "apt" ] && [ "$NEED_APT_UPDATE" = "0" ]; then
        sudo apt-get update -qq && NEED_APT_UPDATE=1
    fi
}

echo "── 1/4 Outils de téléchargement (wget / curl) ─────────"
if command -v wget >/dev/null 2>&1; then
    echo "    ✔ wget présent : $(wget --version | head -1)"
elif command -v curl >/dev/null 2>&1; then
    echo "    ✔ curl présent (fallback suffisant) : $(curl --version | head -1)"
    echo "    installation de wget quand même pour les scripts qui le préfèrent…"
    maybe_update
    install_pkg wget wget && echo "    ✔ wget installé"
else
    echo "    ni wget ni curl — installation de wget"
    maybe_update
    install_pkg wget wget && echo "    ✔ wget installé"
fi

echo "── 2/4 Outil d'extraction (tar) ───────────────────────"
if command -v tar >/dev/null 2>&1; then
    echo "    ✔ tar présent : $(tar --version | head -1)"
else
    maybe_update
    install_pkg tar tar && echo "    ✔ tar installé"
fi

echo "── 3/4 Java 17+ — LE prérequis critique de Kafka 4.x ──"
JAVA_OK=0
if command -v java >/dev/null 2>&1; then
    JAVA_VER=$(java -version 2>&1 | head -1 | cut -d'"' -f2 | cut -d'.' -f1)
    echo "    Java détecté : version majeure ${JAVA_VER}"
    if [ "$JAVA_VER" -ge 17 ]; then
        echo "    ✔ Java ${JAVA_VER} ≥ 17 — exigence Kafka 4.x satisfaite"
        JAVA_OK=1
    else
        echo "    ⚠️  Java ${JAVA_VER} < 17 — Kafka 4.x refuse de démarrer (UnsupportedClassVersionError)"
    fi
else
    echo "    aucun Java détecté"
fi

if [ "$JAVA_OK" = "0" ]; then
    echo "    installation d'OpenJDK 17…"
    maybe_update
    case "$PKG" in
        apt) install_pkg openjdk-17-jre-headless openjdk-17-jre-headless ;;
        dnf|yum) install_pkg java-17-openjdk-headless java-17-openjdk-headless ;;
        *) echo "❌ installez Java 17 manuellement : https://adoptium.net/temurin/releases/?version=17"; exit 1 ;;
    esac
fi
java -version 2>&1 | head -1

echo "── 4/4 Scala — vérification pédagogique ───────────────"
echo "    ℹ️  Scala N'EST PAS un prérequis — la runtime est embarquée dans"
echo "       la distribution (libs/scala-library-*.jar après extraction)."
echo "       Le '2.13' de kafka_2.13-4.0.0.tgz = version de compilation du broker."
if command -v scala >/dev/null 2>&1; then
    echo "    (un scala système existe déjà : inutile mais sans effet — ignoré par Kafka)"
fi

echo ""
echo "✅ Tous les prérequis sont satisfaits — passez à 01-download.sh"
echo "   Récapitulatif : java $(java -version 2>&1 | head -1 | cut -d'"' -f2), wget/curl ✔, tar ✔"
