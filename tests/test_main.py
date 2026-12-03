from types import SimpleNamespace
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from src.main import (
    MouvementCreate,
    create_movement,
    get_animal,
    get_contacts_marche,
)


class FakeCollection:
    def __init__(self, documents=None):
        self.documents = documents or {}

    def find_one(self, query):
        _key, value = next(iter(query.items()))
        return self.documents.get(value)

    def create_index(self, *_args, **_kwargs):
        return "cle_idempotence_1"

    def update_one(self, query, update, upsert=False):
        key = query["cle_idempotence"]
        if key in self.documents:
            return SimpleNamespace(upserted_id=None, matched_count=1)
        if upsert:
            self.documents[key] = dict(update["$setOnInsert"])
            return SimpleNamespace(upserted_id=key, matched_count=0)
        return SimpleNamespace(upserted_id=None, matched_count=0)


class FakeDatabase:
    def __init__(self):
        self.collections = {
            "animaux": FakeCollection({"A001": {"id": "A001", "nom": "Belle"}}),
            "outbox": FakeCollection(),
        }

    def __getitem__(self, name):
        return self.collections[name]


def make_database():
    return FakeDatabase()


def test_get_animal_returns_record():
    database = make_database()

    assert get_animal("A001", database=database) == {"id": "A001", "nom": "Belle"}


def test_get_animal_returns_404_when_missing():
    with pytest.raises(HTTPException) as error:
        get_animal("INEXISTANT", database=make_database())

    assert error.value.status_code == 404


class FakeContactSession:
    def __init__(self, driver):
        self.driver = driver

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def run(self, query, **_parameters):
        self.driver.query_count += 1
        if "PASSE_PAR" in query:
            return self.driver.contacts
        return FakeSingleResult(self.driver.market)


class FakeSingleResult:
    def __init__(self, value):
        self.value = value

    def single(self):
        return self.value


class FakeContactDriver:
    def __init__(self, contacts=None, market=None):
        self.contacts = contacts or []
        self.market = market
        self.query_count = 0

    def session(self):
        return FakeContactSession(self)


def test_get_market_contacts_serializes_neo4j_date_values():
    response = get_contacts_marche(
        "M001",
        graph_driver=FakeContactDriver(
            contacts=[
                {
                    "animal_id": "A000001",
                    "espece": "Bovin",
                    "statut_sanitaire": "SAIN",
                    "date_passage": datetime(2026, 12, 1).date(),
                }
            ]
        ),
    )

    assert response["total_contacts_trouves"] == 1
    assert response["animaux"][0]["date_passage"] == "2026-12-01"


def test_get_market_contacts_returns_404_for_unknown_market():
    driver = FakeContactDriver()

    with pytest.raises(HTTPException) as error:
        get_contacts_marche("M404", graph_driver=driver)

    assert error.value.status_code == 404
    assert driver.query_count == 2


def test_movement_idempotency_returns_existing_event():
    database = make_database()
    body = {
        "animal_id": "A001",
        "marche_id": "M01",
        "date": datetime(2026, 11, 30, 10, tzinfo=timezone.utc),
        "eleveur_id": "E1",
    }
    movement = MouvementCreate(**body)

    first = create_movement(movement, idempotency_key="req-1", database=database)
    second = create_movement(movement, idempotency_key="req-1", database=database)

    assert first["created"] is True
    assert second["created"] is False
    assert first["mouvement_id"] == second["mouvement_id"]
    assert len(database["outbox"].documents) == 1


def test_movement_idempotency_compares_mongo_utc_dates_correctly():
    database = make_database()
    movement = MouvementCreate(
        animal_id="A001",
        marche_id="M01",
        date=datetime(2026, 11, 30, 10, tzinfo=timezone.utc),
    )
    first = create_movement(movement, idempotency_key="utc-date", database=database)
    stored = database["outbox"].documents["utc-date"]
    stored["date"] = stored["date"].replace(tzinfo=None)
    second = create_movement(movement, idempotency_key="utc-date", database=database)

    assert first["created"] is True
    assert second["created"] is False


def test_reusing_idempotency_key_with_different_body_conflicts():
    database = make_database()
    first = MouvementCreate(
        animal_id="A001",
        marche_id="M01",
        date=datetime(2026, 11, 30, 10, tzinfo=timezone.utc),
    )
    conflicting = first.model_copy(update={"marche_id": "M02"})
    create_movement(first, idempotency_key="req-1", database=database)

    with pytest.raises(HTTPException) as error:
        create_movement(conflicting, idempotency_key="req-1", database=database)

    assert error.value.status_code == 409