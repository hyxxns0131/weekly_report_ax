"""b2 테스트 공통 (KHW). 이 PC의 .env·data/를 읽지도 쓰지도 않게 막는다.

b1 테스트(tests/b1/conftest.py)와 같은 생각이다. 12/10 LSH PC에서 b2 테스트 37개가
"검토 필요 1건이 남아 있습니다"(409)로 깨졌다. 깨끗한 폴더에서는 모두 통과했다.
b2 테스트가 b1 결과를 받는 길(API 안에서 b1 코드)이 그 PC의 .env(수집 API 키·드라이브 폴더)와
data/(법령 고객사·재안내 등)를 그대로 읽었기 때문이다.

테스트마다
- data/ 폴더(DATA_DIR)와 로컬 DB는 임시 폴더다.
- 외부 연결 값(수집 API 주소·키, 공공데이터·식품안전나라·법제처 키, 드라이브 폴더, 구글 로그인 파일,
  Gmail, Supabase, AI 키)은 빈 값으로 둔다. 빈 값으로 "넣어 두어야" core/config.py의
  load_dotenv(override=False)가 .env 값으로 덮지 않는다.
- 메일 발송은 끈다.
필요한 테스트는 이 위에 monkeypatch로 다시 바꾼다 (예: 드라이브 보관 테스트의 폴더 ID).
"""

from pathlib import Path

import pytest

from app.core.config import get_settings

# 빈 값으로 둘 외부 연결 값 (.env.example 기준)
BLANK = [
    # 수집 (b1이 b2 테스트 안에서 돌 때)
    "LAW_API_OC",
    "DATA_GO_KR_SERVICE_KEY",
    "FOODSAFETY_API_KEY",
    *[
        f"{sid}{suffix}"
        for sid in (
            "IMPFOOD_UNFIT",
            "IMPFOOD_INSPECTION",
            "IMPFOOD_LAW_POLICY",
            "MFDS_NOTICE",
            "GYEONGIN_NEWSLETTER",
        )
        for suffix in ("_API", "_API_KEY")
    ],
    # 구글 드라이브·Gmail
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "DRIVE_CUSTOMERS_FOLDER_ID",
    "DRIVE_REPORTS_FOLDER_ID",
    "DRIVE_LAW_FOLDER_ID",
    "GMAIL_SENDER",
    "GMAIL_STAFF_TO",
    # Supabase·AI
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
]


@pytest.fixture(autouse=True)
def no_local_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in BLANK:
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("MAIL_SEND_ENABLED", "false")
    # 구글 로그인 파일은 없는 임시 경로로 (이 PC의 token.json을 쓰지 않게)
    monkeypatch.setenv("GOOGLE_TOKEN_FILE", str(tmp_path / "no_token.json"))
    monkeypatch.setenv("GOOGLE_CREDENTIALS_FILE", str(tmp_path / "no_credentials.json"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LOCAL_DB_PATH", str(tmp_path / "weekly.db"))
    get_settings.cache_clear()
