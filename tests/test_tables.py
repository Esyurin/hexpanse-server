from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import src.main as main
from tests.test_player import assert_error, database_error, httpx

ROWS = {
    "constants": [{"key": "start_radius", "value": 4}],
    "facilities": [{"id": "farm", "base_cost": 100}, {"id": "quarry", "base_cost": 300}, {"id": "fortress", "base_cost": 30000}, {"id": "outpost", "base_cost": 1000}],
    "facility_costs": [
        {"facility_id": "quarry", "material": "wood", "amount": 30},
        {"facility_id": "fortress", "material": "iron", "amount": 150},
        {"facility_id": "outpost", "material": "wheat", "amount": 40},
    ],
    "resource_levels": [{"tier": 1, "level": 1, "cost": 80}],
    "resource_spawns": [{"min_ring": 4, "max_ring": None, "tier": 1}],
}
PRIMARY_KEYS = {
    "constants": ["key"],
    "facilities": ["id"],
    "facility_costs": ["facility_id", "material"],
    "resource_levels": ["tier", "level"],
    "resource_spawns": ["min_ring", "tier"],
}
HEADERS = {"Origin": "https://example.com"}


class FakeDesignDatabase:
    def __init__(self, error=None):
        self.error = error
        self.sort_columns = {}

    def table(self, name):
        return FakeDesignQuery(self, name)


class FakeDesignQuery:
    def __init__(self, database, name):
        self._database = database
        self._name = name
        database.sort_columns[name] = []

    def select(self, columns):
        assert columns == "*"
        return self

    def order(self, column):
        self._database.sort_columns[self._name].append(column)
        return self

    def execute(self):
        if self._database.error is not None:
            raise self._database.error
        return SimpleNamespace(data=ROWS[self._name])


def get_tables(monkeypatch, database, query=""):
    def fail():
        raise AssertionError("공개 키로 읽으면 RLS 때문에 빈 목록이 온다")

    monkeypatch.setattr(main, "make_supabase_client", fail)
    monkeypatch.setattr(main, "make_admin_client", lambda: database)
    return TestClient(main.app).get(f"/tables{query}", headers=HEADERS)


def test_tables_returns_all_rows_without_login(monkeypatch):
    database = FakeDesignDatabase()

    response = get_tables(monkeypatch, database, "?schema=4")

    assert response.status_code == 200
    assert response.json() == {"version": 18, "tables": ROWS}
    assert database.sort_columns == PRIMARY_KEYS


def test_third_schema_hides_automation_facilities(monkeypatch):
    tables = get_tables(monkeypatch, FakeDesignDatabase(), "?schema=3").json()["tables"]

    assert [row["id"] for row in tables["facilities"]] == ["farm", "quarry", "fortress"]
    assert [row["facility_id"] for row in tables["facility_costs"]] == ["quarry", "fortress"]


def test_second_schema_hides_special_facilities(monkeypatch):
    tables = get_tables(monkeypatch, FakeDesignDatabase(), "?schema=2").json()["tables"]

    assert set(tables) == set(ROWS)
    assert [row["id"] for row in tables["facilities"]] == ["farm", "quarry"]
    assert [row["facility_id"] for row in tables["facility_costs"]] == ["quarry"]


@pytest.mark.parametrize("query", ["", "?schema=1"])
def test_first_schema_hides_new_facilities(monkeypatch, query):
    database = FakeDesignDatabase()

    tables = get_tables(monkeypatch, database, query).json()["tables"]

    assert set(tables) == set(ROWS) - {"facility_costs"}
    assert tables["facilities"] == [{"id": "farm", "base_cost": 100}]
    # 새 테이블을 만들기 전에 배포해도 이전 빌드가 동작한다
    assert "facility_costs" not in database.sort_columns


@pytest.mark.parametrize("error", [httpx.ConnectError("x"), database_error("57014"), database_error("PGRST000")])
def test_temporary_database_error(monkeypatch, error):
    assert_error(get_tables(monkeypatch, FakeDesignDatabase(error)), 503, "database_unavailable")


@pytest.mark.parametrize("code", ["PGRST205", "42501"])
def test_other_database_error(monkeypatch, code):
    assert_error(get_tables(monkeypatch, FakeDesignDatabase(database_error(code))), 500, "database_error")
