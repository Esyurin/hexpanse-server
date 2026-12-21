from pydantic_settings import BaseSettings, SettingsConfigDict


# .env에서 읽어 오는 설정
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    supabase_url: str
    supabase_publishable_key: str
    supabase_secret_key: str
    # 쉼표로 구분한 허용 출처. 기본값 *는 모든 출처를 허용한다
    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


# 서버가 켜질 때 한 번 읽는다
settings = Settings()
