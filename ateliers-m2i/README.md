# Ateliers M2i — supports PDF pas-à-pas

> 🎯 **Répertoire source pour conversion PDF** — chaque atelier est **autonome** :
> aucun lien vers d'autres fichiers du repo, toutes les commandes sont inline,
> chaque étape annonce sa sortie attendue. Imprimez, distribuez, exécutez.

## Pourquoi ce répertoire existe

Les labs du repo sont riches mais pensés pour l'écran (navigation, liens, pistes
multi-langages séparées). Ici : **un document = un atelier = une séquence linéaire
sans surprise**. Conçu pour le déroulé officiel **BIG-KAFKA — 2 jours (14 h)**.

## Conversion en PDF

```bash
# Option 1 — pandoc (recommandé, gère les tables et le code)
pandoc atelier-01-installation-configuration-broker.md -o atelier-01.pdf \
  --pdf-engine=xelatex -V geometry:margin=2cm

# Option 2 — VS Code : extension "Markdown PDF", clic droit → export
# Option 3 — tous les ateliers en un seul PDF :
pandoc README.md atelier-0*.md -o ateliers-m2i-complet.pdf --pdf-engine=xelatex
```

⚠️ Les diagrammes mermaid ne se rendent pas avec pandoc — ils sont décrits en texte
dans chaque atelier (pas de dépendance visuelle).

## 🚦 Convention de ports — LA règle anti-conflit de ce recueil

Le repo historique utilise 8080 pour python ET java. Dans ces ateliers, **chaque
piste a son port figé** — vous pouvez basculer de langage sans jamais arrêter
l'autre application :

| Service / piste | Port | Où |
|-----------------|------|-----|
| Kafka broker (host) | **9092** | clients depuis la VM |
| Kafka interne docker | **29092** | clients dans les conteneurs |
| Kafka UI | **8090** | http://localhost:8090 |
| Schema Registry (Apicurio) | **8081** | API compatible : `/apis/ccompat/v7` |
| 🐍 Applications **python** | **8001** | uvicorn `--port 8001` partout |
| ☕ Applications **java** | **8080** | spring-boot par défaut |
| ⚙️ Applications **.NET** | **5000** | si piste utilisée |

> 📌 **Bascule de langage sans friction** : python tourne en 8001, java en 8080,
> simultanément si besoin. Plus jamais « port already in use » en pleine démo.

## Règles de progression garanties

Chaque atelier respecte le même contrat :

1. **Encadré prérequis** en tête — vérifiable en une commande, avec la commande
   de réparation si la vérification échoue
2. **Aucune référence en avant** — tout ce dont vous avez besoin est dans l'atelier
   ou dans un atelier précédent
3. **Sortie attendue** après chaque commande importante — si la vôtre diffère,
   la table de dépannage en fin d'atelier a la réponse
4. **Checklist de validation** finale — ne passez à la suite que si tout est coché
5. **Nettoyage** — l'atelier laisse l'environnement dans l'état attendu par le suivant

## Séquence des ateliers (programme officiel)

| # | Atelier | Demi-journée M2i | Durée |
|---|---------|------------------|-------|
| 00 | Démarrage et vérification de l'environnement | avant tout | 20 min |
| 01 | Installation & configuration du broker (docker, server.properties) | J1 aprèsmidi | 1 h |
| 02 | Rétention & segments — Kafka sur disque | J1 aprèsmidi | 45 min |
| 03 | Producer en ligne de commande + producer.properties | J1 aprèsmidi | 45 min |
| 04 | Producer applicatif — python 🐍 / java ☕ | J1 aprèsmidi | 1 h 30 |
| 05 | Consumer CLI, groupes et rééquilibrage | J2 matin | 45 min |
| 06 | Consumer applicatif — python 🐍 / java ☕ | J2 matin | 1 h |
| 07 | Avro & Schema Registry — java ☕ (serializers custom) | J2 matin | 1 h 30 |
| 08 | Kafka Streams — topologie ventes java ☕ | J2 aprèsmidi | 1 h |
| 09 | Kafka Connect — pipeline complet | J2 aprèsmidi | 1 h 30 |

## Avant la formation — checklist formateur

```bash
cd day-01-foundations/module-01-cluster/infra
./scripts/up.sh                       # toute la stack single-node
docker ps --format '{{.Names}} {{.Status}}'
# attendu : kafka (healthy), kafka-ui, python, schema-registry, jupyterlab, portainer
```

Si `kafka` n'est pas `healthy` après 30 s : `docker logs kafka --tail 30` —
l'atelier 00 détaille le diagnostic.
