// =====================================================================
// PROJET P03 VigiBétail — Requêtes Neo4j Cypher
// Bilé : Neo4j & Données
// =====================================================================

// Q1 (Exigée Jalon 1) : Lister tous les animaux passés sur le marché 'M01'
MATCH (a:Animal)-[:PASSE_PAR]->(m:Marche {id: "M01"})
RETURN a;

// Variante avec filtre sur la date du jour du marché :
MATCH (a:Animal)-[r:PASSE_PAR]->(m:Marche {id: "M01"})
WHERE r.date = "2026-11-01"
RETURN a.id AS animal_id, a.espece AS espece, a.statut AS statut;