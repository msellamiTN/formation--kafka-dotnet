# TP — Installation et configuration de Kafka 4.0 : le broker sous le capot

> 🎯 **Programme M2i — Jour 1 après-midi** : *« Installation et configuration de Kafka 4.0 »*
> et *« Installation et options avancées »*.
> Objectif : comprendre la configuration d'un broker réel — pas seulement le lancer —
> et savoir la régler pour la **scalabilité** et la **durabilité**.
>
> ⏱️ Durée : 40 minutes — cluster Docker du module-01 démarré.

## 1. Le fichier de référence

[`server.properties`](./server.properties) dans ce répertoire est un fichier de configuration
broker KRaft **complet et annoté** — chaque paramètre avec son rôle et la recommandation
production. C'est le livrable principal du TP : lisez-le en entier, il sera votre référence.

## 2. La configuration de notre stack : de vrais fichiers montés

La stack de formation utilise le mécanisme officiel **« File input »** de l'image
`apache/kafka` : le docker-compose monte un vrai fichier properties dans le conteneur :

```yaml
volumes:
  - ./config/single-node.properties:/mnt/shared/config/server.properties:ro
```

Tout fichier monté dans `/mnt/shared/config` **remplace la configuration par défaut** —
le broker charge littéralement `infra/config/single-node.properties` de ce repo.

```
Fichiers de configuration par environnement
infra/config/single-node.properties      ← docker-compose.single-node.yml
infra/config/base.properties             ← docker-compose.base.yml
infra/config/cluster-broker-1.properties ← kafka1 du cluster 3 nœuds
infra/config/cluster-broker-2.properties ← kafka2  (seuls node.id et
infra/config/cluster-broker-3.properties ← kafka3   advertised.listeners diffèrent)
```

**Exercice 0** — ouvrez `infra/config/single-node.properties` et comparez-le au fichier
de référence annoté de ce TP : quelles recommandations production la stack de formation
viole-t-elle **volontairement**, et pourquoi est-ce acceptable ici ? Puis modifiez le
fichier (ex. `auto.create.topics.enable=false`), recréez le conteneur
(`docker compose -f infra/docker-compose.single-node.yml up -d --force-recreate kafka`)
et observez l'effet réel. Vérifiez aussi dans le broker :

```bash
# La configuration EFFECTIVE du broker en cours — les valeurs réellement appliquées
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 \
  --entity-type brokers --entity-name 1 --describe 2>/dev/null | head -30

# Le fichier chargé par le broker — le chemin dépend de l'image, essayez dans l'ordre :
docker exec kafka sh -c 'cat /opt/kafka/config/kraft/server.properties 2>/dev/null || cat /etc/kafka/docker/server.properties 2>/dev/null || ls /opt/kafka/config/kraft/ /mnt/shared/config/ 2>/dev/null' | grep -v "^#" | grep -v "^$" | head -25
```

**Question 1** — comparez le fichier annoté du TP avec la configuration réelle du conteneur.
Quelles recommandations production sont **volontairement violées** dans notre stack de formation ?
(Indices : `offsets.topic.replication.factor`, `process.roles`, `auto.create.topics` — et pourquoi
est-ce acceptable ici mais pas en production ?)

## 3. Les recommandations par préoccupation

### 3.1 Durabilité — le trio indissociable

```
replication.factor = 3        (côté topic/broker)
+ min.insync.replicas = 2     (côté broker)
+ acks = all                  (côté producer — vu au lab 1.2d)
= aucune écriture acquittée ne se perd à la panne d'un broker
```

**Question 2** — pourquoi les trois sont-ils nécessaires *ensemble* ?
Déroulez le scénario : RF=3 mais `acks=1` — ou `acks=all` mais `min.insync.replicas=1` avec
un follower en retard. À chaque fois, construisez la séquence de panne qui perd des données.

### 3.2 `unclean.leader.election` — le choix que vous ne pouvez pas ne pas faire

| Valeur | Conséquence en cas de panne du leader sans ISR synchronisé |
|--------|------------------------------------------------------------|
| `false` | la partition devient **indisponible** jusqu'au retour d'un réplica sain |
| `true` | un follower en retard devient leader — les messages non répliqués sont **perdus** |

C'est LE trade-off disponibilité/durabilité explicite. Recommandation : `false`, sauf cas
documenté où la disponibilité prime (télémétrie non critique, métriques).

### 3.3 Scalabilité — les leviers dans l'ordre d'efficacité

| Levier | Effet | Attention |
|--------|-------|-----------|
| **Partitions** | parallélisme producer/consumer — le levier n°1 | chaque partition = fichiers + mémoire ; ne pas sur-partitionner « pour le futur » |
| `num.io.threads` | disque — aligner sur le nombre de volumes JBOD | inutile au-delà des capacités disque |
| `num.network.threads` | absorption des connexions concurrentes | rarement le goulot avant plusieurs centaines de connexions |
| Batching producer + compression | réduit tout — réseau, disque, CPU broker | déjà vu au lab 1.2d : le tuning producer EST un tuning broker |
| Listeners séparés | trafic réplication isolé du trafic clients | pertinent sur les gros clusters |

### 3.4 Les paramètres à ne PAS toucher (et pourquoi)

| Paramètre | Pourquoi le laisser tranquille |
|-----------|-------------------------------|
| `log.flush.interval.*` | la durabilité vient de la réplication — forcer le fsync ruine le débit |
| `log.retention.check.interval.ms` | impact marginal, complexité inutile |
| les timeouts de quorum KRaft | une mauvaise valeur = instabilité du cluster entier |

## 4. Manipulation — reconfiguration dynamique à chaud

Certaines configurations peuvent être modifiées **sans redémarrer** le broker :

```bash
# Activer temporairement la rétention courte sur le broker entier (exemple)
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 \
  --entity-type brokers --entity-default \
  --alter --add-config log.retention.hours=24

# Vérifier — la config apparaît comme dynamique
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 \
  --entity-type brokers --entity-default --describe | grep retention

# Annuler — retour à la valeur statique du fichier
docker exec kafka /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:9092 \
  --entity-type brokers --entity-default \
  --alter --delete-config log.retention.hours
```

**Question 3** — quelle différence entre `--entity-name 1` et `--entity-default` ?
Quelle précédence s'applique si les deux existent ?

## 5. Mini-projet de fin de TP — passer en « production-like »

Modifiez une copie de `docker-compose.single-node.yml` pour rapprocher la stack des
recommandations, autant qu'un single-node le permet :

1. `auto.create.topics.enable=false` — que se passe-t-il au premier produce sur un topic
   inexistant ? (Erreur visible côté producer : c'est exactement le comportement voulu.)
   Créez alors le topic explicitement et recommencez.
2. `unclean.leader.election.enable=false` — vérifiez dans la config effective.
3. Faites passer `num.partitions` à 6 — créez un topic sans mentionner les partitions
   et vérifiez avec `--describe`.

```bash
# Redémarrage propre de la stack avec vos modifications
cd day-01-foundations/module-01-cluster/infra
docker compose -f docker-compose.single-node.yml down
docker compose -f docker-compose.single-node.yml up -d
```

## Exercices

1. Le fichier annoté recommande `log.dirs` multi-volumes. Expliquez ce qu'il se passe au
   niveau répartition des partitions quand `log.dirs` en contient trois — et ce qui est
   perdu si l'un des disques meurt avec RF=3.
2. Dans un cluster 3 brokers, `offsets.topic.replication.factor=1` : décrivez précisément
   ce qui devient impossible quand le broker hébergeant ces partitions tombe. Pourquoi
   est-ce pire qu'un topic métier indisponible ?
3. `message.max.bytes` augmenté côté broker mais pas `fetch.max.bytes` côté consumer :
   quel symptôme exact observez-vous ? Pourquoi est-ce un piège de diagnostic classique ?

## Nettoyage

```bash
# Si vous avez modifié le compose : restaurer la version git
cd day-01-foundations/module-01-cluster/infra
git checkout docker-compose.single-node.yml 2>/dev/null
docker compose -f docker-compose.single-node.yml up -d
```
