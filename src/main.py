"""HTTP API for MongoDB animal records and Neo4j movement contacts."""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.staticfiles import StaticFiles
from neo4j import GraphDatabase
from pydantic import BaseModel
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

load_dotenv()

app = FastAPI(
    title="VigiBétail API",
    description="API hybride MongoDB et Neo4j pour le suivi des animaux.",
    version="1.0.0",
)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount(
    "/app",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    uri = os.getenv(
        "MONGO_URI", "mongodb://localhost:27017/?directConnection=true"
    )
    return MongoClient(uri, serverSelectionTimeoutMS=3000)


def get_database():
    return get_mongo_client()[os.getenv("MONGO_DB", "vigi_betail")]


@lru_cache(maxsize=1)
def get_neo4j_driver():
    return GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=(
            os.getenv("NEO4J_USER", "neo4j"),
            os.getenv("NEO4J_PASSWORD", "change-me-before-starting"),
        ),
    )


class MouvementCreate(BaseModel):
    animal_id: str
    marche_id: str
    date: datetime
    eleveur_id: str | None = None


def serialize_document(document: dict) -> dict:
    result = dict(document)
    if "_id" in result:
        result["_id"] = str(result["_id"])
    return result


def graph_date(value: object) -> str | None:
    return str(value) if value is not None else None


def market_exists(graph_driver, market_id: str) -> bool:
    with graph_driver.session() as session:
        return (
            session.run(
                "MATCH (m:Marche {id: $m_id}) RETURN m.id AS id",
                m_id=market_id,
            ).single()
            is not None
        )


def same_movement_value(field: str, stored: object, requested: object) -> bool:
    if (
        field != "date"
        or not isinstance(stored, datetime)
        or not isinstance(requested, datetime)
    ):
        return stored == requested

    stored_utc = (
        stored.replace(tzinfo=timezone.utc)
        if stored.tzinfo is None
        else stored.astimezone(timezone.utc)
    )
    requested_utc = (
        requested.replace(tzinfo=timezone.utc)
        if requested.tzinfo is None
        else requested.astimezone(timezone.utc)
    )
    return stored_utc == requested_utc


@app.get("/")
def root():
    return {
        "projet": "P03 - VigiBétail",
        "statut": "API en ligne",
        "documentation": "/docs",
        "interface": "/app/",
    }


@app.get("/animaux/{animal_id}")
def get_animal(animal_id: str, database=Depends(get_database)):
    animal = database["animaux"].find_one({"id": animal_id})
    if animal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Animal introuvable",
        )
    return serialize_document(animal)


@app.get("/marches/{marche_id}/animaux")
def get_market_animals(
    marche_id: str,
    graph_driver=Depends(get_neo4j_driver),
):
    query = """
    MATCH (a:Animal)-[:PASSE_PAR]->(m:Marche {id: $m_id})
    RETURN DISTINCT a.id AS animal_id,
           a.espece AS espece,
           a.statut AS statut_sanitaire
    ORDER BY animal_id
    """
    with graph_driver.session() as session:
        animals = [dict(record) for record in session.run(query, m_id=marche_id)]

    if not animals and not market_exists(graph_driver, marche_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Marché {marche_id} introuvable",
        )

    return {
        "marche_id": marche_id,
        "total_animaux": len(animals),
        "animaux": animals,
    }


@app.get("/marches/{marche_id}/expositions")
def get_market_exposures(
    marche_id: str,
    fenetre_jours: int = Query(default=1, ge=0, le=30),
    graph_driver=Depends(get_neo4j_driver),
):
    query = """
    MATCH (m:Marche {id: $m_id})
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
        AND exposureDay.day <= infectedDay.day + duration({days: $days})
    ] AS exposureDay
    UNWIND exposureDay.visits AS exposedVisit
    WITH m, sickVisit, exposedVisit
    WHERE exposedVisit.animal_id <> sickVisit.animal_id
    RETURN DISTINCT sickVisit.animal_id AS animal_infecte,
           exposedVisit.animal_id AS animal_expose,
           m.id AS marche_id,
           sickVisit.date_visite AS date_visite
    ORDER BY animal_infecte, animal_expose
    """
    with graph_driver.session() as session:
        exposures = [
            {
                "animal_infecte": record["animal_infecte"],
                "animal_expose": record["animal_expose"],
                "marche_id": record["marche_id"],
                "date_visite": graph_date(record["date_visite"]),
            }
            for record in session.run(
                query,
                m_id=marche_id,
                days=fenetre_jours,
            )
        ]

    if not exposures and not market_exists(graph_driver, marche_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Marché {marche_id} introuvable",
        )

    return {
        "marche_id": marche_id,
        "fenetre_jours": fenetre_jours,
        "total_expositions": len(exposures),
        "expositions": exposures,
    }


@app.get("/animaux/{animal_id}/mouvements")
def get_animal_movements(
    animal_id: str,
    graph_driver=Depends(get_neo4j_driver),
):
    query = """
    MATCH (a:Animal {id: $animal_id})-[r:PASSE_PAR]->(m:Marche)
    RETURN a.id AS animal_id,
           m.id AS marche_id,
           r.date AS date,
           r.mouvement_id AS mouvement_id,
           r.key AS cle_idempotence
    ORDER BY date
    """
    with graph_driver.session() as session:
        movements = [
            {
                "animal_id": record["animal_id"],
                "marche_id": record["marche_id"],
                "date": graph_date(record["date"]),
                "mouvement_id": record["mouvement_id"],
                "cle_idempotence": record["cle_idempotence"],
            }
            for record in session.run(query, animal_id=animal_id)
        ]
        exists = bool(movements) or (
            session.run(
                "MATCH (a:Animal {id: $animal_id}) RETURN a.id AS id",
                animal_id=animal_id,
            ).single()
            is not None
        )

    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Animal {animal_id} introuvable dans Neo4j",
        )

    return {"animal_id": animal_id, "total_mouvements": len(movements), "mouvements": movements}


@app.get("/animaux/{animal_id}/expositions")
def get_animal_exposures(
    animal_id: str,
    fenetre_jours: int = Query(default=1, ge=0, le=30),
    graph_driver=Depends(get_neo4j_driver),
):
    with graph_driver.session() as session:
        animal = session.run(
            "MATCH (a:Animal {id: $animal_id}) RETURN a.statut AS statut",
            animal_id=animal_id,
        ).single()
        if animal is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Animal {animal_id} introuvable dans Neo4j",
            )

        exposures = []
        if animal["statut"] == "INFECTE":
            query = """
            MATCH (sick:Animal {id: $animal_id, statut: "INFECTE"})-[sickVisit:PASSE_PAR]->(m:Marche)
            MATCH (exposed:Animal)-[exposedVisit:PASSE_PAR]->(m)
            WHERE exposed.id <> sick.id
              AND date(exposedVisit.date) >= date(sickVisit.date)
              AND date(exposedVisit.date) <= date(sickVisit.date) + duration({days: $days})
            RETURN DISTINCT exposed.id AS animal_expose,
                   m.id AS marche_id,
                   sickVisit.date AS date_visite
            ORDER BY animal_expose
            """
            exposures = [
                {
                    "animal_expose": record["animal_expose"],
                    "marche_id": record["marche_id"],
                    "date_visite": graph_date(record["date_visite"]),
                }
                for record in session.run(
                    query,
                    animal_id=animal_id,
                    days=fenetre_jours,
                )
            ]

    return {
        "animal_id": animal_id,
        "statut_sanitaire": animal["statut"],
        "fenetre_jours": fenetre_jours,
        "total_expositions": len(exposures),
        "expositions": exposures,
    }


@app.get("/marches/{marche_id}/visites")
def get_market_visit_count(
    marche_id: str,
    date_debut: date,
    date_fin: date,
    graph_driver=Depends(get_neo4j_driver),
):
    if date_debut > date_fin:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_debut doit être antérieure ou égale à date_fin",
        )

    query = """
    MATCH (m:Marche {id: $m_id})
    OPTIONAL MATCH (:Animal)-[r:PASSE_PAR]->(m)
    WHERE date(r.date) >= date($date_debut)
      AND date(r.date) <= date($date_fin)
    RETURN m.id AS marche_id, count(r) AS nombre_visites
    """
    with graph_driver.session() as session:
        record = session.run(
            query,
            m_id=marche_id,
            date_debut=date_debut.isoformat(),
            date_fin=date_fin.isoformat(),
        ).single()

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Marché {marche_id} introuvable",
        )

    return {
        "marche_id": record["marche_id"],
        "date_debut": date_debut.isoformat(),
        "date_fin": date_fin.isoformat(),
        "nombre_visites": record["nombre_visites"],
    }


@app.get("/eleveurs/{eleveur_id}/animaux")
def get_farmer_animals(eleveur_id: str, database=Depends(get_database)):
    farmer = database["eleveurs"].find_one({"id": eleveur_id})
    if farmer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Éleveur {eleveur_id} introuvable",
        )

    animals = [
        serialize_document(document)
        for document in database["animaux"]
        .find({"eleveur_id": eleveur_id})
        .sort("id", 1)
    ]
    return {
        "eleveur_id": eleveur_id,
        "total_animaux": len(animals),
        "animaux": animals,
    }


@app.get("/statistiques/animaux-par-eleveur")
def get_animal_counts_by_farmer(database=Depends(get_database)):
    counts = list(
        database["animaux"].aggregate(
            [
                {
                    "$group": {
                        "_id": "$eleveur_id",
                        "nombre_animaux": {"$sum": 1},
                    }
                },
                {"$sort": {"_id": 1}},
            ]
        )
    )
    return {
        "total_eleveurs": len(counts),
        "resultats": [
            {
                "eleveur_id": item["_id"],
                "nombre_animaux": item["nombre_animaux"],
            }
            for item in counts
        ],
    }


@app.get("/statistiques/mouvements-par-marche")
def get_movement_counts_by_market(database=Depends(get_database)):
    counts = list(
        database["mouvements"].aggregate(
            [
                {
                    "$group": {
                        "_id": "$marche_id",
                        "nombre_mouvements": {"$sum": 1},
                    }
                },
                {"$sort": {"_id": 1}},
            ]
        )
    )
    return {
        "total_marches": len(counts),
        "resultats": [
            {
                "marche_id": item["_id"],
                "nombre_mouvements": item["nombre_mouvements"],
            }
            for item in counts
        ],
    }


@app.post("/mouvements", status_code=status.HTTP_202_ACCEPTED)
def create_movement(
    movement: MouvementCreate,
    idempotency_key: str = Header(
        ..., alias="Idempotency-Key", min_length=1, max_length=128
    ),
    database=Depends(get_database),
):
    outbox: Collection = database["outbox"]
    outbox.create_index("cle_idempotence", unique=True)

    payload = movement.model_dump()
    event = {
        **payload,
        "mouvement_id": str(uuid4()),
        "cle_idempotence": idempotency_key,
        "statut": "pending",
        "created_at": datetime.now(timezone.utc),
        "tentatives": 0,
    }

    try:
        result = outbox.update_one(
            {"cle_idempotence": idempotency_key},
            {"$setOnInsert": event},
            upsert=True,
        )
        created = result.upserted_id is not None
    except DuplicateKeyError:
        created = False

    existing = outbox.find_one({"cle_idempotence": idempotency_key})
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Événement non confirmé dans l’outbox",
        )

    if any(
        not same_movement_value(field, existing.get(field), value)
        for field, value in payload.items()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cette clé d’idempotence est déjà associée à un autre mouvement",
        )

    return {
        "mouvement_id": existing["mouvement_id"],
        "statut": existing["statut"],
        "created": created,
    }


@app.get("/marches/{marche_id}/contacts")
def get_contacts_marche(
    marche_id: str,
    graph_driver=Depends(get_neo4j_driver),
):
    query = """
    MATCH (a:Animal)-[r:PASSE_PAR]->(m:Marche {id: $m_id})
    RETURN a.id AS animal_id,
           a.espece AS espece,
           a.statut AS statut_sanitaire,
           r.date AS date_passage
    ORDER BY r.date DESC
    LIMIT 100
    """
    with graph_driver.session() as session:
        contacts = [
            {
                "animal_id": record["animal_id"],
                "espece": record["espece"],
                "statut_sanitaire": record["statut_sanitaire"],
                "date_passage": (
                    graph_date(record["date_passage"])
                ),
            }
            for record in session.run(query, m_id=marche_id)
        ]

    if not contacts:
        with graph_driver.session() as session:
            market = session.run(
                "MATCH (m:Marche {id: $m_id}) RETURN m.id AS id",
                m_id=marche_id,
            ).single()
        if market is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Marché {marche_id} introuvable",
            )

    return {
        "marche_id": marche_id,
        "total_contacts_trouves": len(contacts),
        "animaux": contacts,
    }
