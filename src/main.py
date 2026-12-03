"""HTTP API for MongoDB animal records and Neo4j movement contacts."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from functools import lru_cache
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, status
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
                    str(record["date_passage"])
                    if record["date_passage"] is not None
                    else None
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
