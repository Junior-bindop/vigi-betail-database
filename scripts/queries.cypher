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

// =====================================================================
// PHASE 4 : Traitements Analytiques (Exigence E6 / Membre 2)
// =====================================================================

// Q_ANALYTIQUE_1 : Comptage des mouvements par marché (Warm Cache ~626 ms)
MATCH (a:Animal)-[r:PASSE_PAR]->(m:Marche)
RETURN m.id AS code_marche, 
       m.nom AS nom_marche, 
       m.region AS region, 
       count(r) AS total_mouvements
ORDER BY total_mouvements DESC
LIMIT 10;

// Q_ANALYTIQUE_2 : Marchés super-propagateurs avec bêtes infectées (Warm Cache ~716 ms)
MATCH (a:Animal {statut: 'INFECTE'})-[r:PASSE_PAR]->(m:Marche)
RETURN m.id AS code_marche, 
       m.nom AS nom_marche, 
       count(a) AS total_animaux_infectes
ORDER BY total_animaux_infectes DESC
LIMIT 5;