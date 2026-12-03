# AGENTS.md — formation--kafka-dotnet

## Préférences utilisateur

- **Ne PAS ajouter de trailer `Co-Authored-By: Devin` dans les commits** — l'utilisateur ne veut pas que le bot apparaisse comme contributeur GitHub. Commits sobres : message + `Generated with [Devin](https://devin.ai)` optionnel, sans co-auteur.

## Vérification des labs

Trois harnais end-to-end (exécutés sur la VM, pas en local Windows) :

```bash
bash scripts/test-python-labs.sh   # 12 labs FastAPI — conteneur python existant
bash scripts/test-dotnet-labs.sh   # 13 APIs ASP.NET — conteneur dotnet/sdk:8.0 éphémère
bash scripts/test-java-labs.sh     # 12 apps Spring Boot — conteneur maven éphémère
```

- Rapports copiés dans `docs/TEST-REPORT*.md`
- Un seul run à la fois par harnais (chaque lancement tue le conteneur du précédent)
- Le premier run de chaque harnais est long (pull image + restore deps) ; caches NuGet/Maven persistants ensuite

## Pièges connus

- `confluent_kafka.schema_registry` (python) : deps transitives non déclarées — `attrs`, `cachetools`, `avro` doivent être dans requirements.txt
- Apicurio Schema Registry : l'API compatible Confluent est sous `/apis/ccompat/v7`, pas à la racine
- lab-2.3a et module-08 partagent le consumer group `dlt-retry-consumer-group` — exécutés l'un après l'autre sur le même cluster, le second n'a rien à consommer
- Les numéros de compte dans les exemples ne doivent pas dépasser 20 chars (contrainte StringLength/.NET et pydantic)
