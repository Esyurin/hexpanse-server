import logging

from src.core.database_errors import execute_query, internal_error

# 기획 데이터를 읽는다. 값의 원본은 노션 「경제·성장 밸런스 설계서」다.

logger = logging.getLogger(__name__)

# 기획 데이터를 바꾸면 올린다. 기록용이라 클라이언트는 읽지 않는다
DESIGN_TABLES_VERSION = 18

# 테이블 이름(응답 키와 같다) → 정렬할 열(기본 키)
DESIGN_TABLE_SORT_COLUMNS: dict[str, tuple[str, ...]] = {
    "constants": ("key",),
    "facilities": ("id",),
    "resource_levels": ("tier", "level"),
    "resource_spawns": ("min_ring", "tier"),
}

# 시설마다 필요한 자원이 다른 형식. 이 형식부터 facility_costs를 준다
FACILITY_COSTS_SCHEMA = 2
FACILITY_COSTS_TABLE = "facility_costs"
FACILITY_COSTS_SORT_COLUMNS = ("facility_id", "material")
FIRST_SCHEMA_FACILITY_IDS = {"farm", "temple", "market", "mine"}

# 영향력을 올리는 특수 시설이 있는 형식
SPECIAL_FACILITIES_SCHEMA = 3
SPECIAL_FACILITY_IDS = {"fortress", "lighthouse", "pyramid"}

# 자동 옵션을 여는 특수 시설과 스핑크스가 있는 형식
AUTOMATION_FACILITIES_SCHEMA = 4
AUTOMATION_FACILITY_IDS = {"sphinx", "outpost", "survey_office", "workshop", "construction_office"}


def fetch_design_tables(client, schema: int) -> dict[str, list[dict]]:
    sort_columns_by_table = dict(DESIGN_TABLE_SORT_COLUMNS)
    if schema >= FACILITY_COSTS_SCHEMA:
        sort_columns_by_table[FACILITY_COSTS_TABLE] = FACILITY_COSTS_SORT_COLUMNS

    tables = {}
    for table_name, sort_columns in sort_columns_by_table.items():
        query = client.table(table_name).select("*")
        for column in sort_columns:
            query = query.order(column)
        tables[table_name] = execute_query(query).data

    if schema < FACILITY_COSTS_SCHEMA:
        tables["facilities"] = [row for row in tables["facilities"] if row["id"] in FIRST_SCHEMA_FACILITY_IDS]
        return tables

    # 이전 빌드는 모르는 시설이 하나라도 있으면 시작하지 못한다
    hidden_ids = set()
    if schema < SPECIAL_FACILITIES_SCHEMA:
        hidden_ids |= SPECIAL_FACILITY_IDS
    if schema < AUTOMATION_FACILITIES_SCHEMA:
        hidden_ids |= AUTOMATION_FACILITY_IDS

    tables["facilities"] = [row for row in tables["facilities"] if row["id"] not in hidden_ids]
    tables[FACILITY_COSTS_TABLE] = [row for row in tables[FACILITY_COSTS_TABLE] if row["facility_id"] not in hidden_ids]
    return tables


# 새 계정의 시작 반지름을 읽는다. 잘못된 값으로 계정을 만들지 않도록 1 이상의 정수가 아니면 오류로 응답한다
def fetch_start_radius(client) -> int:
    rows = execute_query(client.table("constants").select("value").eq("key", "start_radius")).data
    value = rows[0]["value"] if rows else None
    if not isinstance(value, (int, float)) or value < 1 or value % 1 != 0:
        logger.error("constants의 start_radius를 쓸 수 없다: %s", value)
        raise internal_error()

    return int(value)
