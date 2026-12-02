"""HTTP API for animal records and MongoDB's movement outbox."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from functools import lru_cache
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

load_dotenv()

app = FastAPI(title="VigiBétail API", version="0.1.0")


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    uri = os.getenv(
        "MONGO_URI", "mongodb://localhost:27017/?directConnection=true"
    )
    return MongoClient(uri, serverSelectionTimeoutMS=3000)


def get_database():
    return get_mongo_client()[os.getenv("MONGO_DB", "vigi_betail")]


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


@app.get("/animaux/{animal_id}")
def get_animal(animal_id: str, database=Depends(get_database)):
    animal = database["animaux"].find_one({"id": animal_id})
    if animal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Animal introuvable")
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
    }

    try:
        result = outbox.update_one(
            {"cle_idempotence": idempotency_key},
            {"$setOnInsert": event},
            upsert=True,
        )
        created = result.upserted_id is not None
    except DuplicateKeyError:
        # A concurrent request may win the unique-key upsert race.
        created = False

    existing = outbox.find_one({"cle_idempotence": idempotency_key})
    if existing is None:
        raise HTTPException(status_code=503, detail="Événement non confirmé dans l’outbox")

    if any(existing.get(field) != value for field, value in payload.items()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cette clé d’idempotence est déjà associée à un autre mouvement",
        )

    return {
        "mouvement_id": existing["mouvement_id"],
        "statut": existing["statut"],
        "created": created,
    }


from fastapi import FastAPI, HTTPException
from pymongo import MongoClient
from neo4j import GraphDatabase
import os

app = FastAPI(
    title="API VigiBétail — Surveillance des Épizooties",
    description="API hybride MongoDB (fiches/documents) et Neo4j (graphe de contacts)",
    version="1.0.0"
)

# 1. Connexion MongoDB (Géré principalement par Membre 1)
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/?directConnection=true")
mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client["vigibetail_db"]

# 2. Connexion Neo4j (Géré par Membre 2)
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=("neo4j", "password"))

@app.get("/")
def racine():
    return {
        "projet": "P03 - VigiBétail",
        "statut": "API en ligne",
        "documentation": "/docs"
    }

# -------------------------------------------------------------
# ROUTE BINDOP : Lecture fiche animal dans MongoDB
# -------------------------------------------------------------
@app.get("/animaux/{animal_id}")
def get_animal(animal_id: str):
    animal = mongo_db.animaux.find_one({"_id": animal_id}, {"_id": 0})
    if not animal:
        raise HTTPException(status_code=404, detail="Animal introuvable dans MongoDB")
    return animal

# -------------------------------------------------------------
# ROUTE BILE : Traçage de contacts dans Neo4j
# -------------------------------------------------------------
@app.get("/marches/{marche_id}/contacts")
def get_contacts_marche(marche_id: str):
    """
    Exigence E2 / Q1 & Q2 : Retrouve tous les animaux ayant transité par un marché
    et identifie ceux en contact potentiel avec des animaux infectés.
    """
    query = """
    MATCH (a:Animal)-[r:PASSE_PAR]->(m:Marche {id: $m_id})
    RETURN a.id AS animal_id, 
           a.espece AS espece, 
           a.statut AS statut_sanitaire, 
           r.date AS date_passage
    ORDER BY r.date DESC
    LIMIT 100
    """
    
    contacts = []
    with neo4j_driver.session() as session:
        result = session.run(query, m_id=marche_id)
        for record in result:
            contacts.append({
                "animal_id": record["animal_id"],
                "espece": record["espece"],
                "statut_sanitaire": record["statut_sanitaire"],
                "date_passage": record["date_passage"]
            })

    if not contacts:
        # Vérifier si le marché existe
        with neo4j_driver.session() as session:
            marche_existe = session.run("MATCH (m:Marche {id: $m_id}) RETURN m", m_id=marche_id).single()
        if not marche_existe:
            raise HTTPException(status_code=404, detail=f"Marché {marche_id} introuvable")

    return {
        "marche_id": marche_id,
        "total_contacts_trouves": len(contacts),
        "animaux": contacts
    }