# VigiBétail - Rapport du membre 1

## Introduction

VigiBétail vise à assurer la traçabilité sanitaire des animaux et de leurs déplacements. Le membre 1 est responsable de MongoDB, de sa structure distribuée, de l’API et des preuves expérimentales liées à la disponibilité et aux performances.

## Modèle MongoDB

La base `vigi_betail` utilise les collections `animaux`, `eleveurs`, `marches`, `mouvements` et `outbox`. Les identifiants fonctionnels permettent de relier les données MongoDB aux nœuds Neo4j. Les mouvements restent hors des fiches animales; ceux saisis par l'API transitent par l'outbox pour être synchronisés de façon asynchrone.

## Architecture Docker

Trois conteneurs MongoDB démarrent avec MongoDB 8 dans un même replica set nommé `rs0`. Ils sont exposés localement sur les ports 27017, 27018 et 27019 avec des volumes persistants. Cette organisation permet l’élection d’un primaire, les opérations de lecture sur les secondaires selon la configuration, et la reprise après redémarrage.

## API FastAPI

L’API expose `GET /animaux/{animal_id}` pour consulter une fiche et `POST /mouvements` pour déclarer un mouvement. La route utilise `Idempotency-Key` avec une clé unique dans la collection `outbox` et `$setOnInsert`, ce qui empêche deux déclarations identiques concurrentes de produire deux événements. Le worker consomme les événements `pending`, écrit les relations dans Neo4j avec `MERGE`, puis les marque `processed`; les erreurs restent visibles et sont retentées.

## Interface web

L’interface est servie par FastAPI à `/app/`. Elle permet d’exécuter les requêtes fonctionnelles Q1–Q8 : consultation des passages et expositions dans Neo4j, historique et contacts d’un animal, comptage des visites sur une période, recherche des animaux d’un éleveur et agrégations MongoDB. Elle permet également de consulter une fiche animale et de déclarer un mouvement idempotent.

## Expérience de panne E4

Le 3 décembre 2026, le script `scripts/mongo_failover.ps1` a arrêté le secondaire `mongo2`. Pendant la panne, `rs.status()` indiquait `mongo2` inaccessible (`health: 0`), tandis que `mongo1` restait `PRIMARY` et `mongo3` `SECONDARY`. Après le redémarrage et une attente de dix secondes, les trois membres étaient sains : `mongo1` `PRIMARY`, `mongo2` et `mongo3` `SECONDARY` (`health: 1`). La lecture `GET /animaux/A000001` a répondu après le rétablissement. La continuité de l’API pendant l’intervalle exact de panne n’a pas été mesurée.

## Index E8

La recherche `db.animaux.find({ eleveur_id: "E0001" })` a été mesurée avec `explain("executionStats")` sur 100 000 animaux, avant puis après la création de l’index `eleveur_id`. Les deux mesures ont retourné 18 documents. Avant l’index, MongoDB a examiné 100 000 documents et 0 clé en 2 055 ms. Après l’index, il a examiné 18 documents et 18 clés en 5 ms. Les temps sont ceux d’une exécution et peuvent varier selon la charge.

## Agrégation E6

Le pipeline MongoDB groupe les animaux par `eleveur_id`, puis compte les mouvements par marché. Le script `scripts/mongo_analytics.js` conserve ces requêtes et les mesures d’index dans un résultat reproductible.

## Conclusion

Les modèles, l'API, le worker, le générateur et les scripts d'analyse sont présents. Les essais E4 et E8 ont été exécutés sur le cluster et le jeu de données final. L'essai E4 confirme le maintien du primaire et le retour du secondaire; E8 montre la réduction du parcours de 100 000 documents à 18 pour la recherche testée.
