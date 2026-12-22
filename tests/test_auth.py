import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import (
    AuthApiError,
    AuthInvalidJwtError,
    AuthRetryableError,
    AuthSessionMissingError,
    AuthUnknownError,
    AuthWeakPasswordError,
)

import src.main as main

ORIGINAL_MESSAGE = "original supabase message"
ACCOUNT = {"email": "player@example.com", "password": "password"}


class FakeAuth:
    """모든 인증 요청에 정해 둔 오류를 내거나 성공한다."""

    def __init__(self, error=None):
        self._error = error

    def _respond(self, *_):
        if self._error is not None:
            raise self._error
        return SimpleNamespace(
            user=SimpleNamespace(id="user-1", email=ACCOUNT["email"]),
            session=SimpleNamespace(access_token="access-1", refresh_token="refresh-1"),
        )

    sign_up = sign_in_with_password = refresh_session = get_user = _respond


@pytest.fixture
def client(monkeypatch):
    http = TestClient(main.app)

    def use(error=None):
        monkeypatch.setattr(main, "make_supabase_client", lambda: SimpleNamespace(auth=FakeAuth(error)))
        return http

    return use


def register(http):
    return http.post("/auth/register", json=ACCOUNT)


def login(http):
    return http.post("/auth/login", json=ACCOUNT)


def refresh(http):
    return http.post("/auth/refresh", json={"refresh_token": "refresh-1"})


def player(http):
    return http.get("/player", headers={"Authorization": "Bearer access-1"})


def assert_error(response, status, code):
    assert response.status_code == status
    detail = response.json()["detail"]
    assert set(detail) == {"code", "message"}
    assert detail["code"] == code
    assert re.search("[가-힣]", detail["message"])
    assert ORIGINAL_MESSAGE not in response.text


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthApiError(ORIGINAL_MESSAGE, 429, "over_request_rate_limit"), 429, "rate_limited"),
        (AuthRetryableError(ORIGINAL_MESSAGE, 0), 503, "auth_unavailable"),
        (AuthRetryableError(ORIGINAL_MESSAGE, 503), 503, "auth_unavailable"),
        (AuthUnknownError(ORIGINAL_MESSAGE, ValueError()), 503, "auth_unavailable"),
        (AuthApiError(ORIGINAL_MESSAGE, 500, "unexpected_failure"), 503, "auth_unavailable"),
        (AuthApiError(ORIGINAL_MESSAGE, 409, "conflict"), 503, "auth_unavailable"),
        (AuthApiError(ORIGINAL_MESSAGE, 401, None), 503, "auth_unavailable"),
    ],
)
@pytest.mark.parametrize("send", [register, login, refresh, player])
def test_service_failure_is_same_everywhere(client, send, error, status, code):
    assert_error(send(client(error)), status, code)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (AuthWeakPasswordError(ORIGINAL_MESSAGE, 422, ["length"]), "password_weak"),
        (AuthApiError(ORIGINAL_MESSAGE, 400, "email_address_invalid"), "email_invalid"),
        (AuthApiError("Unable to validate email address: invalid format", 400, "validation_failed"), "email_invalid"),
        (AuthApiError("Password cannot be longer than 72 characters", 400, "validation_failed"), "request_rejected"),
        (AuthApiError(ORIGINAL_MESSAGE, 422, "user_already_exists"), "email_taken"),
        (AuthApiError(ORIGINAL_MESSAGE, 422, "email_exists"), "email_taken"),
        (AuthApiError(ORIGINAL_MESSAGE, 422, "signup_disabled"), "request_rejected"),
    ],
)
def test_register_rejection(client, error, code):
    assert_error(register(client(error)), 400, code)


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthApiError(ORIGINAL_MESSAGE, 400, "invalid_credentials"), 401, "invalid_credentials"),
        (AuthApiError(ORIGINAL_MESSAGE, 400, "email_not_confirmed"), 400, "request_rejected"),
    ],
)
def test_login_rejection(client, error, status, code):
    assert_error(login(client(error)), status, code)


@pytest.mark.parametrize(
    ("send", "error"),
    [
        (refresh, AuthApiError(ORIGINAL_MESSAGE, 400, "refresh_token_not_found")),
        (refresh, AuthSessionMissingError()),
        (player, AuthApiError(ORIGINAL_MESSAGE, 403, "bad_jwt")),
        (player, AuthInvalidJwtError(ORIGINAL_MESSAGE)),
    ],
)
def test_invalid_session(client, send, error):
    assert_error(send(client(error)), 401, "session_invalid")


def test_player_without_token(client):
    assert_error(client().get("/player"), 401, "session_invalid")


def test_success_keeps_response_keys(client):
    http = client()
    session = {"email": ACCOUNT["email"], "access_token": "access-1", "refresh_token": "refresh-1"}
    assert register(http).json() == {"result": True}
    assert login(http).json() == session
    assert refresh(http).json() == session


def test_error_response_has_cors_header(client):
    response = client(AuthRetryableError(ORIGINAL_MESSAGE, 0)).post(
        "/auth/login", json=ACCOUNT, headers={"Origin": "https://example.com"}
    )
    assert response.status_code == 503
    assert response.headers["access-control-allow-origin"] == "*"
