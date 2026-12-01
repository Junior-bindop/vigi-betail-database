# Modèle de Données Orienté Graphe — Neo4j (VigiBétail P03)

## 1. Rôle de Neo4j dans l'architecture
Neo4j stocke le réseau épidémiologique et les flux de transmission. Contrairement à MongoDB qui stocke les fiches détaillées sous forme de documents, Neo4j est optimisé pour les traversées de relations en mémoire (Index-Free Adjacency). Il permet de détecter instantanément les chaînes de contamination et les contacts entre animaux lors des transits sur les marchés.

## 2. Nœuds (Labels et Propriétés)

### a. (:Animal)
Représente une bête suivie individuellement.
- id (STRING, Unique) : Identifiant unique (ex: "ANM-000001")
- espece (STRING) : Ex. "Bovin", "Caprin", "Ovin", "Porcin"
- statut (STRING) : "SAIN", "SUSPECT", "INFECTE"

### b. (:Marche)
Représente un point de rassemblement / marché à bétail.
- id (STRING, Unique) : Identifiant du marché (ex: "M01", "MKT-001")
- nom (STRING) : Nom du marché (ex: "Marché de Meiganga")
- region (STRING) : Région administrative (ex: "Adamaoua")

### c. (:Eleveur)
Représente l'exploitant propriétaire.
- id (STRING, Unique) : Identifiant unique (ex: "ELV-001")
- nom (STRING) : Nom de l'éleveur
- localite (STRING) : Ville ou village de résidence

---

## 3. Relations (Types et Propriétés)

### a. (:Animal)-[:APPARTIENT_A]->(:Eleveur)
- Indique à quel éleveur appartient l'animal.
- Cardinalité : Plusieurs animaux vers un seul éleveur ($N \to 1$).

### b. (:Animal)-[:PASSE_PAR {date, key}]->(:Marche)
- Modélise le transit d'un animal sur un marché donné.
- Propriétés portées par l'arête :
  - date (STRING/DATETIME) : Date du passage sur le marché.
  - key (STRING, Unique) : Clé d'idempotence pour éviter les doublons lors des écritures concurrentes.

---

## 4. Visualisation conceptuelle

      (:Eleveur)
          ^
          | [:APPARTIENT_A]
          |
       (:Animal) ---[:PASSE_PAR {date}]---> (:Marche) <---[:PASSE_PAR {date}]--- (:Animal)