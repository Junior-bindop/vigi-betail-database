# Modèle MongoDB

La base `vigi_betail` contient les collections `animaux`, `eleveurs` et `outbox`. Les identifiants fonctionnels sont stockés dans `id`; ils restent stables entre MongoDB et Neo4j.

## `animaux`

Une fiche courante par animal. Les mouvements ne sont pas imbriqués dans la fiche afin de garder une taille stable et de les synchroniser indépendamment.

```json
{
  "id": "A001",
  "nom": "Belle",
  "espece": "bovin",
  "race": "Holstein",
  "date_naissance": "2023-04-12",
  "eleveur_id": "E1"
}
```

Index : `id` unique et `eleveur_id` pour les recherches par éleveur. `id` est présent dans le document en plus de `_id` afin de conserver le même identifiant fonctionnel que Neo4j et que l'API.

## `eleveurs`

Les coordonnées et l’identifiant fonctionnel de chaque éleveur.

```json
{
  "id": "E1",
  "nom": "Ferme des Prés",
  "commune": "Laval",
  "telephone": "555-0101"
}
```

Index : `id` unique.

## `outbox`

Événement de mouvement écrit par l’API dans MongoDB puis consommé par le worker pour mettre à jour Neo4j. `cle_idempotence` est unique; le worker peut reprendre les documents `pending` après un redémarrage.

```json
{
  "mouvement_id": "6adf9be2-6af2-46c1-8c11-b7e89d620ec4",
  "cle_idempotence": "declaration-2026-0001",
  "animal_id": "A001",
  "marche_id": "M01",
  "date": "2026-11-30T10:00:00Z",
  "eleveur_id": "E1",
  "statut": "pending",
  "created_at": "2026-11-30T10:01:00Z",
  "tentatives": 0
}
```

Index : `cle_idempotence` unique et (`statut`, `created_at`) pour récupérer les événements en attente. Les états sont en minuscules (`pending`, `processed`). Le document est marqué `processed` après confirmation de l’écriture dans Neo4j. En cas d'échec, le worker conserve l'événement `pending`, enregistre l'erreur et planifie une nouvelle tentative. L’écriture dans les deux bases n’est jamais effectuée dans une même transaction distribuée.

## `marches` et `mouvements`

Le générateur crée les documents des marchés et les mouvements historiques dans ces collections. Chaque mouvement contient `mouvement_id`, `cle_idempotence`, `animal_id`, `marche_id` et `date`. Les événements créés par l'API restent dans `outbox`; le worker les recopie dans Neo4j.

## Requêtes MongoDB

```javascript
// Q6 : animaux d’un éleveur
db.animaux.find({ eleveur_id: "E1" })

// Q7 : nombre d’animaux par éleveur
db.animaux.aggregate([
  { $group: { _id: "$eleveur_id", nombre_animaux: { $sum: 1 } } },
  { $sort: { _id: 1 } }
])

// Q8 : nombre de mouvements par marché
db.mouvements.aggregate([
  { $group: { _id: "$marche_id", nombre_mouvements: { $sum: 1 } } },
  { $sort: { _id: 1 } }
])
```