from types import SimpleNamespace

from fastapi.testclient import TestClient

from src.main import app, get_database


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


def make_client():
    database = FakeDatabase()
    app.dependency_overrides[get_database] = lambda: database
    return TestClient(app), database


def test_get_animal_returns_record():
    client, _database = make_client()
    try:
        response = client.get("/animaux/A001")
        assert response.status_code == 200
        assert response.json() == {"id": "A001", "nom": "Belle"}
    finally:
        app.dependency_overrides.clear()


def test_get_animal_returns_404_when_missing():
    client, _database = make_client()
    try:
        response = client.get("/animaux/INEXISTANT")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_movement_idempotency_returns_existing_event():
    client, database = make_client()
    body = {
        "animal_id": "A001",
        "marche_id": "M01",
        "date": "2026-11-30T10:00:00Z",
        "eleveur_id": "E1",
    }
    try:
        first = client.post("/mouvements", json=body, headers={"Idempotency-Key": "req-1"})
        second = client.post("/mouvements", json=body, headers={"Idempotency-Key": "req-1"})

        assert first.status_code == 202
        assert second.status_code == 202
        assert first.json()["created"] is True
        assert second.json()["created"] is False
        assert first.json()["mouvement_id"] == second.json()["mouvement_id"]
        assert len(database["outbox"].documents) == 1
    finally:
        app.dependency_overrides.clear()


def test_reusing_idempotency_key_with_different_body_conflicts():
    client, _database = make_client()
    headers = {"Idempotency-Key": "req-1"}
    try:
        client.post(
            "/mouvements",
            json={"animal_id": "A001", "marche_id": "M01", "date": "2026-11-30T10:00:00Z"},
            headers=headers,
        )
        response = client.post(
            "/mouvements",
            json={"animal_id": "A001", "marche_id": "M02", "date": "2026-11-30T10:00:00Z"},
            headers=headers,
        )

        assert response.status_code == 409
    finally:
        app.dependency_overrides.clear()