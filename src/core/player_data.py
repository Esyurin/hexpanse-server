import random
from datetime import datetime, timezone

from src.core.database_errors import execute_query
from src.core.design_tables import fetch_start_radius

# 저장 데이터가 없는 계정에 시드를 발급하고 초기 데이터를 만든다.

INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1
SAVE_VERSION = 1


def create_initial_data(start_radius: int) -> dict:
    return {
        "save_version": SAVE_VERSION,
        "population": 0,
        "money": 0,
        "wheat": 0,
        "iron": 0,
        "capital_level": 1,
        "map": {"seed": random.randint(INT32_MIN, INT32_MAX), "radius": start_radius},
        "owned_tiles": [{"q": 0, "r": 0}],
        "resources": [],
        "facilities": [],
        "settings": {"auto_expand": False, "auto_place": False},
    }


def fetch_player_row(client, user_id: str) -> dict | None:
    result = execute_query(client.table("player_data").select("data,updated_at").eq("user_id", user_id))
    return result.data[0] if result.data else None


def load_or_create_player_row(client, user_id: str) -> dict:
    row = fetch_player_row(client, user_id)
    if row is not None and row["data"] != {}:
        return row

    values = {"data": create_initial_data(fetch_start_radius(client)), "updated_at": datetime.now(timezone.utc).isoformat()}
    table = client.table("player_data")
    if row is None:
        execute_query(table.upsert({"user_id": user_id, **values}, on_conflict="user_id", ignore_duplicates=True))
    else:
        # 그사이 다른 요청이 저장했으면 바꾸지 않는다
        execute_query(table.update(values).eq("user_id", user_id).eq("data", "{}"))

    # 동시에 온 요청이 먼저 저장했을 수 있으므로 저장된 값을 돌려준다
    return fetch_player_row(client, user_id)


# 진행을 지우고 새 시드의 초기 데이터로 덮어쓴다. 되돌릴 수 없다
def reset_player_row(client, user_id: str) -> None:
    values = {"data": create_initial_data(fetch_start_radius(client)), "updated_at": datetime.now(timezone.utc).isoformat()}
    execute_query(client.table("player_data").upsert({"user_id": user_id, **values}, on_conflict="user_id"))
