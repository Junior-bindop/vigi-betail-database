print("Avant index : recherche des animaux de l'eleveur E1");
printjson(db.animaux.find({ eleveur_id: "E1" }).explain("executionStats"));

db.animaux.createIndex({ eleveur_id: 1 });

print("Apres index : meme recherche");
printjson(db.animaux.find({ eleveur_id: "E1" }).explain("executionStats"));

print("Q7 : nombre d'animaux par eleveur");
printjson(
  db.animaux
    .aggregate([
      { $group: { _id: "$eleveur_id", nombre_animaux: { $sum: 1 } } },
      { $sort: { _id: 1 } },
    ])
    .toArray(),
);