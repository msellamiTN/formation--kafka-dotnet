# TP — Atelier : installation et configuration de Kafka 4.x en binaire sur Linux

<!-- nav-sequence -->
> [⬅️ lab 1.1c — atelier cluster](../lab-1.1c-build-cluster-scratch/README.md) · [🏠 index](../../../README.md) · [lab 1.2a — producer basique ➡️](../../module-02-producer/lab-1.2a-producer-basic/README.md)

> 🎯 **Programme M2i — « Installation et options avancées »** poussé à l'extrême.
> Docker vous a caché l'installation — ici vous faites exactement ce que l'image
> fait pour vous : télécharger la distribution, écrire `server.properties`,
> générer le CLUSTER_ID, formater le storage, démarrer le processus.
>
> ⏱️ Durée : 45 min — **sur une VM/machine Linux** (Ubuntu/Debian ou RHEL-like).
> ✅ Chaque script affiche sa progression — les sorties attendues sont dans ce README.

## 1. Pourquoi installer à la main alors que Docker existe ?

```mermaid
flowchart LR
    subgraph BIN["💪 Installation binaire — cet atelier"]
        DL["télécharger le .tgz"]
        CF["config/kraft/server.properties"]
        FMT["kafka-storage format"]
        RUN["kafka-server-start"]
        DL --> CF --> FMT --> RUN
    end
    subgraph DK["🐳 Ce que docker vous cachait"]
        IMG["image apache/kafka<br/>= le même .tgz pré-extrait"]
        ENT["entrypoint<br/>= format + start automatisés"]
        CNF["/mnt/shared/config<br/>= le même server.properties"]
        IMG --> ENT --> CNF
    end
    BIN -.->|"même contenu,<br/>gestes identiques"| DK
    style BIN fill:#e8f5e9,stroke:#388e3c
    style DK fill:#e1f5ff,stroke:#0288d1
```

> 💡 **La révélation pédagogique** — à la fin de cet atelier vous comprendrez que
> l'image `apache/kafka` n'est que ces mêmes scripts automatisés. Un broker Kafka
> en production VM/bare-metal s'installe exactement comme ici. Et les configs du
> lab 1.1a sont les mêmes — seul le packaging change.

## 2. Avant de commencer — conflit de ports

⚠️ **Le broker binaire écoute sur 9092 — comme la stack docker**. Choisissez :

```bash
# Option A (recommandée pour l'atelier) — arrêter la stack docker
docker stop kafka

# Option B — éditer le port dans 02-configure.sh (9092 → 9094 partout)
```

> 📌 En fin d'atelier, relancez la stack docker : `docker start kafka`.

## 3. Le déroulé — 5 scripts, 5 étapes

Les scripts de [`scripts/`](./scripts/) sont **commentés ligne par ligne** — ouvrez-les
en parallèle de l'exécution. Ils sont idempotents et défensifs (`set -euo pipefail`).

### Étape 0 — tous les prérequis en un script

```bash
bash scripts/00-prerequis.sh
```

Le script vérifie **et installe si besoin** (apt ou dnf/yum détecté automatiquement) :

| Prérequis | Rôle | Si absent |
|-----------|------|-----------|
| **Java 17+** | le broker est une JVM — **exigence nouvelle de Kafka 4.x** (c'était Java 8/11 en 3.x) | OpenJDK 17 headless installé |
| **wget / curl** | télécharger la distribution | wget installé |
| **tar** | extraire le `.tgz` | installé si besoin |
| ~~Scala~~ | **PAS un prérequis !** — la runtime est embarquée dans `libs/scala-library-*.jar` | rien à faire |

**Sortie attendue** :

```
✅ Tous les prérequis sont satisfaits — passez à 01-download.sh
   Récapitulatif : java 17.0.x, wget/curl ✔, tar ✔
```

> 📌 **Nouveauté Kafka 4.0 vécue** — un broker 4.x refuse de démarrer sur un vieux
> JDK (`UnsupportedClassVersionError`).
>
> 💡 **Le piège du nom** — `kafka_2.13-4.0.0.tgz` : le `2.13` est la version de Scala
> **avec laquelle le broker a été compilé**, pas une dépendance à installer. Beaucoup
> de tutoriels anciens font installer Scala inutilement — ce atelier vous épargne
> cette erreur.

### Étape 1 — télécharger et extraire la distribution

```bash
bash scripts/01-download.sh
```

**Sortie attendue** — l'arborescence décompressée dans `~/kafka` :

```
bin  config  libs  licenses  logs  ...
kafka-storage.sh
kafka-server-start.sh
kafka-topics.sh
kafka-console-producer.sh / consumer.sh
```

| Répertoire | Contenu | Analogie docker |
|------------|---------|-----------------|
| `bin/` | tous les outils CLI | les mêmes que dans `docker exec kafka …` |
| `config/kraft/` | les `server.properties` KRaft d'exemple | notre `/mnt/shared/config` monté |
| `libs/` | les jars du broker | — |
| `logs/` | la sortie du broker (log4j) | `docker logs kafka` |

### Étape 2 — configurer et formater : les 3 gestes KRaft

📖 **D'abord, lisez le fichier** : [`config/server.properties`](./config/server.properties) —
chaque paramètre y est commenté en 5 blocs (identité KRaft, réseau, stockage,
rétention/segments, confort). C'est exactement le fichier que votre broker chargera.

```bash
bash scripts/02-configure.sh
```

Le script copie ce fichier vers `~/kafka/config/kraft/server.properties` (en remplaçant
le placeholder `__HOME__` par vos chemins réels), sauvegarde l'original Apache en
`.orig` pour comparaison, puis exécute les gestes 2 et 3.

**Sortie attendue** — la fin affiche `meta.properties`, la preuve gravée :

```
cluster.id=x4fG5kZ9QeO8vN2mL1rT0A
node.id=1
version=1
```

> 🏛️ **Les 3 gestes à connaître par cœur** — c'est LA séquence d'installation KRaft :
> 1. écrire `server.properties` (node.id, quorum, listeners, log.dirs)
> 2. `kafka-storage.sh random-uuid` → l'identité du cluster
> 3. `kafka-storage.sh format -t ID -c …` → l'ID gravé dans `meta.properties`
>
> Sans ZooKeeper, ce formatage **est** la naissance du cluster. Comparez avec le
> lab 1.1c : docker le faisait pour vous via `CLUSTER_ID` en env var — ici vous le
> faites à la main et vous voyez le fichier résultat.

> ⚠️ **`log.dirs` hors de l'installation** — le script écrit les données dans
> `~/kafka-data`, pas dans `~/kafka`. Règle production : upgrader Kafka = remplacer
> le dossier d'installation, jamais toucher les données. (Souvenez-vous du bug
> `/tmp/kafka-logs` de la stack : quand `log.dirs` n'est pas décidé explicitement,
> il vous joue des tours.)

### Étape 3 — démarrage en daemon

```bash
bash scripts/03-start.sh
```

**Sortie attendue** :

```
✔ port 9092 ouvert après 4s
localhost (id: 1 rack: null) -> (...)
ClusterId: x4fG5kZ9QeO8vN2mL1rT0A
LeaderId:  1
```

> 💡 **`-daemon` vs foreground** — en production le broker tourne en tâche de fond
> (systemd — voir §6). En formation, le daemon + logs séparés (`~/kafka/logs/server.log`)
> reproduit cette réalité. La règle de patience est la même qu'en docker :
> processus lancé ≠ broker prêt — le script attend le port.

### Étape 4 — la preuve end-to-end

```bash
bash scripts/04-verify.sh
```

**Sortie attendue** — création, production, consommation, et la cerise :

```
premier message binaire
deuxième message
troisième message
00000000000000000000.log  00000000000000000000.index  00000000000000000000.timeindex …
```

> 🎓 **Le moment de bouclage** — ces triplets `.log/.index/.timeindex` dans
> `~/kafka-data` sont exactement ceux du lab 1.1b. Mais cette fois ils ont été écrits
> par un broker que **vous** avez installé, configuré et formaté de vos mains.
> L'abstraction « Kafka » est maintenant des fichiers que vous savez retrouver.

### Étape 5 — arrêt propre

```bash
bash scripts/05-stop.sh           # arrêt SIGTERM propre
bash scripts/05-stop.sh --purge   # + suppression des données (irréversible !)
```

> ⚠️ **Jamais de `kill -9` sur un broker** — un arrêt brutal force une recovery de
> segments au redémarrage (potentiellement des minutes sur de gros volumes). Le
> SIGTERM laisse le broker fermer ses segments et se retirer proprement.

## 4. Correspondance binaire ↔ docker — le tableau de traduction

| Concept | Binaire (cet atelier) | Docker (labs précédents) |
|---------|----------------------|--------------------------|
| distribution | `.tgz` extrait dans `~/kafka` | couche de l'image `apache/kafka` |
| config | `config/kraft/server.properties` | `/mnt/shared/config/server.properties` monté |
| CLUSTER_ID | généré + formaté par `02-configure.sh` | env var `CLUSTER_ID` + entrypoint |
| démarrage | `kafka-server-start.sh -daemon` | l'entrypoint du conteneur |
| données | `~/kafka-data` (hors installation) | volume `kafka-data` monté sur `/var/lib/kafka/data` |
| logs | `~/kafka/logs/server.log` | `docker logs kafka` |
| arrêt | `kafka-server-stop.sh` | `docker stop` (SIGTERM aussi) |

## 5. 🔧 Troubleshooting

| Symptôme | Cause réelle | Solution |
|----------|--------------|----------|
| `UnsupportedClassVersionError` au démarrage | Java < 17 — Kafka 4.x refuse | `bash scripts/00-prerequis.sh` |
| `Connection refused` en verify | broker encore en démarrage ou mort | `tail -30 ~/kafka/logs/server.log` — la vérité est là |
| `InconsistentClusterIdException` | re-formatage avec un nouvel UUID sur un storage existant | c'est une PROTECTION — soit garder l'ancien ID, soit purger `~/kafka-data` |
| `port 9092 already in use` | la stack docker tourne encore | `docker stop kafka` ou changer le port |
| `meta.properties` absent après format | format lancé sur une config avec un autre `log.dirs` | vérifier la cohérence `log.dirs` ↔ l'endroit où vous cherchez |
| permission denied en extraction | pas les droits sur le répertoire cible | installer dans `$HOME` — jamais besoin de root pour Kafka |
| le broker meurt quelques secondes après le start | heap insuffisante ou config invalide | `KAFKA_HEAP_OPTS="-Xmx512M"` en env ; relire la validation de config |

## 6. Pour aller plus loin — systemd (option production)

En production le broker est un service. Exemple minimal à adapter :

```ini
# /etc/systemd/system/kafka.service
[Unit]
Description=Apache Kafka
After=network.target

[Service]
Type=simple
User=kafka
Environment="KAFKA_HEAP_OPTS=-Xmx1G -Xms1G"
ExecStart=/opt/kafka/bin/kafka-server-start.sh /opt/kafka/config/kraft/server.properties
ExecStop=/opt/kafka/bin/kafka-server-stop.sh
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

> 💡 Points à noter : utilisateur dédié (pas root), `Restart=on-failure` mais arrêt
> **propre** via `kafka-server-stop.sh`, heap contrôlée par env. Questions :
> pourquoi `Type=simple` et pas `forking` avec `-daemon` ? (réponse : systemd gère
> lui-même le cycle de vie — doubler les daemons rend la supervision aveugle.)

## 7. Exercices

1. Modifiez `num.partitions=6` dans le properties, redémarrez le broker (proprement !),
   créez un topic sans préciser les partitions et vérifiez avec `--describe`.
2. Ajoutez `auto.create.topics.enable=false`, redémarrez, et reproduisez le rejet du
   lab 1.1a — cette fois sur VOTRE installation binaire.
3. Arrêtez le broker brutalement (`kill -9` — à titre d'expérience), redémarrez et
   chronométrez la recovery dans `server.log`. Comparez avec un arrêt propre.
4. Inspectez un segment avec `~/kafka/bin/kafka-dump-log.sh --files <chemin>.log` —
   retrouvez vos messages avec leurs offsets.

## Nettoyage

```bash
bash scripts/05-stop.sh --purge
docker start kafka   # si vous aviez arrêté la stack docker — la formation continue
```
