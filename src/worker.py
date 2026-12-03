"""Synchronize pending MongoDB movement events to Neo4j."""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from dotenv import load_dotenv
from neo4j import GraphDatabase
from pymongo import MongoClient
from pymongo.collection import Collection

load_dotenv()

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 2
BATCH_SIZE = 50

SYNC_MOVEMENT_QUERY = """
MERGE (a:Animal {id: $animal_id})
MERGE (m:Marche {id: $marche_id})
MERGE (a)-[r:PASSE_PAR {key: $key}]->(m)
ON CREATE SET r.date = $date, r.mouvement_id = $mouvement_id
RETURN a.id AS animal, m.id AS marche
"""


def _movement_payload(event: dict[str, Any]) -> dict[str, Any]:
    payload = event.get("payload", event)
    animal_id = payload.get("animal_id")
    marche_id = payload.get("marche_id")
    key = event.get("cle_idempotence") or payload.get("cle_idempotence")
    movement_date = payload.get("date")

    if not all((animal_id, marche_id, key, movement_date)):
        raise ValueError("Événement incomplet : animal_id, marche_id, date et cle_idempotence sont requis")

    if isinstance(movement_date, datetime):
        movement_date = movement_date.isoformat()
    elif not isinstance(movement_date, str):
        raise ValueError("La date de mouvement doit être une chaîne ou un datetime")

    return {
        "animal_id": animal_id,
        "marche_id": marche_id,
        "date": movement_date,
        "key": key,
        "mouvement_id": event.get("mouvement_id") or payload.get("mouvement_id"),
    }


def synchronize_event(graph_driver: Any, event: dict[str, Any]) -> None:
    payload = _movement_payload(event)
    with graph_driver.session() as session:
        result = session.run(SYNC_MOVEMENT_QUERY, **payload)
        result.consume()


def process_pending_events(
    outbox: Collection,
    graph_driver: Any,
    batch_size: int = BATCH_SIZE,
) -> tuple[int, int]:
    now = datetime.now(timezone.utc)
    pending = outbox.find(
        {
            "statut": "pending",
            "$or": [
                {"next_attempt_at": {"$exists": False}},
                {"next_attempt_at": {"$lte": now}},
            ],
        }
    ).limit(batch_size)

    processed = 0
    failed = 0
    for event in pending:
        event_id = event["_id"]
        try:
            synchronize_event(graph_driver, event)
        except Exception as error:
            failed += 1
            attempts = event.get("tentatives", 0) + 1
            retry_delay = min(2**attempts, 60)
            logger.exception("Échec de synchronisation de l'événement %s", event_id)
            outbox.update_one(
                {"_id": event_id},
                {
                    "$set": {
                        "derniere_erreur": str(error),
                        "next_attempt_at": now + timedelta(seconds=retry_delay),
                    },
                    "$inc": {"tentatives": 1},
                },
            )
            continue

        outbox.update_one(
            {"_id": event_id},
            {
                "$set": {"statut": "processed", "traite_a": now},
                "$unset": {"derniere_erreur": "", "next_attempt_at": ""},
            },
        )
        processed += 1
        logger.info("Mouvement synchronisé : %s", event.get("cle_idempotence", event_id))

    return processed, failed


def run_worker() -> None:
    mongo_client = MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017/?directConnection=true"),
        serverSelectionTimeoutMS=3000,
    )
    database = mongo_client[os.getenv("MONGO_DB", "vigi_betail")]
    outbox: Collection = database["outbox"]
    outbox.create_index([("statut", 1), ("created_at", 1)])

    graph_driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=(
            os.getenv("NEO4J_USER", "neo4j"),
            os.getenv("NEO4J_PASSWORD", "change-me-before-starting"),
        ),
    )

    logger.info("Worker outbox démarré ; base MongoDB : %s", database.name)
    try:
        while True:
            try:
                process_pending_events(outbox, graph_driver)
            except Exception:
                logger.exception("Erreur lors de la lecture de l'outbox")
            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        graph_driver.close()
        mongo_client.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_worker()
