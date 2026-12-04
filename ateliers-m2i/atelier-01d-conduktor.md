# Atelier 01d — Conduktor Console : l'UI enterprise sur notre cluster

> ⏱️ 45 min · J1/J2 transversal — observabilité & gouvernance avec l'outil de référence du marché
> Objectif : découvrir ce que les équipes utilisent **vraiment** en entreprise —
> Conduktor Console — au-delà de kafka-ui : live tail, gouvernance des sujets,
> inspection des messages, consumer groups.

## Prérequis

```bash
cd ~/formation--kafka-dotnet && git pull   # récupère l'intégration Conduktor
cd day-01-foundations/module-01-cluster
./scripts/up.sh cluster                    # ou single-node — Conduktor est dans les deux
```

> ⏳ Premier démarrage : pull de `conduktor/conduktor-console:1.49.0` + postgres —
> quelques minutes selon la bande passante.

## 1. Ce qui a été ajouté à la stack

| Service | Rôle | Port |
|---------|------|------|
| `conduktor-console` | l'UI enterprise | **8082** → http://localhost:8082 |
| `conduktor-db` | postgres dédié (config, users, tags) | interne uniquement |

> 📌 **Pourquoi 8082 et pas 8080 ?** Le port 8080 est réservé aux applications
> java des ateliers — pas de conflit possible, même en pleine démo.
> Le cluster est pré-configuré par variables d'environnement :
> `CDK_CLUSTERS_0_BOOTSTRAPSERVERS=kafka1:29092,kafka2:29092,kafka3:29092` +
> Schema Registry sur `/apis/ccompat/v7` — retrouvez-les dans le compose.

```mermaid
flowchart LR
    BROWSER((navigateur<br/>localhost:8082)) --> CONSOLE[conduktor-console]
    CONSOLE --> DB["(conduktor-db<br/>postgres : interne)"]
    CONSOLE -->|CDK_CLUSTERS_0_BOOTSTRAPSERVERS<br/>kafka1,2,3:29092| KC
    CONSOLE -->|/apis/ccompat/v7| SR[schema-registry]
    subgraph KC["cluster"]
        K1[kafka1]
        K2[kafka2]
        K3[kafka3]
    end
```

## 2. Premier contact — création du compte admin

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8082
```

**Attendu** : `200` (ou 302 vers le login). Ouvrez http://localhost:8082.

1. L'écran de première exécution demande de **créer le compte administrateur** —
   email + mot de passe libres, c'est local à votre postgres `conduktor-db`
2. Le cluster **« Formation KRaft »** apparaît déjà — pré-configuré par le compose,
   rien à saisir. S'il n'est pas vert : patience, le backend re-teste toutes les 30 s

> 💡 **Différence kafka-ui vs Conduktor** à faire verbaliser aux apprenants :
> kafka-ui est stateless (aucune config persistée) ; Conduktor a une base,
> des utilisateurs, des rôles — c'est un produit de **gouvernance**, pas juste
> une vue. En entreprise, c'est lui qui porte les habilitations.

## 3. Explorer le cluster — la tournée guidée

### 3.1 Brokers

Menu **Cluster → Brokers** : les 3 nœuds visibles, le controller actif identifié.
Comparez mentalement avec la sortie `describe --status` de l'atelier 01c.

### 3.2 Créer un topic depuis l'UI

**Topics → Create topic** :
- nom : `banking.transactions.ui`
- partitions : 3, replication factor : 3
- ajoutez la config `retention.ms=86400000` — l'UI propose les configs en liste,
  **plus besoin de connaître les noms par cœur** (mais vous les connaissez depuis l'atelier 01 😉)

### 3.3 Produire et live-tail — la fonction signature

**Topics → banking.transactions.ui → Messages** :

1. cliquez **Produce** : key `CPT-100`, value JSON `{"amount": 500, "currency": "EUR"}`
2. ouvrez ensuite la vue **Live tail** : les messages arrivent **en temps réel**
3. en parallèle, produisez en CLI depuis la VM :

```bash
printf 'CPT-200:{"amount": 1200, "currency": "EUR"}\n' | \
  docker exec -i kafka1 /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:29092 --topic banking.transactions.ui \
  --reader-property parse.key=true --reader-property key.separator=:
```

> 🎓 Le message CLI apparaît dans le live tail **sans rafraîchir**. C'est l'outil
> de debug quotidien des équipes Kafka — montrez-le pendant les ateliers producer :
> les apprenants voient leurs messages arriver en direct.

### 3.4 Inspecter un message

Cliquez un message : **key, value, headers, timestamp, partition, offset**.
Retrouvez la structure exacte du record que `kafka-dump-log` montrait brutalement
dans l'atelier 02 — ici en ergonomique.

## 4. Consumer groups — la vue opérationnelle

**Consumers** : la liste des groupes avec **lag par partition en temps réel**.

Exercice : lancez le consumer de l'atelier 05 dans un terminal, observez son
apparition dans Conduktor, puis **tuez-le** et regardez le rebalance se résoudre
dans l'UI — la version visuelle de ce que `kafka-consumer-groups.sh --describe`
montrait en texte.

## 5. Schema Registry intégré

Menu **Schema Registry** : les sujets de l'atelier 07 visibles, versions
comparables en diff visuel. Si l'atelier 07 n'a pas encore été fait : revenez
ici après — l'interface rend la compatibilité BACKWARD **tangible**.

## 6. 💥 Rejouer la tolérance de panne — avec les deux yeux ouverts

Si vous avez fait l'atelier 01c, refaites-en la section 5 **en gardant Conduktor
ouvert sur la vue Brokers** :

```bash
docker kill kafka2
```

- le broker passe hors ligne dans l'UI en quelques secondes
- **Topics → banking.transactions** : l'ISR réduit visible partition par partition
- `docker start kafka2` → la guérison en direct

> 🎓 Message formateur : kafka-ui suffit pour apprendre, Conduktor est ce que
> vos apprenants croiseront en mission — montrer les deux et nommer la différence
> (outil open-source de visualisation vs plateforme de gouvernance), c'est déjà
> de la formation professionnalisante.

## 7. Nettoyage

Conduktor fait partie de la stack — `./scripts/down.sh cluster` l'arrête avec
tout le reste. Ses données (compte admin, tags) vivent dans les volumes
`conduktor-data` / `conduktor-db-data` — non wipés par les resets kafka.

## ✅ Checklist de validation

- [ ] Compte admin créé, cluster « Formation KRaft » vert
- [ ] Topic créé depuis l'UI avec RF=3 + config retention
- [ ] Live tail observé — message CLI apparu en direct
- [ ] Inspection d'un message : key/headers/offset retrouvés
- [ ] Consumer group et lag visualisés
- [ ] Je sais articuler la différence kafka-ui vs Conduktor en une phrase

## 🔧 Dépannage

| Symptôme | Cause | Réparation |
|----------|-------|-----------|
| 8082 ne répond pas | premier pull long ou postgres pas prêt | `docker logs conduktor-console --tail 30` — migrations visibles |
| cluster rouge « unreachable » | bootstrap interne | vérifier `kafka1:29092` dans les env du compose — jamais localhost |
| login loop / erreur DB | postgres conduktor-db pas healthy | `docker logs conduktor-db` — souvent juste la latence du premier boot |
| pas de schemas visibles | ccompat path | l'URL doit finir par `/apis/ccompat/v7` — vérifier l'env |
| compte perdu après reset | volume wipé manuellement | les volumes conduktor survivent aux down.sh — sauf `docker volume rm` manuel |
