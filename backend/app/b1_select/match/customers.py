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
from app.core.schema import CustomerMatch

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
    # 12-09 계약 고객사: 원본(드라이브) 키워드에 담당자가 더하거나 뺀 것 (match/manual_customers.py)
    keywords_edited: bool = False  # 추가·제외가 하나라도 있음
    added: list[Keyword] = Field(default_factory=list)  # 담당자가 더한 키워드
    excluded: list[Keyword] = Field(default_factory=list)  # 판단에서 뺀 원본 키워드
    new_base: list[Keyword] = Field(default_factory=list)  # 담당자가 확인 전인 원본 새 키워드
    seen_base: list[Keyword] | None = None  # 덧붙인 등록에서만: 마지막으로 본 원본 키워드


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


LOAD_FAIL = "고객사 목록(구글 드라이브)을 읽지 못해"


def load_error() -> str:
    """드라이브 고객사 목록을 못 읽었으면(또는 한 곳도 없으면) 그 이유, 읽었으면 "".

    12-09: 못 읽은 채 다시 판단하면 계약 고객사가 없는 것으로 보고 AI 판단을 지워, 항목이
    무관으로 바뀌어 메일에서 조용히 빠진다. 이때는 판단·결과 내보내기를 멈춘다
    (match/service.match_item, pipeline.rejudge·analyze, result.get_result).
    샘플(드라이브 폴더 없음)일 때는 늘 "".
    """
    fid = folder_id()
    if not fid:
        return ""
    customers, message = _from_drive(fid)
    if customers:
        return ""
    why = message or "드라이브 고객사 폴더에 고객사가 한 곳도 없습니다."
    return (
        f"{LOAD_FAIL} 고객사 판단을 멈췄습니다. "
        f"연결 설정에서 구글 드라이브를 확인한 뒤 새로 고쳐 주세요. ({why})"
    )


def live_ids(customers: list[Customer] | None = None) -> set[str] | None:
    """지금 있는 고객사 ID. 목록을 못 읽었으면 None(= 거르지 않음, 있던 판단을 숨기지 않는다)."""
    if load_error():
        return None
    return {c.customer_id for c in (customers if customers is not None else load_customers())}


def known[CM: CustomerMatch](
    matches: list[CM], customers: list[Customer] | None = None
) -> list[CM]:
    """지운 고객사(직접 등록 삭제·드라이브에서 빠짐)의 판단은 뺀다 (12-09).

    담당자가 ✔로 정한 판단(final_matched=True)은 다시 판단해도 지우지 않으므로, 고객사를 지워도
    DB에 남는다. 그대로 두면 메일 탭이 이름 없는 'M003' 앞으로 메일을 만든다.
    DB에서 지우지는 않는다(되살리면 다시 보인다)."""
    ids = live_ids(customers)
    return matches if ids is None else [m for m in matches if m.customer_id in ids]


def _base() -> list[Customer]:
    fid = folder_id()
    return _from_drive(fid)[0] if fid else load_samples()


def originals() -> dict[str, list[Keyword]]:
    """계약 고객사(드라이브·샘플) ID → 원본 키워드 (담당자 추가·제외 전)."""
    return {c.customer_id: list(c.keywords) for c in _base()}


def typed_words(customer: Customer, found: list[str]) -> list[str]:
    """판단에 쓴 단어(표준 식품유형·제조사·HS) → 고객사에 입력된 글자 그대로 (12-09 사용자 요청).

    화면 'A사(와인)'처럼 담당자가 "이 회사 키워드가 이거였지" 하고 바로 알아보게 한다.
    직접 등록은 입력 단어(words), 드라이브·샘플은 키워드 칸 글자를 쓴다.
    표준 이름이 같은 단어는 하나만.
    """
    from app.b1_select.food_type.normalize import normalize_food_type

    def norm(w: str) -> str:
        return normalize_food_type(w) or w

    want = {w for w in found if w}
    want_n = {norm(w) for w in want}
    pool = [
        *customer.words,
        *(k.group for k in customer.keywords if k.group),
        *(k.food_type for k in customer.keywords),
    ]
    out: list[str] = []
    seen: set[str] = set()
    for t in pool:
        if t and norm(t) not in seen and (t in want or norm(t) in want_n):
            seen.add(norm(t))
            out.append(t)
    out += [x for x in [*customer.makers, *customer.hs_codes] if x in want and x not in out]
    return out


def same_keyword(a: Keyword, b: Keyword) -> bool:
    """같은 키워드인가. 식품유형은 표준 이름으로 비교한다 (원본 "와인" = 제외 칸 "과실주")."""
    from app.b1_select.food_type.normalize import normalize_food_type

    if a.origin_country != b.origin_country:
        return False
    return a.food_type == b.food_type or normalize_food_type(a.food_type) == normalize_food_type(
        b.food_type
    )


def _merge(b: Customer, regs: list[Customer]) -> None:
    """원본 b에 덧붙인 등록들을 합친다: 판단 키워드 = (원본 − 제외) + 추가 (12-09)."""
    orig = list(b.keywords)
    b.excluded = [e for m in regs for e in m.excluded]
    b.keywords = [k for k in orig if not any(same_keyword(k, e) for e in b.excluded)]
    for m in regs:
        b.added += [k for k in m.keywords if not any(same_keyword(k, a) for a in b.added)]
        b.makers += [x for x in m.makers if x not in b.makers]
        b.words += [x for x in m.words if x not in b.words]
        b.products = "\n".join(x for x in (b.products, m.products) if x)
        b.domain = b.domain or m.domain
    b.keywords += [k for k in b.added if not any(same_keyword(k, x) for x in b.keywords)]
    b.keywords_edited = bool(b.added or b.excluded)
    seen = [s for m in regs if m.seen_base is not None for s in m.seen_base]
    if any(m.seen_base is not None for m in regs):  # 새 원본 키워드는 판단에 쓰고 알리기만 (A)
        b.new_base = [o for o in orig if not any(same_keyword(o, s) for s in seen)]


def load_customers() -> list[Customer]:
    from app.b1_select.match import manual_customers, persona

    out = [c.model_copy(deep=True) for c in _base()]
    by_id = {c.customer_id: c for c in out}
    regs: dict[str, list[Customer]] = {}
    for m in manual_customers.load():
        if (m.base_id or "") in by_id:
            regs.setdefault(m.base_id or "", []).append(m)
        else:
            out.append(m)  # 새 화주, 또는 계약 고객사를 지금 못 읽음 → 따로 둔다
    for bid, ms in regs.items():
        _merge(by_id[bid], ms)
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
