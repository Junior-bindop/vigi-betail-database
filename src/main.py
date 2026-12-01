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