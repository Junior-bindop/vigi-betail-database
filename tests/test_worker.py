from datetime import datetime, timezone
from types import SimpleNamespace

from src.main import MouvementCreate, create_movement
from src.worker import process_pending_events, synchronize_event


class FakeCursor:
    def __init__(self, events):
        self.events = events

    def limit(self, _count):
        return self.events


class FakeOutbox:
    def __init__(self, events):
        self.events = {event["_id"]: event for event in events}
        self.updates = []

    def create_index(self, *_args, **_kwargs):
        return "cle_idempotence_1"

    def find_one(self, query):
        key = query["cle_idempotence"]
        return next(
            (event for event in self.events.values() if event["cle_idempotence"] == key),
            None,
        )

    def find(self, query):
        assert query["statut"] == "pending"
        events = [
            event for event in self.events.values()
            if event.get("statut") == "pending"
        ]
        return FakeCursor(events)

    def update_one(self, query, update, upsert=False):
        self.updates.append((query, update))
        if "$setOnInsert" in update:
            key = query["cle_idempotence"]
            if self.find_one(query):
                return SimpleNamespace(upserted_id=None)
            document = dict(update["$setOnInsert"])
            document["_id"] = key
            self.events[key] = document
            return SimpleNamespace(upserted_id=key)

        event = self.events[query["_id"]]
        event.update(update.get("$set", {}))
        for field in update.get("$unset", {}):
            event.pop(field, None)
        for field, increment in update.get("$inc", {}).items():
            event[field] = event.get(field, 0) + increment
        return SimpleNamespace(upserted_id=None)


class FakeDatabase:
    def __init__(self, outbox):
        self.outbox = outbox

    def __getitem__(self, name):
        assert name == "outbox"
        return self.outbox


class FakeSession:
    def __init__(self, driver):
        self.driver = driver

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def run(self, _query, **parameters):
        self.driver.events.append(parameters)
        if self.driver.error:
            raise self.driver.error
        return SimpleNamespace(consume=lambda: None)


class FakeGraphDriver:
    def __init__(self, error=None):
        self.error = error
        self.events = []

    def session(self):
        return FakeSession(self)


def make_event():
    return {
        "_id": "outbox-1",
        "mouvement_id": "mvt-1",
        "cle_idempotence": "request-1",
        "animal_id": "A000001",
        "marche_id": "M001",
        "date": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "statut": "pending",
    }


def test_worker_syncs_flat_api_event_and_marks_it_processed():
    event = make_event()
    outbox = FakeOutbox([event])
    graph_driver = FakeGraphDriver()

    processed, failed = process_pending_events(outbox, graph_driver)

    assert (processed, failed) == (1, 0)
    assert graph_driver.events[0]["animal_id"] == "A000001"
    assert graph_driver.events[0]["key"] == "request-1"
    assert graph_driver.events[0]["date"] == "2026-12-01T00:00:00+00:00"
    assert outbox.updates[0][1]["$set"]["statut"] == "processed"


def test_worker_accepts_legacy_payload_wrapped_event():
    event = make_event()
    payload = {
        key: event[key]
        for key in ("animal_id", "marche_id", "date", "mouvement_id")
    }
    wrapped = {
        "_id": event["_id"],
        "cle_idempotence": event["cle_idempotence"],
        "payload": payload,
    }
    graph_driver = FakeGraphDriver()

    synchronize_event(graph_driver, wrapped)

    assert graph_driver.events[0]["marche_id"] == "M001"


def test_worker_leaves_failed_event_pending_and_records_retry():
    outbox = FakeOutbox([make_event()])
    graph_driver = FakeGraphDriver(RuntimeError("Neo4j unavailable"))

    processed, failed = process_pending_events(outbox, graph_driver)

    assert (processed, failed) == (0, 1)
    update = outbox.updates[0][1]
    assert update["$set"]["derniere_erreur"] == "Neo4j unavailable"
    assert update["$inc"] == {"tentatives": 1}
    assert "statut" not in update["$set"]


def test_api_outbox_event_is_consumed_by_the_worker():
    outbox = FakeOutbox([])
    movement = MouvementCreate(
        animal_id="A000001",
        marche_id="M001",
        date=datetime(2026, 12, 1, tzinfo=timezone.utc),
        eleveur_id="E0001",
    )
    created = create_movement(
        movement,
        idempotency_key="api-request-1",
        database=FakeDatabase(outbox),
    )
    graph_driver = FakeGraphDriver()

    processed, failed = process_pending_events(outbox, graph_driver)

    assert created["created"] is True
    assert (processed, failed) == (1, 0)
    assert graph_driver.events[0]["animal_id"] == "A000001"
    assert graph_driver.events[0]["marche_id"] == "M001"
    assert outbox.events["api-request-1"]["statut"] == "processed"
