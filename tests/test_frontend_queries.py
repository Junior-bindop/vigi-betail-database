from datetime import date

import pytest
from fastapi import HTTPException

from src.main import (
    get_animal_exposures,
    get_animal_movements,
    get_animal_counts_by_farmer,
    get_farmer_animals,
    get_market_animals,
    get_market_exposures,
    get_market_visit_count,
    get_movement_counts_by_market,
)


class FakeResult(list):
    def single(self):
        return self[0] if self else None


class FakeGraphSession:
    def __init__(self, driver):
        self.driver = driver

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def run(self, query, **parameters):
        self.driver.calls.append((query, parameters))
        return FakeResult(self.driver.responses.pop(0))


class FakeGraphDriver:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def session(self):
        return FakeGraphSession(self)


class FakeCursor(list):
    def sort(self, *_args):
        return self


class FakeCollection:
    def __init__(self, document=None, documents=None, aggregation=None):
        self.document = document
        self.documents = documents or []
        self.aggregation = aggregation or []

    def find_one(self, _query):
        return self.document

    def find(self, _query):
        return FakeCursor(self.documents)

    def aggregate(self, _pipeline):
        return self.aggregation


class FakeDatabase:
    def __init__(self, **collections):
        self.collections = collections

    def __getitem__(self, name):
        return self.collections[name]


def test_market_animals_returns_distinct_records():
    driver = FakeGraphDriver(
        [{"animal_id": "A1", "espece": "Bovin", "statut_sanitaire": "SAIN"}]
    )

    response = get_market_animals("M001", graph_driver=driver)

    assert response["total_animaux"] == 1
    assert response["animaux"][0]["animal_id"] == "A1"


def test_market_exposures_passes_configured_window():
    driver = FakeGraphDriver(
        [
            {
                "animal_infecte": "A1",
                "animal_expose": "A2",
                "marche_id": "M001",
                "date_visite": date(2026, 1, 1),
            }
        ]
    )

    response = get_market_exposures("M001", fenetre_jours=3, graph_driver=driver)

    assert response["fenetre_jours"] == 3
    assert response["expositions"][0]["date_visite"] == "2026-01-01"
    assert driver.calls[0][1]["days"] == 3


def test_market_without_exposures_returns_empty_list_when_it_exists():
    driver = FakeGraphDriver([], [{"id": "M001"}])

    response = get_market_exposures("M001", graph_driver=driver)

    assert response["total_expositions"] == 0
    assert response["expositions"] == []


def test_animal_movement_history_returns_empty_for_known_animal():
    driver = FakeGraphDriver([], [{"id": "A1"}])

    response = get_animal_movements("A1", graph_driver=driver)

    assert response["total_mouvements"] == 0
    assert response["mouvements"] == []


def test_animal_movement_history_serializes_dates():
    driver = FakeGraphDriver(
        [
            {
                "animal_id": "A1",
                "marche_id": "M001",
                "date": date(2026, 1, 2),
                "mouvement_id": "MVT-1",
                "cle_idempotence": "seed-1",
            }
        ]
    )

    response = get_animal_movements("A1", graph_driver=driver)

    assert response["mouvements"][0]["date"] == "2026-01-02"


def test_healthy_animal_has_no_exposure_search():
    driver = FakeGraphDriver([{"statut": "SAIN"}])

    response = get_animal_exposures("A1", graph_driver=driver)

    assert response["statut_sanitaire"] == "SAIN"
    assert response["expositions"] == []
    assert len(driver.calls) == 1


def test_infected_animal_returns_exposures():
    driver = FakeGraphDriver(
        [{"statut": "INFECTE"}],
        [{"animal_expose": "A2", "marche_id": "M001", "date_visite": date(2026, 1, 2)}],
    )

    response = get_animal_exposures("A1", graph_driver=driver)

    assert response["total_expositions"] == 1
    assert response["expositions"][0]["date_visite"] == "2026-01-02"


def test_market_visit_count_rejects_reversed_period():
    with pytest.raises(HTTPException) as error:
        get_market_visit_count(
            "M001",
            date_debut=date(2026, 2, 1),
            date_fin=date(2026, 1, 1),
            graph_driver=FakeGraphDriver(),
        )

    assert error.value.status_code == 422


def test_market_visit_count_returns_inclusive_range_count():
    driver = FakeGraphDriver(
        [{"marche_id": "M001", "nombre_visites": 12}]
    )

    response = get_market_visit_count(
        "M001",
        date_debut=date(2026, 1, 1),
        date_fin=date(2026, 1, 31),
        graph_driver=driver,
    )

    assert response["nombre_visites"] == 12
    assert driver.calls[0][1]["date_debut"] == "2026-01-01"


def test_farmer_animals_returns_documents():
    database = FakeDatabase(
        eleveurs=FakeCollection(document={"id": "E0001"}),
        animaux=FakeCollection(
            documents=[{"id": "A1", "eleveur_id": "E0001"}]
        ),
    )

    response = get_farmer_animals("E0001", database=database)

    assert response["total_animaux"] == 1
    assert response["animaux"][0]["id"] == "A1"


def test_aggregate_endpoints_return_expected_statistics():
    database = FakeDatabase(
        animaux=FakeCollection(
            aggregation=[{"_id": "E0001", "nombre_animaux": 2}]
        ),
        mouvements=FakeCollection(
            aggregation=[{"_id": "M001", "nombre_mouvements": 7}]
        ),
    )

    farmer_counts = get_animal_counts_by_farmer(database=database)
    market_counts = get_movement_counts_by_market(database=database)

    assert farmer_counts["resultats"] == [
        {"eleveur_id": "E0001", "nombre_animaux": 2}
    ]
    assert market_counts["resultats"] == [
        {"marche_id": "M001", "nombre_mouvements": 7}
    ]
