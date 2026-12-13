"""Vercel 배포용 백엔드 입구 (KHS, 12-13 시연용).

Vercel은 이 파일의 app을 띄운다(vercel.json services.backend). 로컬 실행(uvicorn app.main:app)과
코드는 같고, 서버리스에서만 필요한 기본값을 먼저 정한다. .env 값이 있으면 그쪽이 이긴다.

시연용 한계 (12-13 HS 결정, 실제 업무용 아님):
- 서버 파일은 /tmp에만 쓸 수 있고 서버가 바뀌면 사라진다 → 작업 데이터(SQLite)가 유지되지 않는다.
- 응답을 돌려준 뒤의 뒤쪽 작업(보고서 자동 생성, 매일 자동 수집)은 끝까지 돌지 않을 수 있다.
- 구글 로그인은 데스크톱용 OAuth라 배포 주소로는 돌아오지 못한다 → 아이디·비밀번호 로그인만.
"""

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))


def _strip_inline_comments() -> None:
    """.env를 Vercel 환경 변수에 그대로 붙여 넣으면 `2   # 설명`처럼 주석까지 값이 된다.
    숫자 설정은 서버가 켜지자마자 죽고(COLLECT_DELAY_SEC), 참·거짓 설정은 말없이 꺼진다
    (LLM_ENABLED). 공백 뒤 # 부터는 지운다 (12-13 KHS, 배포에서만)."""
    for key, value in list(os.environ.items()):
        cut = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        if cut != value:
            os.environ[key] = cut


_strip_inline_comments()

_TMP = "/tmp/weekly_report"
os.environ.setdefault("DATA_DIR", f"{_TMP}/data")
os.environ.setdefault("GOOGLE_TOKEN_FILE", f"{_TMP}/token.json")
os.environ.setdefault("B1_AUTO_COLLECT", "off")  # 매일 9시 일꾼은 서버리스에서 못 돈다
_host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") or os.environ.get("VERCEL_URL")
if _host:
    # 메일 단계가 b1 결과를 HTTP로 읽는다: 127.0.0.1 대신 배포 주소
    os.environ.setdefault("B1_API_BASE", f"https://{_host}/api/b1")

from app.core.storage.local_db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()  # 서버리스는 lifespan이 늦거나 안 돌 수 있어 테이블을 먼저 만든다

__all__ = ["app"]
