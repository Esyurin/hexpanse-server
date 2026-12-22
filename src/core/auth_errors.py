from fastapi import HTTPException
from supabase_auth.errors import AuthApiError, AuthError, AuthRetryableError, AuthUnknownError

# 인증 오류를 클라이언트와 약속한 응답으로 바꾼다.
# 형식은 {"detail": {"code": "...", "message": "..."}}다. 클라이언트는 code로 문구를 고르므로 code를 바꾸면 함께 고친다.


def error_detail(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


# rejection은 인증 서비스가 요청을 거부했을 때 쓸 응답이다
def to_http_exception(error: AuthError, rejection: HTTPException) -> HTTPException:
    status = getattr(error, "status", None)
    if status == 429:
        return HTTPException(
            status_code=429,
            detail=error_detail("rate_limited", "요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요."),
        )

    # code 없는 거부는 유저가 아니라 서버 설정(API 키 등)의 문제다. 세션 거부로 알리면 클라이언트가 세션을 지운다
    is_unidentified = isinstance(error, AuthApiError) and error.code is None
    # conflict는 같은 토큰의 갱신이 한꺼번에 몰린 경우다. 토큰은 유효하므로 거부로 알리지 않는다
    is_temporary = (
        isinstance(error, (AuthRetryableError, AuthUnknownError))
        or (status is not None and status >= 500)
        or error.code == "conflict"
    )
    if is_temporary or is_unidentified:
        return HTTPException(
            status_code=503,
            detail=error_detail("auth_unavailable", "인증 서비스에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요."),
        )

    return rejection


def signup_rejection(error: AuthError) -> HTTPException:
    match error.code:
        case "user_already_exists" | "email_exists":
            detail = error_detail("email_taken", "이미 가입한 이메일입니다.")
        case "email_address_invalid":
            detail = error_detail("email_invalid", "이메일 형식이 올바르지 않습니다.")
        # validation_failed는 너무 긴 비밀번호에도 오므로 이메일 문제인지 문구로 가린다
        case "validation_failed" if "email" in error.message.lower():
            detail = error_detail("email_invalid", "이메일 형식이 올바르지 않습니다.")
        case "weak_password":
            detail = error_detail("password_weak", "비밀번호가 너무 약합니다.")
        case _:
            detail = error_detail("request_rejected", "가입할 수 없습니다.")

    return HTTPException(status_code=400, detail=detail)


def login_rejection(error: AuthError) -> HTTPException:
    # 없는 이메일이든 틀린 비밀번호든 같은 401로 돌려준다
    if error.code == "invalid_credentials":
        return HTTPException(
            status_code=401,
            detail=error_detail("invalid_credentials", "이메일 또는 비밀번호가 올바르지 않습니다."),
        )

    return HTTPException(status_code=400, detail=error_detail("request_rejected", "로그인할 수 없습니다."))


def session_rejection() -> HTTPException:
    return HTTPException(status_code=401, detail=error_detail("session_invalid", "다시 로그인해 주세요."))
