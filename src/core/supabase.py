from supabase import ClientOptions, create_client

from src.core.config import settings

# Supabase에 요청을 보낼 클라이언트를 만든다
def make_supabase_client():
    return create_client(
        settings.supabase_url,
        settings.supabase_publishable_key,
        # 로그인 정보를 클라이언트에 남기지 않는다
        options=ClientOptions(persist_session=False, auto_refresh_token=False),
    )

# 비밀 키로 접속해 RLS를 건너뛰고 테이블을 읽고 쓰는 클라이언트를 만든다
def make_admin_client():
    return create_client(
        settings.supabase_url,
        settings.supabase_secret_key,
        options=ClientOptions(persist_session=False, auto_refresh_token=False),
    )