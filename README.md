# VigiBétail

P03 : suivi des animaux et de leurs déplacements pour la surveillance des épizooties, avec MongoDB et Neo4j.

## Auteurs

- Membre 1 : Junior-bindop
- Membre 2 : à renseigner

## Requêtes fonctionnelles

- Q1 : lister les animaux passés par un marché donné.
- Q2 : retrouver les animaux exposés à un animal malade via les marchés fréquentés.
- Q3 : lister les mouvements d’un animal.
- Q4 : retrouver les animaux exposés à un animal malade via les marchés fréquentés.
- Q5 : compter les visites d’un marché sur une période donnée.
- Q6 : lister les animaux d’un éleveur.
- Q7 : compter les animaux par éleveur.
- Q8 : compter les mouvements par marché.

## Démarrage MongoDB

Prérequis : Docker Desktop et Python 3.11 ou plus récent.

```powershell
docker compose up -d
docker exec mongo1 mongosh --eval "rs.initiate({_id: 'rs0', members: [{_id: 0, host: 'mongo1:27017'}, {_id: 1, host: 'mongo2:27017'}, {_id: 2, host: 'mongo3:27017'}]})"
```

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn src.main:app --reload
```

L’API est disponible sur `http://127.0.0.1:8000`; sa documentation interactive est sur `/docs`. Le Compose expose MongoDB uniquement sur la machine locale. L’URI par défaut utilise une connexion directe au nœud local; pour un client dans le réseau Docker, définir `MONGO_URI=mongodb://mongo1:27017,mongo2:27017,mongo3:27017/?replicaSet=rs0`.

Lancer les tests avec `python -m pytest -q`.

## API

- `GET /animaux/{animal_id}` : retourne la fiche MongoDB de l’animal ou `404`.
- `GET /marches/{marche_id}/animaux` (Q1) et `/marches/{marche_id}/expositions` (Q2) : passages et expositions dans un marché.
- `GET /animaux/{animal_id}/mouvements` (Q3) et `/animaux/{animal_id}/expositions` (Q4) : historique et contacts d’un animal infecté.
- `GET /marches/{marche_id}/visites?date_debut=AAAA-MM-JJ&date_fin=AAAA-MM-JJ` (Q5) : compte les passages sur une période inclusive.
- `GET /eleveurs/{eleveur_id}/animaux` (Q6), `/statistiques/animaux-par-eleveur` (Q7) et `/statistiques/mouvements-par-marche` (Q8) : consultations et agrégations MongoDB.
- `POST /mouvements` : ajoute un mouvement à l’outbox. L’en-tête `Idempotency-Key` est obligatoire; réutiliser la clé et le même contenu ne crée pas de doublon, tandis qu’un contenu différent retourne `409`.

Exemple de corps pour `POST /mouvements` :

```json
{
	"animal_id": "A001",
	"marche_id": "M01",
	"date": "2026-11-30T10:00:00Z",
	"eleveur_id": "E1"
}
```

## Interface web

Démarrer l’API FastAPI comme indiqué ci-dessus, puis ouvrir `http://127.0.0.1:8000/app/`. L’interface donne accès aux requêtes fonctionnelles Q1–Q8, aux fiches et historiques d’animaux ainsi qu’à la déclaration idempotente d’un mouvement. Les essais d’administration E4/E8 restent dans les scripts documentés ci-dessous. La documentation interactive de l’API reste disponible sur `/docs`.

## Mesures MongoDB

Après l’import des données, exécuter `mongosh "mongodb://localhost:27017/?directConnection=true" vigi_betail scripts/mongo_analytics.js` pour afficher les statistiques `explain` avant/après indexation et l’agrégation Q7. Les résultats dépendent du jeu de données chargé.

Pour l’expérience de panne demandée, garder l’API active, exécuter `docker stop mongo2`, vérifier les requêtes, puis redémarrer le nœud avec `docker start mongo2`. Cette expérience teste la perte d’un secondaire; pour tester l’élection d’un nouveau primaire, arrêter le primaire courant au lieu de supposer que `mongo2` est primaire.

Sous PowerShell, le script `scripts/mongo_failover.ps1` localise automatiquement un nœud secondaire, l’arrête, affiche `rs.status()` pendant la panne, puis le redémarre.

## Modèles

Voir [docs/modele/mongodb.md](docs/modele/mongodb.md) et [docs/modele/neo4j.md](docs/modele/neo4j.md). Les requêtes Cypher, le générateur, le worker du membre 2 et l’interface web sont disponibles dans `scripts/queries.cypher`, `data/generate.py`, `src/worker.py` et `frontend/`.