"""Vercel 배포용 백엔드 입구 (KHS, 12-13 시연용).

Vercel은 이 파일의 app을 띄운다(vercel.json services.backend). 로컬 실행(uvicorn app.main:app)과
코드는 같고, 서버리스에서만 필요한 기본값을 먼저 정한다. .env 값이 있으면 그쪽이 이긴다.

시연용 한계 (12-13 HS 결정, 실제 업무용 아님):
- 서버 파일은 /tmp에만 쓸 수 있고 서버가 바뀌면 사라진다 → 작업 데이터(SQLite)가 유지되지 않는다.
- 응답을 돌려준 뒤의 뒤쪽 작업(보고서 자동 생성, 매일 자동 수집)은 끝까지 돌지 않을 수 있다.
- 구글 로그인: PC는 데스크톱용 OAuth 클라이언트(127.0.0.1로 돌아옴)를 쓴다. 배포 주소로 돌아오려면
  구글 콘솔에서 '웹 애플리케이션' 클라이언트를 따로 만들고 승인된 리디렉션 URI에
  https://<배포 주소>/api/core/auth/google/callback 을 넣은 뒤, 그 ID·보안 비밀을 Vercel 환경 변수
  GOOGLE_CLIENT_ID·GOOGLE_CLIENT_SECRET에 넣는다. 기다리는 로그인은 서버 메모리에 있어서
  서버가 바뀌면 "로그인 시간이 지났어요"가 뜰 수 있다(다시 누르면 된다). token.json도 /tmp라
  드라이브·Gmail 연결은 오래 유지되지 않는다.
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
# 서버리스는 /tmp 밖에 쓸 수 없다. .env를 붙여 넣어 DATA_DIR=data 같은 PC 값이 들어와도
# /var/task(읽기 전용)를 가리키지 않게 덮어쓴다 (12-13: "readonly database" 500).
os.environ["DATA_DIR"] = f"{_TMP}/data"
os.environ["LOCAL_DB_PATH"] = f"{_TMP}/data/weekly.db"
os.environ["GOOGLE_TOKEN_FILE"] = f"{_TMP}/token.json"
os.environ.setdefault("B1_AUTO_COLLECT", "off")  # 매일 9시 일꾼은 서버리스에서 못 돈다
_host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") or os.environ.get("VERCEL_URL")
if _host:
    # 메일 단계가 b1 결과를 HTTP로 읽는다: 127.0.0.1 대신 배포 주소
    os.environ.setdefault("B1_API_BASE", f"https://{_host}/api/b1")

from app.core.storage.local_db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()  # 서버리스는 lifespan이 늦거나 안 돌 수 있어 테이블을 먼저 만든다


class _ForwardedHttps:
    """Vercel 앞단이 https를 풀고 넘겨서 서버는 http로 알고 있다. 구글 로그인 돌아올 주소가
    http://…로 만들어져 redirect_uri_mismatch가 났다 → 앞단이 알려 준 https·주소로 바꾼다.
    app은 FastAPI 그대로 두고 미들웨어로만 단다(Vercel이 app 종류를 보고 실행 방식을 정한다)."""

    def __init__(self, inner):  # noqa: ANN001
        self.inner = inner

    async def __call__(self, scope, receive, send):  # noqa: ANN001
        if scope.get("type") in ("http", "websocket"):
            headers = list(scope.get("headers") or [])
            found = {bytes(k).lower(): bytes(v) for k, v in headers}
            proto = (
                found.get(b"x-forwarded-proto", b"https").decode().split(",")[0].strip()
            )
            scope = dict(scope, scheme=proto or "https")
            host = found.get(b"x-forwarded-host")
            if host:
                host = host.split(b",")[0].strip()
                scope["headers"] = [
                    (k, v) for k, v in headers if bytes(k).lower() != b"host"
                ]
                scope["headers"].append((b"host", host))
        await self.inner(scope, receive, send)


app.add_middleware(_ForwardedHttps)


__all__ = ["app"]
