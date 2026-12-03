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

## Revue contenu java — findings ouverts (session déc. 2026)

1. **lab-2.1a steps 3/4 drift** : le README fait écrire `serializer/TransactionSerializer.java` + `TransactionDeserializer.java` custom (validation + header schema-version), mais `KafkaConfig.java` utilise `JsonSerializer`/`JsonDeserializer` spring-kafka — les classes de l'apprenant ne sont jamais câblées. Décision prise : option (a) implémenter le câblage réel.
2. **Bug dans le code du README lui-même** : le serializer crée `new RecordHeaders()` dans `serialize(String, T)` — or cette signature n'a PAS accès aux headers du record ! Les headers sont construits puis jetés. L'implémentation correcte doit overrider `serialize(String topic, Headers headers, T data)`. À corriger en même temps que le câblage.
3. Risque certification : la validation du serializer (transactionId/customerId/amount>0/currency/type requis) peut rejeter des données si le harnais envoie des cas invalides — vérifier `steps_for` dans run_tests_java.py avant de câbler, puis re-certifier 78/78 sur VM.
4. `docs/COURS.md` existe mais ne référence aucun des labs 1.1x — liens théorie↔pratique à ajouter.
