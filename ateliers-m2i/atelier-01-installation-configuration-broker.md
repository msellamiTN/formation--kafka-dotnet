# Atelier 01 — Installation & configuration du broker Kafka

> ⏱️ 1 h · J1 après-midi — *« Installation et configuration de Kafka 4.0 »* (programme officiel)
> Objectif : comprendre le `server.properties` — le fichier qui décide **où et comment**
> Kafka écrit — en le modifiant pour de vrai et en observant les effets.

## Prérequis

```bash
docker ps --filter name=kafka --format '{{.Status}}'
```

**Attendu** : `Up X (healthy)`. Sinon → refaire l'atelier 00.

## 1. Comprendre la mécanique : quel fichier le broker charge-t-il ?

Le conteneur ne devine rien — il charge **un fichier précis**, monté depuis l'hôte :

```
hôte : day-01-foundations/module-01-cluster/infra/config/cluster-broker-1.properties
         │  monté en lecture seule par docker-compose
         ▼
conteneur : /mnt/shared/config/server.properties  ← CE fichier est chargé au boot
```

Vérification — le contenu que voit le broker :

```bash
docker exec kafka1 cat /mnt/shared/config/server.properties | head -30
```

**Sortie attendue** : le fichier commenté, commençant par
`# server.properties — cluster broker 1 (KRaft, quorum 3 nœuds)`.

La boucle pédagogique de tout cet atelier :

```
éditer le fichier sur l'hôte → recréer le conteneur → observer → conclure
```

> 📌 **Pourquoi recréer et pas redémarrer ?** Le fichier est monté : un simple
> `restart` le relit aussi. Mais `--force-recreate` rend le geste explicite et
> garantit qu'aucune configuration dynamique résiduelle ne survit — on part
> toujours d'un état connu.

## 2. Lecture guidée des paramètres vitaux

Ouvrez `infra/config/cluster-broker-1.properties` dans votre éditeur. Pour chaque
paramètre ci-dessous, retrouvez la ligne dans le fichier :

| Paramètre | Question à se poser | Réponse en vérifiant |
|-----------|--------------------|----------------------|
| `node.id` | qui suis-je dans le cluster ? | `1` |
| `process.roles` | broker, controller, les deux ? | `broker,controller` (KRaft combiné) |
| `controller.quorum.voters` | qui élit les métadonnées ? | `1@kafka1:9093,2@kafka2:9093,3@kafka3:9093` — les **3** contrôleurs |
| `listeners` / `advertised.listeners` | où j'écoute vs ce que j'annonce | voir §3 |
| `log.dirs` | **où vivent mes données** | `/var/lib/kafka/data` |
| `num.partitions` | partitions par défaut | **absent → 1** : un topic créé sans `--partitions` n'a qu'1 partition |
| `log.retention.hours` | durée de vie des segments | **absent → 168 h** (7 jours) par défaut |
| `offsets.topic.replication.factor` | RF du topic `__consumer_offsets` | `3` — tiré parti du cluster |

### Exercice de lecture (5 min)

Sans rien modifier : sur un cluster à **3** brokers, pourquoi le fichier fixe-t-il
quand même `offsets.topic.replication.factor=3` explicitement alors que 3 est aussi
le RF « naturel » ici ? *(Indice : que vaut le défaut si on l'omet ? Réponse en bas d'atelier.)*

```mermaid
sequenceDiagram
    participant C as Client (CLI)
    participant B as Broker kafka1
    C->>B: ① bootstrap localhost:9092
    B-->>C: ② métadonnées : "le broker est à<br/>PLAINTEXT_HOST://localhost:9092"
    C->>B: ③ reconnexion sur l'adresse annoncée
    Note over C,B: Si advertised.listeners ment → ③ échoue<br/>même si ① a réussi
```

## 3. Le piège `advertised.listeners` — compris une fois pour toutes

```
client ──① bootstrap──▶ broker:9092
client ◀─② "reconnecte-toi à advertised.listeners"── broker
client ──③ connexion réelle──▶ advertised.listeners   ← si c'est faux, TOUT échoue
```

Le bootstrap peut réussir et **tout** échouer ensuite. Dans notre compose, deux
listeners coexistent :

| Listener | Port | Qui l'utilise |
|----------|------|---------------|
| `PLAINTEXT://kafka1:29092` | 29092 | les conteneurs docker (kafka-ui, apps, CLI in-container) |
| `PLAINTEXT_HOST://localhost:9092` | 9092 | vous, depuis la VM — kafka2 expose 9093, kafka3 9094 |

Vérification dans le fichier : retrouvez ces lignes. C'est la raison pour
laquelle les conteneurs parlent au broker via `kafka1:29092` alors que vous
utilisez `localhost:9092`.

## 4. Reconfiguration dynamique — le pouvoir (limité) de l'API Admin

Certaines configs broker se modifient **à chaud**, sans redémarrage. L'ensemble
exact est restreint (KIP-226) — découvrons-le en pratique.

### 4.1 Une config dynamique qui marche

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type brokers --entity-default \
  --alter --add-config unclean.leader.election.enable=true
```

**Sortie attendue** : `Completed updating default config for brokers in the cluster.`

### 4.2 Vérifier la provenance de la valeur

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type brokers --entity-default --describe --all 2>/dev/null | grep -i unclean
```

**Sortie attendue** : la ligne avec `DYNAMIC_DEFAULT_BROKER_CONFIG` —
la preuve que la valeur vient de l'API, pas du fichier.

> ⚠️ **Cette config est dangereuse** — `unclean.leader.election` autorise un
> réplica en retard à devenir leader, donc la **perte de données**. C'est exactement
> ce que la théorie interdit… et l'API vous laisse le faire. Kafka vous donne le
> pouvoir ; la compétence, c'est de ne pas l'utiliser.

### 4.3 Le refus pédagogique — `log.retention.hours` n'est PAS dynamique

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type brokers --entity-default \
  --alter --add-config log.retention.hours=24
```

**Sortie attendue** — une erreur, et c'est normal :

```
InvalidRequestException: Cannot update these configs dynamically: [log.retention.hours]
```

> 🎓 **La règle des 3 niveaux** — retenez-la :
> ```
> topic (très souple)  >  broker dynamique (set restreint)  >  broker statique (restart)
> ```
> La rétention se règle à chaud **au niveau topic** — c'est l'étape suivante.

### 4.4 La vraie réponse : `retention.ms` au niveau topic

```bash
# créer un topic de test
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --topic banking.transactions --partitions 3 --replication-factor 3

# rétention 1 heure sur CE topic — à chaud, accepté
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type topics --entity-name banking.transactions \
  --alter --add-config retention.ms=3600000
```

**Sortie attendue** : `Completed updating config for topic banking.transactions.`

### 4.5 Nettoyage de la config dynamique

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type brokers --entity-default \
  --alter --delete-config unclean.leader.election.enable
```

## 5. La boucle complète fichier → recreate → effet

### 5.1 Modifier le fichier sur l'hôte

Dans `day-01-foundations/module-01-cluster/infra/config/cluster-broker-1.properties`,
**ajoutez** (le paramètre est absent — le défaut `true` s'applique) :

```properties
auto.create.topics.enable=false
```

### 5.2 Recréer le conteneur

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster/infra
docker compose -f docker-compose.cluster.yml up -d --force-recreate kafka1
sleep 15 && docker ps --filter name=kafka --format '{{.Status}}'
```

**Attendu** : `Up X seconds (health: starting)` puis `(healthy)` après ~15 s.

### 5.3 Observer l'effet — produire vers un topic inexistant

```bash
echo "test" | docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic topic.inexistant 2>&1 | head -5
```

**Sortie attendue** — le rejet :

```
UnknownTopicOrPartitionException: This server does not host this topic-partition
```

> 🎓 En production, `auto.create.topics.enable=false` est **la norme** : les topics
> se créent par décision (partitions, RF, rétention réfléchis), jamais par accident
> d'une faute de frappe dans un nom de topic.

### 5.4 Restaurer

Retirez la ligne (ou remettez `auto.create.topics.enable=true`), recreate, et vérifiez :

```bash
docker exec kafka1 /opt/kafka/bin/kafka-configs.sh \
  --bootstrap-server localhost:29092 \
  --entity-type brokers --entity-default --describe --all 2>/dev/null \
  | grep auto.create
```

**Attendu** : `auto.create.topics.enable=true` en `DEFAULT_CONFIG` si la ligne est retirée —
`DEFAULT_CONFIG` = vient du fichier, la preuve que le fichier gouverne.

## ✅ Checklist de validation

- [ ] Je sais quel fichier le broker charge et pourquoi (montage + STATIC_BROKER_CONFIG)
- [ ] J'ai vu `DYNAMIC_DEFAULT_BROKER_CONFIG` vs `DEFAULT_CONFIG` dans un describe
- [ ] J'ai essuyé le refus `InvalidRequestException` sur `log.retention.hours` et je sais pourquoi
- [ ] `retention.ms` topic-level appliqué à chaud avec succès
- [ ] La boucle éditer→recreate→observer est déroulée une fois complète
- [ ] Environnement restauré : la ligne retirée (défaut `true` retrouvé)

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| recreate ne change rien | conteneur pas réellement recréé | `--force-recreate` explicite + vérifier l'âge dans `docker ps` |
| `Started` mais commandes CLI timeout | boot en cours (~15 s) | attendre `healthy` |
| la config dynamique a disparu après recreate | **c'est la leçon** — dynamique ≠ persistant | seul le fichier survit aux recreations |
| `Connection refused` après recreate | les conteneurs outils ont perdu le broker | ils se reconnectent seuls ; sinon `docker compose … up -d` |

## Réponse à l'exercice de lecture

`offsets.topic.replication.factor=3` explicite : `__consumer_offsets` est créé
automatiquement au premier commit d'offset. Si le paramètre est omis, le défaut
est `3` **aussi** — mais le fichier l'épingle pour rendre l'intention visible et
survivre à une future migration de la valeur par défaut. Le contrapoint historique :
sur un **broker unique**, laisser 3 rendait la création impossible → aucun consumer
ne pouvait commiter ; c'est pour ça que les anciens templates le fixaient à 1. Ici,
3 brokers = RF 3, `transaction.state.log.min.isr=2` pour la cohérence.
