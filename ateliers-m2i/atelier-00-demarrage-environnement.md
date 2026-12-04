# Atelier 00 — Démarrage et vérification de l'environnement

> ⏱️ 20 min · **À faire une fois, avant tous les autres ateliers.**
> Objectif : un environnement dont vous avez **prouvé** chaque pièce — jamais de
> « ça ne marche pas » découvert au milieu d'un atelier suivant.

## Prérequis

- Docker Desktop (ou docker engine Linux) démarré : `docker version` doit répondre
  sans erreur des deux côtés (Client **et** Server)
- Le repo cloné et à jour : `git pull` dans `formation--kafka-dotnet`
- ~6 Go de RAM libres, ~10 Go de disque

```mermaid
flowchart LR
    subgraph VM["Votre VM de formation"]
        direction TB
        subgraph KC["Cluster Kafka KRaft (3 nœuds)"]
            K1["kafka1<br/>broker+controller"]
            K2["kafka2<br/>broker+controller"]
            K3["kafka3<br/>broker+controller"]
            K1 <--> K2
            K2 <--> K3
            K1 <--> K3
        end
        SR["schema-registry<br/>Apicurio :8081"]
        UI[kafka-ui :8080]
        CDK[conduktor-console :8082]
        CDB["(conduktor-db<br/>postgres)"]
    end
    YOU((vous)) -->|CLI dans les conteneurs| K1
    YOU -->|navigateur| UI
    YOU -->|navigateur| CDK
    KC --> SR
    CDK --> CDB
    CDK -->|bootstrap interne<br/>kafka1,2,3:29092| KC
```

## Étape 1 — démarrer la stack

```bash
cd ~/formation--kafka-dotnet/day-01-foundations/module-01-cluster
./scripts/up.sh cluster
```

**Sortie attendue** (extrait) :

```
[+] Running 6/6
 ✔ Container kafka            Healthy
 ✔ Container kafka-ui         Started
 ✔ Container python           Started
 ✔ Container schema-registry  Started
```

> ⏳ **Le broker met ~15-30 s à être `healthy`** — `Started` ne suffit pas.
> Si le script rend la main avant : `docker ps` et patience.

## Étape 2 — vérifier chaque pièce, une par une

### 2.1 Le broker répond

```bash
docker exec kafka1 /opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server localhost:29092 | head -3
```

**Sortie attendue** :

```
localhost:29092 (id: 1 rack: null) -> (
	Produce(0): 0 to 11 [usable: 11],
```

> ⚠️ `docker exec` sans `-it` peut échouer silencieusement sur certaines
> commandes interactives. Réflexe : `docker exec -it` partout dans ces ateliers.

### 2.2 La config chargée est bien le fichier monté

```bash
docker exec kafka1 env | grep STATIC_BROKER_CONFIG
```

**Sortie attendue** :

```
STATIC_BROKER_CONFIG=/mnt/shared/config/server.properties
```

C'est LA preuve que le broker charge `infra/config/cluster-broker-1.properties` —
le fichier que les ateliers 01-02 vous feront modifier.

### 2.3 Les données ne sont PAS dans /tmp

```bash
docker exec kafka1 grep "^log.dirs" /mnt/shared/config/server.properties
```

**Sortie attendue** :

```
log.dirs=/var/lib/kafka/data
```

> 📌 Pourquoi cette vérification existe : `/tmp/kafka-logs` (le défaut) vit dans
> la couche conteneur et est perdu au recreate. Le volume `kafka-data` survivant,
> vos topics doivent y vivre aussi.

### 2.4 Kafka UI répond

```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:8090
```

**Sortie attendue** : `200` — puis ouvrez http://localhost:8090 au navigateur,
un cluster « kafka » doit apparaître en vert.

### 2.5 Schema Registry répond

```bash
curl -s http://localhost:8081/apis/ccompat/v7/subjects
```

**Sortie attendue** : `[]` (liste vide — normal, aucun schéma enregistré).

> 📌 L'API compatible Confluent d'Apicurio est sous `/apis/ccompat/v7` —
> pas à la racine. Tous les ateliers utilisent ce préfixe.

### 2.6 Le conteneur python est vivant

```bash
docker exec python python3 --version && docker exec python pip --version
```

**Sortie attendue** : `Python 3.12.x` et une version de pip.

## Étape 3 — un aller-retour complet (le test de vérité)

```bash
# créer un topic
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --create --topic atelier00.sante --partitions 1 --replication-factor 3

# produire un message
echo "environnement OK" | docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic atelier00.sante

# consommer
docker exec kafka1 /opt/kafka/bin/kafka-console-consumer.sh \
  --command-property group.protocol=consumer \
  --bootstrap-server localhost:29092 --topic atelier00.sante \
  --from-beginning --max-messages 1
```

**Sortie attendue** : `environnement OK`

> ⚠️ Notez le `-i` (sans `t`) sur le producer pipé — avec `-it` en pipe,
> le message peut être corrompu par les séquences du TTY.

## Étape 4 — nettoyage

```bash
docker exec kafka1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 \
  --delete --topic atelier00.sante
```

## ✅ Checklist de validation

- [ ] `docker ps` : kafka **healthy**, 5 conteneurs up
- [ ] api-versions répond, STATIC_BROKER_CONFIG pointe le fichier monté
- [ ] `log.dirs=/var/lib/kafka/data`
- [ ] Kafka UI 200, Schema Registry `[]`, python 3.12
- [ ] Le aller-retour produit/consomme a affiché le message

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| `kafka` redémarre en boucle | config montée invalide | `docker logs kafka1 --tail 30` → corriger `config/cluster-broker-1.properties` → `--force-recreate kafka1` |
| kafka-ui absent de `docker ps` | variables KAFKA_CLUSTERS mal formées dans le compose | vérifier la section kafka-ui de `docker-compose.cluster.yml` (pas d'indentation cassée) |
| `Connection to node -1` en boucle | broker pas encore prêt | attendre healthy — c'est normal les 20 premières secondes |
| `port is already allocated` | le single-node tourne encore | `./scripts/up.sh cluster` gère la bascule automatiquement — ou `./scripts/down.sh all` |
| kafka healthy mais UI ne le voit pas | bootstrap interne | les conteneurs parlent à `kafka1:29092`, pas 9092 — vérifier le compose |
