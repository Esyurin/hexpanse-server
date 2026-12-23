import logging

from src.core.database_errors import execute_query, internal_error

# 기획 데이터를 읽는다. 값의 원본은 노션 「경제·성장 밸런스 설계서」다.

logger = logging.getLogger(__name__)

# 기획 데이터를 바꾸면 올린다. 기록용이라 클라이언트는 읽지 않는다
DESIGN_TABLES_VERSION = 5

# 테이블 이름(응답 키와 같다) → 정렬할 열(기본 키)
DESIGN_TABLE_SORT_COLUMNS: dict[str, tuple[str, ...]] = {
    "constants": ("key",),
    "facilities": ("id",),
    "resource_levels": ("tier", "level"),
    "resource_spawns": ("min_ring", "tier"),
}


def fetch_design_tables(client) -> dict[str, list[dict]]:
    tables = {}
    for table_name, sort_columns in DESIGN_TABLE_SORT_COLUMNS.items():
        query = client.table(table_name).select("*")
        for column in sort_columns:
            query = query.order(column)
        tables[table_name] = execute_query(query).data

    return tables


# 새 계정의 시작 반지름을 읽는다. 잘못된 값으로 계정을 만들지 않도록 1 이상의 정수가 아니면 오류로 응답한다
def fetch_start_radius(client) -> int:
    rows = execute_query(client.table("constants").select("value").eq("key", "start_radius")).data
    value = rows[0]["value"] if rows else None
    if not isinstance(value, (int, float)) or value < 1 or value % 1 != 0:
        logger.error("constants의 start_radius를 쓸 수 없다: %s", value)
        raise internal_error()

    return int(value)
