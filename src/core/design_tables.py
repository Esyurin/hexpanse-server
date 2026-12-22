from src.core.database_errors import execute_query

# 기획 데이터를 읽는다. 값의 원본은 노션 「경제·성장 밸런스 설계서」다.

# 기획 데이터를 바꾸면 올린다. 기록용이라 클라이언트는 읽지 않는다
DESIGN_TABLES_VERSION = 2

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
