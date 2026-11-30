"""B1-10 식품안전나라 I2510 품목유형코드 → config/b1/i2510_types.json.

- 식품유형(식물성·동물성·가공식품 …)과 기구 및 용기포장 재질(합성수지제 > 올레핀계 >
  폴리프로필렌 …)의 이름·상위 코드를 담은 공개 분류표다. 사용 중(USE_YN=Y)인 것만 둔다.
- 저장 형식: {"_note", "_source", "fetched_at", "types": {코드: [이름, 상위 코드, 단계]}}
- 다시 받기: `cd backend && .venv\\Scripts\\python -m app.b1_select.food_type.i2510`
  (.env의 FOODSAFETY_API_KEY 사용. 키 값은 출력하지 않는다.)
"""

import json
import os
from datetime import date

import httpx

from app.core.config import REPO_ROOT, get_settings

SERVICE = "I2510"
OUT = REPO_ROOT / "backend" / "config" / "b1" / "i2510_types.json"
PAGE = 1000
MAX_PAGES = 20
TIMEOUT = 60.0


def _url(key: str, start: int, end: int) -> str:
    return f"http://openapi.foodsafetykorea.go.kr/api/{key}/{SERVICE}/json/{start}/{end}"


def fetch_rows(key: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for page in range(MAX_PAGES):
        start = page * PAGE + 1
        res = httpx.get(_url(key, start, start + PAGE - 1), timeout=TIMEOUT)
        res.raise_for_status()
        body = res.json().get(SERVICE, {})
        code = body.get("RESULT", {}).get("CODE", "")
        if code not in ("INFO-000", ""):
            raise RuntimeError(f"I2510 응답 {code}: {body.get('RESULT', {}).get('MSG', '')}")
        part = body.get("row", [])
        rows.extend(part)
        if len(part) < PAGE:
            break
    return rows


def to_table(rows: list[dict[str, str]]) -> dict[str, list[str]]:
    """사용 중인 행만 {코드: [이름, 상위 코드, 단계]}로. 상위 코드가 자기 자신이면 비운다."""
    out: dict[str, list[str]] = {}
    for r in rows:
        if r.get("USE_YN") != "Y":
            continue
        code = (r.get("PRDLST_CD") or "").strip()
        name = (r.get("KOR_NM") or "").strip()
        if not (code and name):
            continue
        parent = (r.get("HRNK_PRDLST_CD") or "").strip()
        out[code] = [name, "" if parent == code else parent, str(r.get("LV") or "").strip()]
    return dict(sorted(out.items()))


def dumps(data: dict[str, object]) -> str:
    """types는 코드 1개 = 1줄로 써서 다시 받았을 때 바뀐 줄만 diff에 보이게 한다."""
    head = {k: v for k, v in data.items() if k != "types"}

    def j(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    lines = [f"  {j(k)}: {j(v)}," for k, v in head.items()]
    types: dict[str, list[str]] = data["types"]  # type: ignore[assignment]
    rows = [f"    {j(c)}: {j(v)}" for c, v in types.items()]
    return "{\n" + "\n".join(lines) + '\n  "types": {\n' + ",\n".join(rows) + "\n  }\n}\n"


def main() -> None:
    get_settings()  # .env → os.environ
    key = os.environ.get("FOODSAFETY_API_KEY", "").split("#")[0].strip()
    if not key:
        raise SystemExit("FOODSAFETY_API_KEY가 비어 있습니다 (.env)")
    rows = fetch_rows(key)
    table = to_table(rows)
    data = {
        "_note": "B1-10 식품유형·기구 재질 상하위 (식품안전나라 I2510, 사용 중인 것만). "
        "types: 코드 → [이름, 상위 코드, 단계]. 자동 생성 파일이라 손으로 고치지 않는다. "
        "데모 표기·별칭은 food_types.json에 둔다.",
        "_source": "식품안전나라 Open API I2510 품목유형코드",
        "fetched_at": date.today().isoformat(),
        "types": table,
    }
    OUT.write_text(dumps(data), encoding="utf-8", newline="\n")  # .gitattributes eol=lf
    print(f"I2510 {len(rows)}행 중 사용 중 {len(table)}개 저장: {OUT.name}")


if __name__ == "__main__":
    main()
