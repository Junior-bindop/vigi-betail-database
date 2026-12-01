# VigiBétail - Rapport du membre 1

## Introduction

VigiBétail vise à assurer la traçabilité sanitaire des animaux et de leurs déplacements. Le membre 1 est responsable de MongoDB, de sa structure distribuée, de l’API et des preuves expérimentales liées à la disponibilité et aux performances.

## Modèle MongoDB

La base `vigi_betail` utilise les collections `animaux`, `eleveurs` et `outbox`. Les identifiants fonctionnels permettent de relier les données MongoDB aux nœuds Neo4j. Les mouvements restent dans un document d’événement hors des fiches animales, afin de préserver des fiches simples et de synchroniser les systèmes de façon asynchrone.

## Architecture Docker

Trois conteneurs MongoDB démarrent avec MongoDB 8 dans un même replica set nommé `rs0`. Ils sont exposés localement sur les ports 27017, 27018 et 27019 avec des volumes persistants. Cette organisation permet l’élection d’un primaire, les opérations de lecture sur les secondaires selon la configuration, et la reprise après redémarrage.

## API FastAPI

L’API expose `GET /animaux/{animal_id}` pour consulter une fiche et `POST /mouvements` pour déclarer un mouvement. La route utilise `Idempotency-Key` avec une clé unique dans la collection `outbox` et `$setOnInsert`, ce qui empêche deux déclarations identiques concurrentes de produire deux événements.

## Expérience de panne E4

Pendant le fonctionnement du générateur ou de l’API, arrêter un membre secondaire avec `docker stop mongo2`, effectuer une lecture MongoDB, puis redémarrer le nœud avec `docker start mongo2`. Si `mongo2` n’est pas secondaire, arrêter successivement les nœuds pour identifier le primaire avant d’observer l’élection. Cette preuve doit être complétée par les journaux Docker, `rs.status()` avant et après panne, et l’heure d’indisponibilité.

## Index E8

La recherche `db.animaux.find({ eleveur_id: "E1" })` est mesurée avec `explain("executionStats")` avant puis après `db.animaux.createIndex({ eleveur_id: 1 })`. Les mesures à conserver sont le nombre de documents examinés, le nombre de documents retournés, le nombre de clés examinées et le temps d’exécution.

## Agrégation E6

Le pipeline MongoDB groupe les animaux par `eleveur_id` et calcule le nombre d’animaux de chaque éleveur. Le script `scripts/mongo_analytics.js` conserve cette preuve et les mesures d’index dans un résultat reproductible.

## Conclusion

Les choix MongoDB rendent possibles la persistance, la haute disponibilité locale, l’idempotence des déclarations et les traitements statistiques. Les résultats de panne et d’indexation doivent être ajoutés après exécution sur le jeu de données final.
