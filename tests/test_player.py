import copy
import re
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from postgrest import APIError

import src.main as main

ORIGINAL_MESSAGE = "original database message"
USER_ID = "user-1"
HEADERS = {"Authorization": "Bearer access-1", "Origin": "https://example.com"}
INITIAL_DATA_WITHOUT_SEED = {
    "save_version": 1,
    "population": 0,
    "money": 0,
    "wheat": 0,
    "iron": 0,
    "capital_level": 1,
    "map": {"radius": 4},
    "owned_tiles": [{"q": 0, "r": 0}],
    "resources": [],
    "facilities": [],
    "settings": {"auto_expand": False, "auto_place": False},
}


class FakeQuery:
    def __init__(self, database, operation, values=None, ignore_duplicates=False):
        self._database = database
        self._operation = operation
        self._values = values
        self._ignore_duplicates = ignore_duplicates
        self._filters = {}

    def eq(self, column, value):
        self._filters[column] = value
        return self

    def execute(self):
        return SimpleNamespace(data=self._database.run(self))


class FakeDatabase:
    """player_data의 한 줄을 메모리에 담는다."""

    def __init__(self, row=None, error=None, constants=({"value": 4},)):
        self.row = row
        self.constants = list(constants)
        self.error = error
        self.operations = []
        # 첫 읽기가 끝난 직후에 다른 요청이 저장한 상황을 만든다
        self.row_saved_after_first_read = None

    def table(self, name):
        if name == "constants":
            return SimpleNamespace(select=self.select_constant)
        assert name == "player_data"
        return self

    def select_constant(self, columns):
        assert columns == "value"
        return FakeQuery(self, "select constant")

    def select(self, _):
        return FakeQuery(self, "select")

    def upsert(self, values, on_conflict, ignore_duplicates=False):
        assert on_conflict == "user_id"
        return FakeQuery(self, "upsert", values, ignore_duplicates)

    def update(self, values):
        return FakeQuery(self, "update", values)

    def run(self, query):
        self.operations.append(query._operation)
        if self.error is not None:
            raise self.error
        if query._operation == "select constant":
            assert query._filters == {"key": "start_radius"}
            return self.constants
        if query._operation == "select":
            assert query._filters == {"user_id": USER_ID}
            found = [copy.deepcopy(self.row)] if self.row is not None else []
            if self.row_saved_after_first_read is not None:
                self.row, self.row_saved_after_first_read = self.row_saved_after_first_read, None
            return found
        if query._operation == "upsert":
            assert query._values["user_id"] == USER_ID
            if self.row is None or not query._ignore_duplicates:
                self._save(query._values)
        if query._operation == "update":
            assert query._filters == {"user_id": USER_ID, "data": "{}"}
            if self.row is not None and self.row["data"] == {}:
                self._save(query._values)
        return []

    def _save(self, values):
        self.row = {"data": copy.deepcopy(values["data"]), "updated_at": values["updated_at"]}


def row(data):
    return {"data": data, "updated_at": "2026-12-22T00:00:00+00:00"}


@pytest.fixture
def use_database(monkeypatch):
    user = SimpleNamespace(user=SimpleNamespace(id=USER_ID, email="player@example.com"))
    monkeypatch.setattr(main, "make_supabase_client", lambda: SimpleNamespace(auth=SimpleNamespace(get_user=lambda _: user)))
    http = TestClient(main.app)

    def use(database):
        monkeypatch.setattr(main, "make_admin_client", lambda: database)
        return http

    return use


def get_player(http):
    return http.get("/player", headers=HEADERS)


def save_player(http):
    return http.post("/player", headers=HEADERS, json={"save_version": 1})


@pytest.mark.parametrize("first_row", [None, row({})])
def test_first_request_issues_one_seed(use_database, first_row):
    database = FakeDatabase(first_row)
    http = use_database(database)

    first = get_player(http).json()
    second = get_player(http).json()

    assert first["data"] == second["data"] == database.row["data"]
    assert first["offline_seconds"] < 60
    data = copy.deepcopy(first["data"])
    assert -(2**31) <= data["map"].pop("seed") <= 2**31 - 1
    assert data == INITIAL_DATA_WITHOUT_SEED


@pytest.mark.parametrize("first_row", [None, row({})])
def test_simultaneous_first_requests_share_seed(use_database, first_row):
    database = FakeDatabase(first_row)
    saved = row({"save_version": 1, "map": {"seed": 7, "radius": 4}})
    database.row_saved_after_first_read = copy.deepcopy(saved)

    response = get_player(use_database(database))

    assert response.json()["data"] == saved["data"]
    assert database.row == saved


@pytest.mark.parametrize("first_row", [None, row({})])
@pytest.mark.parametrize("value", [5, 5.0])
def test_first_request_uses_designed_start_radius(use_database, first_row, value):
    database = FakeDatabase(first_row, constants=[{"value": value}])

    radius = get_player(use_database(database)).json()["data"]["map"]["radius"]

    assert radius == 5 and isinstance(radius, int)


@pytest.mark.parametrize("first_row", [None, row({})])
@pytest.mark.parametrize("constants", [[], [{"value": 4.5}], [{"value": 0}], [{"value": None}]])
def test_invalid_start_radius_does_not_create_data(use_database, first_row, constants):
    database = FakeDatabase(copy.deepcopy(first_row), constants=constants)

    assert_error(get_player(use_database(database)), 500, "database_error")
    assert database.row == first_row


def test_saved_data_is_returned_unchanged(use_database):
    saved = row({"save_version": 1, "population": 12.5})
    database = FakeDatabase(copy.deepcopy(saved))

    response = get_player(use_database(database))

    assert set(response.json()) == {"data", "offline_seconds"}
    assert response.json()["data"] == saved["data"]
    assert response.json()["offline_seconds"] >= 0
    assert database.operations == ["select"]


def test_save_overwrites_data(use_database):
    database = FakeDatabase(row({"save_version": 1, "population": 1}))

    assert save_player(use_database(database)).json() == {"result": True}
    assert database.row["data"] == {"save_version": 1}


def reset_player(http):
    return http.post("/player/reset", headers=HEADERS)


@pytest.mark.parametrize("first_row", [None, row({"save_version": 1, "population": 1, "map": {"seed": 7, "radius": 9}})])
def test_reset_starts_over_with_new_seed(use_database, monkeypatch, first_row):
    monkeypatch.setattr("src.core.player_data.random.randint", lambda minimum, maximum: 8)
    database = FakeDatabase(first_row)
    http = use_database(database)

    assert reset_player(http).json() == {"result": True}

    assert get_player(http).json()["data"] == {**INITIAL_DATA_WITHOUT_SEED, "map": {"seed": 8, "radius": 4}}
    assert get_player(http).json()["offline_seconds"] < 60


def test_reset_keeps_data_when_start_radius_is_invalid(use_database):
    saved = row({"save_version": 1, "population": 1})
    database = FakeDatabase(copy.deepcopy(saved), constants=[])

    assert_error(reset_player(use_database(database)), 500, "database_error")
    assert database.row == saved


def database_error(code):
    return APIError({"message": ORIGINAL_MESSAGE, "code": code, "details": ORIGINAL_MESSAGE})


def assert_error(response, status, code):
    assert response.status_code == status
    detail = response.json()["detail"]
    assert set(detail) == {"code", "message"}
    assert detail["code"] == code
    assert re.search("[가-힣]", detail["message"])
    assert ORIGINAL_MESSAGE not in response.text
    assert response.headers["access-control-allow-origin"] == "*"


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError(ORIGINAL_MESSAGE),
        httpx.ReadTimeout(ORIGINAL_MESSAGE),
        httpx.RemoteProtocolError(ORIGINAL_MESSAGE),
        *map(
            database_error,
            [None, "08006", "53300", "57P01", "57014", "PGRST000", "PGRST001", "PGRST002", "PGRST003"]
            + ["502", "503", "504", "520", "521", "522", "523", "524"],
        ),
    ],
    ids=lambda error: getattr(error, "code", type(error).__name__) or "no code",
)
@pytest.mark.parametrize("send", [get_player, save_player, reset_player])
def test_temporary_database_error(use_database, send, error):
    assert_error(send(use_database(FakeDatabase(error=error))), 503, "database_unavailable")


@pytest.mark.parametrize("code", ["PGRST205", "23503", "42501", "401", "530"])
@pytest.mark.parametrize("send", [get_player, save_player, reset_player])
def test_other_database_error(use_database, send, code):
    assert_error(send(use_database(FakeDatabase(error=database_error(code)))), 500, "database_error")
