# VigiBétail - Rapport du membre 1

## Introduction

VigiBétail vise à assurer la traçabilité sanitaire des animaux et de leurs déplacements. Le membre 1 est responsable de MongoDB, de sa structure distribuée, de l’API et des preuves expérimentales liées à la disponibilité et aux performances.

## Modèle MongoDB

La base `vigi_betail` utilise les collections `animaux`, `eleveurs`, `marches`, `mouvements` et `outbox`. Les identifiants fonctionnels permettent de relier les données MongoDB aux nœuds Neo4j. Les mouvements restent hors des fiches animales; ceux saisis par l'API transitent par l'outbox pour être synchronisés de façon asynchrone.

## Architecture Docker

Trois conteneurs MongoDB démarrent avec MongoDB 8 dans un même replica set nommé `rs0`. Ils sont exposés localement sur les ports 27017, 27018 et 27019 avec des volumes persistants. Cette organisation permet l’élection d’un primaire, les opérations de lecture sur les secondaires selon la configuration, et la reprise après redémarrage.

## API FastAPI

L’API expose `GET /animaux/{animal_id}` pour consulter une fiche et `POST /mouvements` pour déclarer un mouvement. La route utilise `Idempotency-Key` avec une clé unique dans la collection `outbox` et `$setOnInsert`, ce qui empêche deux déclarations identiques concurrentes de produire deux événements. Le worker consomme les événements `pending`, écrit les relations dans Neo4j avec `MERGE`, puis les marque `processed`; les erreurs restent visibles et sont retentées.

## Expérience de panne E4

Pendant le fonctionnement du générateur ou de l’API, arrêter un membre secondaire avec `docker stop mongo2`, effectuer une lecture MongoDB, puis redémarrer le nœud avec `docker start mongo2`. Si `mongo2` n’est pas secondaire, arrêter successivement les nœuds pour identifier le primaire avant d’observer l’élection. Cette preuve doit être complétée par les journaux Docker, `rs.status()` avant et après panne, et l’heure d’indisponibilité.

## Index E8

La recherche `db.animaux.find({ eleveur_id: "E0001" })` est mesurée avec `explain("executionStats")` avant puis après `db.animaux.createIndex({ eleveur_id: 1 })`. Les mesures à conserver sont le nombre de documents examinés, le nombre de documents retournés, le nombre de clés examinées et le temps d’exécution.

## Agrégation E6

Le pipeline MongoDB groupe les animaux par `eleveur_id`, puis compte les mouvements par marché. Le script `scripts/mongo_analytics.js` conserve ces requêtes et les mesures d’index dans un résultat reproductible.

## Conclusion

Les modèles, l'API, le worker, le générateur et les scripts d'analyse sont présents. Les résultats de panne et d'indexation doivent être ajoutés après exécution sur le cluster et le jeu de données final; ils ne sont pas encore mesurés.
