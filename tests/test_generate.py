import random

import pytest

from data.generate import (
    SOURCE,
    build_animal,
    build_movement,
    prepare_database,
)


def test_generated_animal_has_the_functional_id_used_by_the_api():
    animal = build_animal(1, random.Random(42), farmer_count=10)

    assert animal["_id"] == animal["id"] == "A000001"
    assert animal["eleveur_id"].startswith("E")
    assert animal["source"] == SOURCE


def test_generated_movement_references_existing_id_ranges():
    movement = build_movement(
        1,
        random.Random(42),
        animal_count=12,
        market_count=4,
    )

    assert movement["animal_id"].startswith("A")
    assert movement["marche_id"].startswith("M")
    assert movement["cle_idempotence"] == "seed-MVT-0000001"


class FakeCollection:
    def __init__(self, count):
        self.count = count
        self.deleted = False

    def count_documents(self, _query, limit=None):
        return self.count

    def delete_many(self, _query):
        self.deleted = True


class FakeDatabase:
    def __init__(self, populated):
        self.collections = {
            name: FakeCollection(1 if populated and name == "animaux" else 0)
            for name in ("animaux", "eleveurs", "marches", "mouvements")
        }

    def __getitem__(self, name):
        return self.collections[name]


def test_generator_refuses_to_delete_existing_data_without_reset():
    database = FakeDatabase(populated=True)

    with pytest.raises(RuntimeError, match="Utilisez --reset"):
        prepare_database(database, reset=False)

    assert not database["animaux"].deleted


def test_generator_only_clears_collections_when_reset_is_explicit():
    database = FakeDatabase(populated=True)

    prepare_database(database, reset=True)

    assert all(collection.deleted for collection in database.collections.values())
