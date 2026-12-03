const eleveurId = "E0001";

print("E8 : recherche par eleveur avant index");
if (db.animaux.getIndexes().some((index) => index.name === "eleveur_id_1")) {
  db.animaux.dropIndex("eleveur_id_1");
}
printjson(db.animaux.find({ eleveur_id: eleveurId }).explain("executionStats"));

db.animaux.createIndex({ eleveur_id: 1 });

print("E8 : recherche par eleveur apres index");
printjson(db.animaux.find({ eleveur_id: eleveurId }).explain("executionStats"));

print("Q6 : animaux d'un eleveur");
printjson(db.animaux.find({ eleveur_id: eleveurId }).toArray());

print("Q7 : nombre d'animaux par eleveur");
printjson(
  db.animaux
    .aggregate([
      { $group: { _id: "$eleveur_id", nombre_animaux: { $sum: 1 } } },
      { $sort: { _id: 1 } },
    ])
    .toArray(),
);

print("Q8 : nombre de mouvements par marche");
printjson(
  db.mouvements
    .aggregate([
      { $group: { _id: "$marche_id", nombre_mouvements: { $sum: 1 } } },
      { $sort: { _id: 1 } },
    ])
    .toArray(),
);
