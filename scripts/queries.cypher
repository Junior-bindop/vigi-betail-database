:param fenetre_jours => 1;
:param marche_id => "M001";
:param animal_id => "A000001";
:param date_debut => "2026-01-01";
:param date_fin => "2026-12-31";

// Q1 : lister les animaux ayant visité un marché donné.
MATCH (a:Animal)-[:PASSE_PAR]->(m:Marche {id: $marche_id})
RETURN DISTINCT a.id AS animal_id, a.espece AS espece, a.statut AS statut
ORDER BY animal_id;

// Q2 : animaux exposés à un animal infecté au marché sélectionné.
// La fenêtre d'exposition est un paramètre métier, exprimé en jours.
MATCH (m:Marche {id: $marche_id})
MATCH (animal:Animal)-[visit:PASSE_PAR]->(m)
WITH m,
     date(visit.date) AS visitDay,
     collect({
       animal_id: animal.id,
       infecte: animal.statut = "INFECTE",
       date_visite: visit.date
     }) AS visits
WITH m, collect({day: visitDay, visits: visits}) AS visitsByDay
UNWIND visitsByDay AS infectedDay
UNWIND [visit IN infectedDay.visits WHERE visit.infecte] AS sickVisit
UNWIND [
  exposureDay IN visitsByDay
  WHERE exposureDay.day >= infectedDay.day
    AND exposureDay.day <= infectedDay.day + duration({days: $fenetre_jours})
] AS exposureDay
UNWIND exposureDay.visits AS exposedVisit
WITH m, sickVisit, exposedVisit
WHERE exposedVisit.animal_id <> sickVisit.animal_id
RETURN DISTINCT sickVisit.animal_id AS animal_infecte,
       exposedVisit.animal_id AS animal_expose,
       m.id AS marche_id,
       sickVisit.date_visite AS date_visite
ORDER BY animal_infecte, animal_expose;

// Q3 : historique chronologique des mouvements d'un animal.
MATCH (a:Animal {id: $animal_id})-[r:PASSE_PAR]->(m:Marche)
RETURN a.id AS animal_id,
       m.id AS marche_id,
       r.date AS date,
       r.mouvement_id AS mouvement_id,
       r.key AS cle_idempotence
ORDER BY date;

// Q4 : animaux exposés à un animal infecté connu.
MATCH (sick:Animal {id: $animal_id, statut: "INFECTE"})-[sickVisit:PASSE_PAR]->(m:Marche)
MATCH (exposed:Animal)-[exposedVisit:PASSE_PAR]->(m)
WHERE exposed.id <> sick.id
  AND date(exposedVisit.date) >= date(sickVisit.date)
  AND date(exposedVisit.date) <= date(sickVisit.date) + duration({days: $fenetre_jours})
RETURN DISTINCT exposed.id AS animal_expose,
       m.id AS marche_id,
       sickVisit.date AS date_visite
ORDER BY animal_expose;

// Q5 : nombre de visites d'un marché dans un intervalle inclusif.
MATCH (:Animal)-[r:PASSE_PAR]->(m:Marche {id: $marche_id})
WHERE date(r.date) >= date($date_debut)
  AND date(r.date) <= date($date_fin)
RETURN m.id AS marche_id, count(r) AS nombre_visites;

// Analyse E6 : marchés ayant reçu le plus de mouvements.
MATCH (:Animal)-[r:PASSE_PAR]->(m:Marche)
RETURN m.id AS code_marche,
       m.nom AS nom_marche,
       m.region AS region,
       count(r) AS total_mouvements
ORDER BY total_mouvements DESC
LIMIT 10;

// Analyse E6 : marchés avec le plus de passages d'animaux infectés.
MATCH (a:Animal {statut: "INFECTE"})-[r:PASSE_PAR]->(m:Marche)
RETURN m.id AS code_marche,
       m.nom AS nom_marche,
       count(DISTINCT a) AS total_animaux_infectes
ORDER BY total_animaux_infectes DESC
LIMIT 5;
