from datetime import datetime, timedelta, timezone

import uvicorn
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from supabase_auth.errors import AuthApiError, AuthInvalidJwtError

from src.core.config import settings
from src.core.supabase import make_admin_client, make_supabase_client

app = FastAPI()

# itch.io에서 실행되는 Web 빌드는 다른 도메인에서 요청하므로 CORS를 허용한다.
# 토큰은 쿠키가 아니라 Authorization 헤더로 보내므로 allow_credentials는 쓰지 않는다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# 서버 주소만 열었을 때 서버가 깨어 있는지 알려 준다
@app.get("/")
def root():
    return {"message": "Hexpanse 서버가 깨어 있습니다"}


# 한국 시간(UTC+9)
KST = timezone(timedelta(hours=9))


# GET /time 요청에 서버의 지금 시각을 돌려준다. 클라이언트는 부팅할 때 이걸로 서버를 깨운다
@app.get("/time")
def server_time():
    now = datetime.now(KST)
    return {"now": now.isoformat(timespec="seconds")}


class AccountRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


def session_response(result):
    return {
        "email": result.user.email,
        "access_token": result.session.access_token,
        "refresh_token": result.session.refresh_token,
    }


# POST /auth/register 요청이 오면 Supabase Auth에 가입시킨다
@app.post("/auth/register")
def register(body: AccountRequest):
    client = make_supabase_client()

    try:
        client.auth.sign_up({"email": body.email, "password": body.password})
    except AuthApiError as error:
        if error.code == "user_already_exists":
            raise HTTPException(status_code=400, detail="이미 가입한 이메일입니다.")
        raise

    return {"result": True}


# POST /auth/login 요청이 오면 Supabase Auth에 로그인하고 토큰을 돌려준다
@app.post("/auth/login")
def login(body: AccountRequest):
    client = make_supabase_client()

    try:
        result = client.auth.sign_in_with_password({"email": body.email, "password": body.password})
    except AuthApiError as error:
        # 없는 이메일이든 틀린 비밀번호든 같은 401로 돌려준다
        if error.code == "invalid_credentials":
            raise HTTPException(status_code=401, detail="이메일 또는 비밀번호가 올바르지 않습니다.")
        raise

    return session_response(result)


# POST /auth/refresh 요청이 오면 저장해 둔 refresh token으로 새 토큰을 받는다 (자동 로그인)
@app.post("/auth/refresh")
def refresh(body: RefreshRequest):
    client = make_supabase_client()

    try:
        result = client.auth.refresh_session(body.refresh_token)
    except AuthApiError:
        # 만료됐거나 이미 쓴 refresh token이면 다시 로그인해야 한다
        raise HTTPException(status_code=401, detail="다시 로그인해 주세요.")

    return session_response(result)


# 요청 헤더에서 「Authorization: Bearer 토큰」을 읽는다
bearer_scheme = HTTPBearer(auto_error=False)


# 토큰을 Supabase Auth에 보내 누가 보낸 요청인지 알아낸다
def get_current_user(credentials=Depends(bearer_scheme)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")

    client = make_supabase_client()

    try:
        result = client.auth.get_user(credentials.credentials)
    except (AuthApiError, AuthInvalidJwtError):
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")

    return {"user_id": result.user.id, "email": result.user.email}


# 기획 데이터 테이블 목록. 응답 키 → Supabase 테이블 이름.
# 경제·성장 밸런스 설계서가 확정되면 테이블을 만들고 여기에 추가한다.
DESIGN_TABLES: dict[str, str] = {}

# 기획 데이터를 바꾸면 올린다. 클라이언트가 캐시를 비교할 때 쓴다.
DESIGN_TABLES_VERSION = 1


# GET /tables 요청에 모든 기획 데이터를 한 번에 돌려준다 (테이블마다 요청하지 않는다)
@app.get("/tables")
def tables():
    client = make_supabase_client()

    data = {}
    for key, table_name in DESIGN_TABLES.items():
        data[key] = client.table(table_name).select("*").execute().data

    return {"version": DESIGN_TABLES_VERSION, "tables": data}


# GET /player 요청에 저장된 진행 데이터와 서버 기준 오프라인 경과 초를 돌려준다
@app.get("/player")
def get_player(user=Depends(get_current_user)):
    client = make_admin_client()

    result = (
        client.table("player_data")
        .select("data,updated_at")
        .eq("user_id", user["user_id"])
        .execute()
    )

    # 아직 저장한 적이 없으면 빈 데이터와 0초를 돌려준다
    if not result.data:
        return {"data": {}, "offline_seconds": 0}

    row = result.data[0]
    updated_at = datetime.fromisoformat(row["updated_at"])
    # 클라이언트 시계가 아니라 서버 시각으로 계산해 시간 조작을 막는다
    offline_seconds = max(0, int((datetime.now(timezone.utc) - updated_at).total_seconds()))

    return {"data": row["data"], "offline_seconds": offline_seconds}


# POST /player 요청이 오면 진행 데이터를 저장한다. 저장 시각은 서버가 기록한다
@app.post("/player")
def save_player(player_data: dict, user=Depends(get_current_user)):
    client = make_admin_client()

    client.table("player_data").upsert(
        {
            "user_id": user["user_id"],
            "data": player_data,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        on_conflict="user_id",
    ).execute()

    return {"result": True}


if __name__ == "__main__":
    uvicorn.run("src.main:app", reload=True)
