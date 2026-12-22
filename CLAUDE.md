# hexpanse-server

Hexpanse(육각 타일 문명 인크리멘탈 게임) 게임 서버. 수업에서 만든 capybara-server를 복사해 시작했다. Render(Singapore, 무료 플랜)에 https://hexpanse-server.onrender.com 으로 배포돼 있고, main에 push하면 자동으로 다시 배포된다.

- 기획의 원본은 노션에 있다. API와 저장 정책은 노션 「서버·데이터 설계서」를 따른다: https://app.notion.com/p/43df21fbd9ae81cbb95ee1775b798660
- API는 `src/main.py`에 둔다. 클라이언트(Unity, `Esyurin/Hexpanse`)가 쓰는 주소와 응답 JSON 키를 바꿀 때는 클라이언트도 함께 고친다.
- 공통 설정과 Supabase 연결 코드는 `src/core/`에 둔다. 환경 변수 이름은 `.env.example`에 남기고 실제 키가 든 `.env`는 커밋하지 않는다.
- 서버는 프로젝트 루트에서 `uv run uvicorn src.main:app --reload`로 켠다.
- 테스트는 `uv run pytest`로 실행한다. 가짜 인증 클라이언트를 쓰므로 Supabase에 요청하지 않는다.
- 인증 오류의 상태 코드와 `code`는 `src/core/auth_errors.py`에서만 정한다. 클라이언트의 `AuthErrorParser`가 같은 `code`를 읽는다.
- 데이터베이스 요청은 `src/core/database_errors.py`의 `execute_query`로 실행한다. 일시 오류는 503, 나머지는 500으로 응답하고 원래 오류는 로그에만 남긴다.
- 기획 수치는 노션 「경제·성장 밸런스 설계서」 → `sql/002_create_design_tables.sql`과 `src/core/design_tables.py`의 `DESIGN_TABLES_VERSION` → Supabase 테이블 → 배포 순서로 고친다. SQL 파일을 함께 고치지 않으면 다시 실행할 때 옛 값으로 돌아간다. 게임에는 Supabase의 값이 바로 적용된다. 심사가 시작된 뒤에는 `resource_spawns`를 바꾸지 않는다(이미 만든 지도의 자원 위치가 달라진다).
- 테이블을 추가하면 Supabase에서 SQL을 먼저 실행하고 서버를 배포한다.
- Web 빌드(itch.io)가 호출하므로 CORS 설정을 지우지 않는다.
