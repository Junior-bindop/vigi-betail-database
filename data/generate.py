"""Generate a deterministic MongoDB and Neo4j data set for P03."""

from __future__ import annotations

import argparse
import os
import random
from datetime import date, timedelta
from typing import Any

from dotenv import load_dotenv
from neo4j import GraphDatabase
from pymongo import MongoClient

load_dotenv()

DEFAULT_MARKETS = 300
DEFAULT_ANIMALS = 100_000
DEFAULT_MOVEMENTS = 1_000_000
DEFAULT_FARMERS = 5_000
DEFAULT_BATCH_SIZE = 5_000
SOURCE = "vigi-betail-generator"
REGIONS = ("Adamaoua", "Nord", "Extrême-Nord", "Centre", "Ouest", "Est")
PLACES = (
    "Meiganga",
    "Ngaoundéré",
    "Garoua",
    "Maroua",
    "Bafoussam",
    "Bertoua",
    "Ebolowa",
    "Limbé",
    "Kumba",
    "Foumban",
)
SPECIES = ("Bovin", "Caprin", "Ovin", "Porcin")
COLLECTIONS = ("animaux", "eleveurs", "marches", "mouvements")


def build_market(market_number: int, rng: random.Random) -> dict[str, Any]:
    region = rng.choice(REGIONS)
    market_id = f"M{market_number:03d}"
    return {
        "_id": market_id,
        "id": market_id,
        "nom": f"Marché de {rng.choice(PLACES)}",
        "region": region,
    }


def build_farmer(farmer_number: int, rng: random.Random) -> dict[str, Any]:
    farmer_id = f"E{farmer_number:04d}"
    return {
        "_id": farmer_id,
        "id": farmer_id,
        "nom": f"Éleveur {farmer_number:04d}",
        "localite": rng.choice(PLACES),
    }


def build_animal(
    animal_number: int,
    rng: random.Random,
    farmer_count: int,
) -> dict[str, Any]:
    animal_id = f"A{animal_number:06d}"
    return {
        "_id": animal_id,
        "id": animal_id,
        "espece": rng.choice(SPECIES),
        "statut_sanitaire": "SAIN" if rng.random() > 0.03 else "INFECTE",
        "eleveur_id": f"E{rng.randint(1, farmer_count):04d}",
        "date_naissance": (
            date(2026, 1, 1) - timedelta(days=rng.randint(100, 1500))
        ).isoformat(),
        "source": SOURCE,
    }


def build_movement(
    movement_number: int,
    rng: random.Random,
    animal_count: int,
    market_count: int,
) -> dict[str, Any]:
    movement_id = f"MVT-{movement_number:07d}"
    animal_id = f"A{rng.randint(1, animal_count):06d}"
    market_id = f"M{rng.randint(1, market_count):03d}"
    movement_date = (
        date(2026, 1, 1) + timedelta(days=rng.randint(0, 300))
    ).isoformat()
    idempotency_key = f"seed-{movement_id}"
    return {
        "_id": movement_id,
        "mouvement_id": movement_id,
        "cle_idempotence": idempotency_key,
        "animal_id": animal_id,
        "marche_id": market_id,
        "date": movement_date,
        "source": SOURCE,
    }


def prepare_database(database: Any, reset: bool) -> None:
    populated = [
        name
        for name in COLLECTIONS
        if database[name].count_documents({}, limit=1)
    ]
    if populated and not reset:
        raise RuntimeError(
            "Les collections de données ne sont pas vides: "
            f"{', '.join(populated)}. Utilisez --reset uniquement si vous "
            "acceptez de les remplacer."
        )
    if reset:
        for name in COLLECTIONS:
            database[name].delete_many({})


def create_mongo_indexes(database: Any) -> None:
    database["animaux"].create_index("id", unique=True)
    database["animaux"].create_index("eleveur_id")
    database["eleveurs"].create_index("id", unique=True)
    database["marches"].create_index("id", unique=True)
    database["mouvements"].create_index(
        [("marche_id", 1), ("date", 1)]
    )
    database["mouvements"].create_index("animal_id")


def seed_markets(database: Any, graph_driver: Any, count: int, rng: random.Random) -> None:
    documents = [build_market(number, rng) for number in range(1, count + 1)]
    database["marches"].insert_many(documents)
    with graph_driver.session() as session:
        result = session.run(
            """
            UNWIND $batch AS row
            MERGE (m:Marche {id: row.id})
            SET m.nom = row.nom, m.region = row.region, m.source = $source
            """,
            batch=documents,
            source=SOURCE,
        )
        result.consume()


def seed_farmers(database: Any, graph_driver: Any, count: int, rng: random.Random) -> None:
    documents = [build_farmer(number, rng) for number in range(1, count + 1)]
    database["eleveurs"].insert_many(documents)
    with graph_driver.session() as session:
        result = session.run(
            """
            UNWIND $batch AS row
            MERGE (e:Eleveur {id: row.id})
            SET e.nom = row.nom, e.localite = row.localite, e.source = $source
            """,
            batch=documents,
            source=SOURCE,
        )
        result.consume()


def seed_animals(
    database: Any,
    graph_driver: Any,
    count: int,
    farmer_count: int,
    batch_size: int,
    rng: random.Random,
) -> None:
    with graph_driver.session() as session:
        for start in range(1, count + 1, batch_size):
            batch = [
                build_animal(number, rng, farmer_count)
                for number in range(start, min(start + batch_size, count + 1))
            ]
            database["animaux"].insert_many(batch)
            result = session.run(
                """
                UNWIND $batch AS row
                MERGE (e:Eleveur {id: row.eleveur_id})
                MERGE (a:Animal {id: row.id})
                SET a.espece = row.espece,
                    a.statut = row.statut_sanitaire,
                    a.eleveur_id = row.eleveur_id,
                    a.source = $source
                MERGE (a)-[:APPARTIENT_A]->(e)
                """,
                batch=batch,
                source=SOURCE,
            )
            result.consume()
            print(f"Animaux générés : {min(start + batch_size - 1, count)}/{count}")


def seed_movements(
    database: Any,
    graph_driver: Any,
    count: int,
    animal_count: int,
    market_count: int,
    batch_size: int,
    rng: random.Random,
) -> None:
    with graph_driver.session() as session:
        for start in range(1, count + 1, batch_size):
            batch = [
                build_movement(number, rng, animal_count, market_count)
                for number in range(start, min(start + batch_size, count + 1))
            ]
            database["mouvements"].insert_many(batch)
            result = session.run(
                """
                UNWIND $batch AS row
                MATCH (a:Animal {id: row.animal_id})
                MATCH (m:Marche {id: row.marche_id})
                MERGE (a)-[r:PASSE_PAR {key: row.cle_idempotence}]->(m)
                ON CREATE SET r.date = row.date,
                              r.mouvement_id = row.mouvement_id,
                              r.source = $source
                """,
                batch=batch,
                source=SOURCE,
            )
            result.consume()
            print(f"Mouvements générés : {min(start + batch_size - 1, count)}/{count}")


def reset_generated_graph(graph_driver: Any) -> None:
    with graph_driver.session() as session:
        result = session.run(
            "MATCH (n {source: $source}) DETACH DELETE n",
            source=SOURCE,
        )
        result.consume()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markets", type=int, default=DEFAULT_MARKETS)
    parser.add_argument("--farmers", type=int, default=DEFAULT_FARMERS)
    parser.add_argument("--animals", type=int, default=DEFAULT_ANIMALS)
    parser.add_argument("--movements", type=int, default=DEFAULT_MOVEMENTS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="efface les collections animaux/éleveurs/marchés/mouvements avant génération",
    )
    args = parser.parse_args()
    if min(args.markets, args.farmers, args.animals, args.batch_size) < 1:
        parser.error("les volumes et la taille de lot doivent être positifs")
    if args.movements < 0:
        parser.error("--movements doit être positif ou nul")
    return args


def main() -> None:
    args = parse_args()
    mongo_client = MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017/?directConnection=true"),
        serverSelectionTimeoutMS=3000,
    )
    database = mongo_client[os.getenv("MONGO_DB", "vigi_betail")]
    graph_driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=(
            os.getenv("NEO4J_USER", "neo4j"),
            os.getenv("NEO4J_PASSWORD", "change-me-before-starting"),
        ),
    )
    rng = random.Random(args.seed)

    try:
        mongo_client.admin.command("ping")
        graph_driver.verify_connectivity()
        prepare_database(database, args.reset)
        if args.reset:
            reset_generated_graph(graph_driver)
        create_mongo_indexes(database)
        with graph_driver.session() as session:
            for statement in (
                "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Animal) REQUIRE a.id IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (m:Marche) REQUIRE m.id IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Eleveur) REQUIRE e.id IS UNIQUE",
            ):
                session.run(statement).consume()

        seed_markets(database, graph_driver, args.markets, rng)
        seed_farmers(database, graph_driver, args.farmers, rng)
        seed_animals(
            database,
            graph_driver,
            args.animals,
            args.farmers,
            args.batch_size,
            rng,
        )
        seed_movements(
            database,
            graph_driver,
            args.movements,
            args.animals,
            args.markets,
            args.batch_size,
            rng,
        )
    finally:
        graph_driver.close()
        mongo_client.close()

    print("Génération terminée.")


if __name__ == "__main__":
    main()
