import logging

import httpx
from fastapi import HTTPException
from postgrest import APIError

from src.core.auth_errors import error_detail

# 데이터베이스 오류를 클라이언트와 약속한 응답으로 바꾼다. 형식은 auth_errors.py와 같다.

logger = logging.getLogger(__name__)

# 연결 문제(08), 자원 부족(53), 종료·시작 중(57P), 실행 시간 초과(57014)
TEMPORARY_SQLSTATE_PREFIXES = ("08", "53", "57P", "57014")
# PostgREST가 데이터베이스에 연결하지 못함
TEMPORARY_POSTGREST_CODES = {"PGRST000", "PGRST001", "PGRST002", "PGRST003"}
# 응답이 JSON이 아니면 HTTP 상태 코드가 code로 들어온다
TEMPORARY_STATUS_CODES = {"502", "503", "504", "520", "521", "522", "523", "524"}
SQLSTATE_LENGTH = 5


def is_temporary(error: APIError) -> bool:
    code = error.code
    # 중간 서버가 code 없는 JSON으로 답하면 상태 코드를 알 수 없다. 원인은 로그로 확인한다
    if not code:
        return True
    if code in TEMPORARY_POSTGREST_CODES or code in TEMPORARY_STATUS_CODES:
        return True
    return len(code) == SQLSTATE_LENGTH and code.startswith(TEMPORARY_SQLSTATE_PREFIXES)


def unavailable_error() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail=error_detail("database_unavailable", "데이터를 저장하는 곳에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요."),
    )


# 처리하지 않은 500에는 CORS 헤더가 붙지 않아 Web 빌드가 연결 실패로 오해하므로 직접 응답한다
def internal_error() -> HTTPException:
    return HTTPException(status_code=500, detail=error_detail("database_error", "데이터를 처리하지 못했습니다."))


# 쿼리를 실행한다. 원래 오류는 로그에만 남기고 응답에는 넣지 않는다
def execute_query(query):
    try:
        return query.execute()
    except httpx.TransportError as error:
        logger.error("데이터베이스에 연결하지 못했다: %s", type(error).__name__)
        raise unavailable_error() from error
    except APIError as error:
        # details에는 저장하려던 값이 들어 있을 수 있어 남기지 않는다
        logger.error("데이터베이스 오류: code=%s message=%s", error.code, error.message)
        if is_temporary(error):
            raise unavailable_error() from error

        raise internal_error() from error
