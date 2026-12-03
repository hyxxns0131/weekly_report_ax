"""B1-11 고객사 설정 읽기 (가명 ID).

- .env의 DRIVE_CUSTOMERS_FOLDER_ID가 있으면 구글 드라이브에서 읽는다(match/drive_customers.py).
  드라이브를 못 읽으면 빈 목록 + 이유(status)를 남긴다. 가상 샘플로 바꿔 치지 않는다
  (실제 운영에서 가짜 고객사로 판단하면 안 되므로).
- 비어 있으면 backend/config/b1/customers/sample_*.json(가상 A사·B사·C사)만 읽는다.
- 둘 중 어느 쪽이든, 설정 화면에서 입력한 화주(match/manual_customers.py, data/ 로컬 파일)를 더한다.
- 드라이브 결과는 CACHE_SEC 동안 기억한다. 파일 내용은 drive.fetch_bytes가 수정 시각으로 캐시한다.
실명은 저장소에 두지 않는다.
"""

import json
import os
import time

from pydantic import BaseModel, Field

from app.core.config import REPO_ROOT, get_settings

CUSTOMERS_DIR = REPO_ROOT / "backend" / "config" / "b1" / "customers"
FOLDER_ENV = "DRIVE_CUSTOMERS_FOLDER_ID"
CACHE_SEC = 300


class Keyword(BaseModel):
    origin_country: str | None = None
    food_type: str
    group: str | None = None  # 화면 입력 품목 "주류(과실주, 위스키)"의 상위 품목 "주류"


class Customer(BaseModel):
    customer_id: str
    display_name: str
    keywords: list[Keyword] = Field(default_factory=list)
    makers: list[str] = Field(default_factory=list)
    hs_codes: list[str] = Field(default_factory=list)
    manual: bool = False  # 설정 화면에서 담당자가 입력한 화주 (data/ 로컬 파일)
    products: str = ""  # 화면에 입력한 품목 원문
    base_id: str | None = None  # 화면 입력이 덧붙는 계약 고객사 ID (match/manual_customers.py)
    virtual: bool = False  # 가상(시연용) 고객사: 샘플 JSON, 파일 이름에 "가상"이 든 드라이브 파일
    persona: str = ""  # 화면 표시용 한 줄 "(전기밥솥) 용기 회사" (match/persona.py, 저장 안 함)
    # 아래는 보고서용 고객사 등록(match/manual_customers.py)에서 온 값
    domain: str | None = None  # food | agri | additive | container
    food_types: list[str] = Field(default_factory=list)  # 입력한 식품유형 원문
    origins: list[str] = Field(default_factory=list)  # 입력한 원산지 원문 (비면 전 국가)
    words: list[str] = Field(default_factory=list)  # 그 밖의 키워드


class CustomerSource(BaseModel):
    source: str  # "drive" | "sample"
    count: int
    message: str = ""


_cache: dict[str, tuple[float, list[Customer], str]] = {}


def folder_id() -> str:
    get_settings()  # .env를 읽어 os.environ에 올린다
    return os.environ.get(FOLDER_ENV, "").split("#")[0].strip()


def load_samples() -> list[Customer]:
    files = sorted(CUSTOMERS_DIR.glob("*.json"))
    out = [Customer.model_validate(json.loads(f.read_text(encoding="utf-8"))) for f in files]
    for c in out:
        c.virtual = True
    return out


def _from_drive(fid: str) -> tuple[list[Customer], str]:
    hit = _cache.get(fid)
    if hit and time.monotonic() - hit[0] < CACHE_SEC:
        return hit[1], hit[2]
    from app.b1_select.match import drive_customers
    from app.core.gmail_client import GoogleAuthError
    from app.core.storage.drive import DriveError

    try:
        res = drive_customers.fetch(fid)
        customers, message = res.customers, res.message()
    except (GoogleAuthError, DriveError) as e:
        customers, message = [], f"드라이브 고객사 읽기 실패: {e}"
    _cache[fid] = (time.monotonic(), customers, message)
    return customers, message


def clear_cache() -> None:
    _cache.clear()


def load_customers() -> list[Customer]:
    from app.b1_select.match import manual_customers, persona

    fid = folder_id()
    base = _from_drive(fid)[0] if fid else load_samples()
    out = [c.model_copy(deep=True) for c in base]
    by_id = {c.customer_id: c for c in out}
    for m in manual_customers.load():
        b = by_id.get(m.base_id or "")
        if not b:
            out.append(m)  # 새 화주, 또는 계약 고객사를 지금 못 읽음 → 따로 둔다
            continue
        b.keywords += [k for k in m.keywords if k not in b.keywords]
        b.makers += [x for x in m.makers if x not in b.makers]
        b.words += [x for x in m.words if x not in b.words]
        b.products = "\n".join(x for x in (b.products, m.products) if x)
        b.domain = b.domain or m.domain
    for c in out:
        c.persona = c.persona or persona.describe(c)
    return out


def status() -> CustomerSource:
    from app.b1_select.match import manual_customers

    n_manual = len(manual_customers.load())
    extra = f" + 화면 입력 화주 {n_manual}곳" if n_manual else ""
    fid = folder_id()
    if not fid:
        n = len(load_samples())
        return CustomerSource(
            source="sample", count=n + n_manual, message=f"가상 샘플 고객사 {n}곳{extra}"
        )
    customers, message = _from_drive(fid)
    return CustomerSource(source="drive", count=len(customers) + n_manual, message=message + extra)


def names() -> dict[str, str]:
    return {c.customer_id: c.display_name for c in load_customers()}
