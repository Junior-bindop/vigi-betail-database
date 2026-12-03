# Modèle de Données Orienté Graphe — Neo4j (VigiBétail P03)

## 1. Rôle de Neo4j dans l'architecture
Neo4j stocke le réseau épidémiologique et les flux de transmission. Contrairement à MongoDB qui stocke les fiches détaillées sous forme de documents, Neo4j est optimisé pour les traversées de relations en mémoire (Index-Free Adjacency). Il permet de détecter instantanément les chaînes de contamination et les contacts entre animaux lors des transits sur les marchés.

## 2. Nœuds (Labels et Propriétés)

### a. (:Animal)
Représente une bête suivie individuellement.
- id (STRING, Unique) : Identifiant fonctionnel partagé avec MongoDB (ex: "A000001")
- espece (STRING) : Ex. "Bovin", "Caprin", "Ovin", "Porcin"
- statut (STRING) : "SAIN", "SUSPECT", "INFECTE"
- eleveur_id (STRING) : Identifiant de l'éleveur propriétaire

### b. (:Marche)
Représente un point de rassemblement / marché à bétail.
- id (STRING, Unique) : Identifiant du marché (ex: "M01", "MKT-001")
- nom (STRING) : Nom du marché (ex: "Marché de Meiganga")
- region (STRING) : Région administrative (ex: "Adamaoua")

### c. (:Eleveur)
Représente l'exploitant propriétaire.
- id (STRING, Unique) : Identifiant fonctionnel partagé avec MongoDB (ex: "E0001")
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

## 4. Synchronisation de l'outbox

L'API écrit les mouvements dans MongoDB avec `statut: "pending"`. Le worker consomme les événements dans cet état, crée la relation `PASSE_PAR` avec une clé `key` idempotente, puis marque l'événement `processed`. En cas d'erreur, il garde l'événement en attente, enregistre l'erreur et programme une nouvelle tentative.

Les variables `MONGO_URI`, `MONGO_DB`, `NEO4J_URI`, `NEO4J_USER` et `NEO4J_PASSWORD` sont partagées par l'API, le générateur et le worker via `.env`.

## Lancement et génération

Copier `.env.example` vers `.env`, puis démarrer les services avec `docker compose up -d`. Initialiser le replica set MongoDB avec la commande du README. L'API se lance avec `uvicorn src.main:app --reload` et le worker dans un second terminal avec `python -m src.worker`.

`python data/generate.py` génère par défaut 300 marchés, 5 000 éleveurs, 100 000 animaux et 1 000 000 de mouvements. Les volumes peuvent être réduits pour un essai, par exemple `python data/generate.py --animals 100 --movements 500 --markets 10 --farmers 20`. Le générateur refuse de remplacer des collections déjà remplies sauf si `--reset` est fourni explicitement; cette option efface les collections ciblées dans MongoDB et les nœuds générés identifiés dans Neo4j.

Les requêtes d'exposition Q2/Q4 considèrent comme exposés les animaux présents au même marché pendant la visite d'un animal infecté et dans les `fenetre_jours` suivants. Cette fenêtre est un paramètre métier à adapter aux consignes de l'évaluation.

---

## 5. Visualisation conceptuelle

      (:Eleveur)
          ^
          | [:APPARTIENT_A]
          |
       (:Animal) ---[:PASSE_PAR {date}]---> (:Marche) <---[:PASSE_PAR {date}]--- (:Animal)