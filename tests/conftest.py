import os

# src.main을 불러오기 전에 가짜 설정을 채운다. 환경 변수가 .env보다 우선하므로 실제 Supabase를 쓰지 않는다
os.environ["SUPABASE_URL"] = "http://supabase.invalid"
os.environ["SUPABASE_PUBLISHABLE_KEY"] = "test-publishable-key"
os.environ["SUPABASE_SECRET_KEY"] = "test-secret-key"
os.environ["CORS_ORIGINS"] = "*"
