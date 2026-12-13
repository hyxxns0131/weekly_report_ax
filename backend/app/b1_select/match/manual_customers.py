"""B1-11·B1-15 보고서용 고객사 등록 (2026-12 기업 피드백, 12-02 미팅).

담당자가 고객사명과 취급 품목·식품유형·원산지·해외 제조사·키워드를 직접 등록하면 매칭에 쓴다.
식품·농산물·식품첨가물·기구용기 고객사 모두 받는다. 기구·용기 신고 관리 데이터와는 따로 둔다.
- 품목 형식: "상위(하위, 하위)" 또는 단어 하나. 여러 품목은 줄바꿈·";"·괄호 밖 ","로 나눈다.
  예) "주류(과실주, 위스키)" → 하위 유형 과실주·위스키 (상위 품목 주류)
- 품목·식품유형은 키워드가 된다. 원산지를 적으면 키워드마다 그 원산지를 붙이고, 비우면 전 국가.
  줄 앞에 "영국: 위스키"처럼 나라를 쓰면 그 줄만 그 원산지 (12-09).
- 전체 키워드 탭 [키워드 보기] 표와 등록/수정 탭은 같은 등록을 고친다 (12-09 쌍방향).
  계약 고객사는 원본(드라이브) 키워드를 통째로 바꾸지 않고 "추가"(등록 글)와 "제외"(excluded)만
  기록한다 → 판단 키워드 = (원본 − 제외) + 추가. 드라이브 원본 파일은 고치지 않는다.
  seen_base는 담당자가 마지막으로 본 원본 키워드. 원본에 새 키워드가 생기면 바로 판단에 쓰고
  (12-09 사용자 결정 A: 누락보다 과다가 낫다) 화면에 "원본에 새 키워드 n개"를 알린다.
- 해외 제조사는 제조사 규칙(1순위)에, 키워드는 Customer.words에 둔다.
- 계약 고객사(드라이브·샘플)를 고르면 base_id에 그 ID를 두고 그 고객사에 덧붙인다
  (customers.load_customers). 고르지 않으면 새 화주. ID는 가명(M001…).
- 저장: 구글 드라이브 고객사 폴더의 등록 파일이 기준(match/customer_drive.py).
  이 PC의 data/ 파일은 사본이자 대기열이다. 드라이브에 못 올리면 pending으로 두고 다시 올린다.
  올릴 때는 드라이브를 먼저 읽고 이 PC에서 더한·고친·지운 화주만 합친다(12-10, 통째로 덮지 않게).
  실명은 드라이브와 이 PC에만 둔다. Supabase·GitHub·LLM으로 보내지 않는다 (AGENTS.md 0-3).
"""

import json
import re
import time
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.b1_select.food_type.country import known_country, normalize_country
from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match import customer_drive
from app.b1_select.match.customers import Customer, Keyword, folder_id, same_keyword
from app.core.config import get_settings

FILE_NAME = "b1_customers_manual.json"
ID_PREFIX = "M"
PULL_SEC = 300  # 드라이브에서 다시 읽는 간격
LOCAL_ONLY = "드라이브 고객사 폴더가 설정되지 않아 이 PC에만 저장"


class Domain(StrEnum):
    food = "food"  # 식품(가공식품)
    agri = "agri"  # 농·임·수·축산물
    additive = "additive"  # 식품첨가물
    container = "container"  # 기구·용기·포장


class ManualInput(BaseModel):
    display_name: str
    products: str = ""
    base_id: str | None = None  # 계약 고객사 ID (없으면 새 화주)
    domain: Domain | None = None
    food_types: list[str] = Field(default_factory=list)
    origins: list[str] = Field(default_factory=list)  # 비우면 전 국가
    makers: list[str] = Field(default_factory=list)  # 해외 제조사
    words: list[str] = Field(default_factory=list)  # 그 밖의 키워드
    # 12-09 계약 고객사(base_id)만: 판단에서 뺄 원본 키워드 (등록 글과 같은 형식, "영국: 위스키")
    excluded: str = ""
    # 12-09 계약 고객사만: 담당자가 마지막으로 본 원본 키워드
    # (새 키워드 알림 기준. 화면은 보내지 않는다)
    seen_base: list[Keyword] | None = None


class ManualCustomer(ManualInput):
    customer_id: str


class StoreStatus(BaseModel):
    where: str  # "drive" | "local" (드라이브 폴더가 설정되지 않음)
    pending: bool  # 이 PC에만 있고 드라이브에 아직 못 올림
    message: str = ""
    synced_at: str | None = None  # 마지막으로 드라이브에서 받은(또는 올린) 시각
    file_name: str = customer_drive.FILE_NAME
    # 12-12 KHS 요청: 고객사 화면 위 드라이브 연결 상태
    folder_name: str | None = None
    folder_tail: str = ""  # 폴더 ID 끝 4자리 (PC마다 폴더가 다른지 보려고)
    pending_count: int = 0  # 이 PC에만 있고 드라이브에 못 올린 화주 수
    cause: str = ""  # no_folder · not_found · no_permission · not_logged_in · other
    cause_text: str = ""


class ManualError(ValueError):
    pass


_last_pull = 0.0


def store_path() -> Path:
    return get_settings().data_dir / FILE_NAME


def _split_top(text: str) -> list[str]:
    """괄호 밖의 줄바꿈·;·, 로 나눈다."""
    parts: list[str] = []
    depth, cur = 0, ""
    for ch in text:
        if ch in "(（":
            depth += 1
        elif ch in ")）":
            depth = max(depth - 1, 0)
        if depth == 0 and ch in "\n;,":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def parse_products(text: str) -> list[Keyword]:
    out: list[Keyword] = []
    for part in _split_top(text):
        m = re.fullmatch(r"(.+?)\s*[(（](.*)[)）]", part)
        group = normalize_food_type(m.group(1)) if m else None
        subs = [s for s in re.split(r"[,、/]", m.group(2)) if s.strip()] if m else [part]
        if m and not subs:  # "주류()"처럼 하위가 비면 상위 자체를 품목으로
            subs, group = [m.group(1)], None
        for s in subs:
            food = normalize_food_type(s)
            if food and all(k.food_type != food for k in out):
                out.append(Keyword(food_type=food, group=group))
    return out


ORIGIN_LINE = re.compile(r"^\s*([^:：()（）,;]{1,20}?)\s*[:：]\s*(.+)$")


def origin_line(line: str) -> tuple[str | None, str]:
    """ "영국: 위스키" → ("영국", "위스키"). 앞말이 나라 이름이 아니면 줄 그대로."""
    m = ORIGIN_LINE.match(line)
    if m:
        country = known_country(m.group(1))
        if country:
            return country, m.group(2)
    return None, line


def keywords_of(r: ManualInput) -> list[Keyword]:
    """등록 글 → 키워드. 줄 앞 나라("영국: …")가 있으면 그 줄은 그 원산지,
    없으면 원산지 칸(비면 전 국가)."""
    default = [o for o in (normalize_country(x) for x in r.origins) if o]
    out: list[Keyword] = []
    seen: set[tuple[str, str | None]] = set()
    for line in [*r.products.splitlines(), *r.food_types]:
        origin, rest = origin_line(line)
        for k in parse_products(rest):
            for o in [origin] if origin else default or [None]:
                if (k.food_type, o) not in seen:
                    seen.add((k.food_type, o))
                    out.append(k.model_copy(update={"origin_country": o}))
    return out


def table_text(keywords: list[Keyword]) -> tuple[str, list[str]]:
    """키워드 표 → (등록 글, 원산지 칸). keywords_of로 다시 읽으면 같은 표가 된다.

    모든 품목의 원산지가 같으면 원산지 칸에 한 번만 쓰고, 다르면 줄 앞에 "영국: "을 붙인다.
    """
    order: list[tuple[str | None, str]] = []  # (상위 품목, 식품유형)
    origins: dict[tuple[str | None, str], list[str | None]] = {}
    for k in keywords:
        key = (k.group, k.food_type)
        if key not in origins:
            order.append(key)
            origins[key] = []
        if k.origin_country not in origins[key]:
            origins[key].append(k.origin_country)
    sets = {tuple(sorted(o or "" for o in origins[key])) for key in order}
    shared = next(iter(sets)) if len(sets) == 1 else None
    if shared is not None and "" not in shared:  # 모두 같은 원산지 → 원산지 칸에 한 번
        return _lines([(None, key) for key in order]), list(shared)
    return _lines([(o, key) for key in order for o in origins[key]]), []


def _lines(pairs: list[tuple[str | None, tuple[str | None, str]]]) -> str:
    """(원산지, (상위, 식품유형)) → 줄. 같은 원산지·상위 품목은 "주류(과실주, 위스키)"로 묶는다."""
    foods: dict[tuple[str | None, str | None, str], list[str]] = {}
    for origin, (group, food) in pairs:
        key = (origin, group, "") if group else (origin, None, food)  # 상위 없으면 한 줄씩
        foods.setdefault(key, []).append(food)
    lines = []
    for (origin, group, _), names in foods.items():
        body = f"{group}({', '.join(names)})" if group else names[0]
        lines.append(f"{origin}: {body}" if origin else body)
    return "\n".join(lines)


# ── 저장 (이 PC 사본 + 드라이브) ─────────────────────────────


def _state() -> dict[str, Any]:
    p = store_path()
    if not p.exists():
        return {"customers": []}
    data: dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
    return data


def _save_state(rows: list[dict[str, Any]], **meta: Any) -> None:
    p = store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    body = {**{k: v for k, v in _state().items() if k != "customers"}, **meta, "customers": rows}
    p.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _num(customer_id: str) -> int:
    rest = customer_id[len(ID_PREFIX) :] if customer_id.startswith(ID_PREFIX) else ""
    return int(rest) if rest.isdigit() else 0


def last_id(rows: list[dict[str, Any]], *recorded: Any) -> int:
    """지금까지 쓴 가장 큰 화주 번호 (12-08).

    지운 화주의 번호를 새 화주에게 다시 주면, ID로만 저장된 지난 주차 판단·법령 고객사·메일 초안이
    다른 고객사 이름으로 보인다. 그래서 남아 있는 번호와 기록해 둔 번호 중 큰 쪽을 쓴다.
    """
    nums = [_num(str(r.get("customer_id", ""))) for r in rows]
    nums += [x for x in recorded if isinstance(x, int)]
    return max(nums, default=0)


CHANGE_KEYS = ("added", "updated", "removed")


def _changes(st: dict[str, Any]) -> dict[str, list[str]]:
    """드라이브에 아직 못 올린 이 PC 변경 (화주 ID 목록). 12-10 KHW 제보: 통째로 덮어쓰지 않게."""
    raw = st.get("changes")
    if isinstance(raw, dict):
        return {k: [str(x) for x in raw.get(k, [])] for k in CHANGE_KEYS}
    return {k: [] for k in CHANGE_KEYS}


def _record(old: list[dict[str, Any]], new: list[dict[str, Any]], ch: dict[str, list[str]]) -> None:
    """이번 저장에서 더한·고친·지운 화주를 변경 기록에 더한다."""
    before = {str(r.get("customer_id")): r for r in old}
    after = {str(r.get("customer_id")): r for r in new}
    for cid, row in after.items():
        if cid not in before:
            ch["added"].append(cid)
        elif row != before[cid] and cid not in ch["added"]:
            ch["updated"].append(cid)
    for cid in before:
        if cid not in after:
            ch["removed"].append(cid)
            ch["added"] = [x for x in ch["added"] if x != cid]
            ch["updated"] = [x for x in ch["updated"] if x != cid]
    for k in CHANGE_KEYS:
        ch[k] = list(dict.fromkeys(ch[k]))


def merge(
    drive_rows: list[dict[str, Any]],
    local: list[dict[str, Any]],
    ch: dict[str, list[str]],
    last: int,
) -> tuple[list[dict[str, Any]], int]:
    """드라이브 목록 + 이 PC 변경만 → 합친 목록, 마지막 번호 (12-10).

    드라이브가 기준이다(다른 PC가 더한 화주를 지키려고). 이 PC에서 지운 화주는 빼고,
    고친 화주는 이 PC 것으로 바꾸고, 더한 화주는 붙인다. 이 PC에서 더한 번호를 다른 PC가 먼저
    썼으면(드라이브에 같은 번호가 있으면) 새 번호를 준다.
    """
    mine = {str(r.get("customer_id")): r for r in local}
    out = [r for r in drive_rows if str(r.get("customer_id")) not in ch["removed"]]
    index = {str(r.get("customer_id")): i for i, r in enumerate(out)}
    for cid in ch["updated"]:
        if cid in mine and cid in index:
            out[index[cid]] = mine[cid]
        elif cid in mine:
            out.append(mine[cid])  # 드라이브에 없으면(다른 PC가 지움) 이 PC 것을 남긴다
    for cid in ch["added"]:
        if cid not in mine:
            continue
        row = mine[cid]
        if cid in index:  # 다른 PC가 같은 번호를 먼저 씀 → 새 번호
            last += 1
            row = {**row, "customer_id": f"{ID_PREFIX}{last:03d}"}
        out.append(row)
    return out, last_id(out, last)


def _sync(local: list[dict[str, Any]], used: int = 0) -> None:
    """드라이브를 먼저 읽고, 이 PC 변경만 합쳐서 올린다. 못 올리면 합친 목록을 이 PC에 두고 대기."""
    st = _state()
    ch = _changes(st)
    last = last_id(local, st.get("last_id", 0), used)
    fid = folder_id()
    if not fid:
        _save_state(local, pending=False, message=LOCAL_ONLY, last_id=last, changes=None)
        return
    rows, res = customer_drive.pull(fid)
    if not res.ok:  # 못 읽으면 합칠 수 없다: 이 PC 목록과 변경 기록을 그대로 두고 다음에 다시
        _save_state(local, pending=True, message=res.message, last_id=last, changes=ch)
        return
    if rows is None:
        merged = local  # 드라이브에 아직 파일이 없으면 이 PC 목록으로 처음 만든다
    else:
        merged, last = merge(rows, local, ch, last_id(rows, last, res.last_id))
    up = customer_drive.push(fid, merged, last)
    meta: dict[str, Any] = {"pending": not up.ok, "message": up.message, "last_id": last}
    if up.ok:
        meta.update(synced_at=_now(), changes=None)
    else:
        # 못 올려도(예: 403 다른 사람 파일) 드라이브 내용은 받아 둔다. 변경은 남겨 다시 올린다
        meta["changes"] = ch
    _save_state(merged, **meta)


def refresh(force: bool = False) -> None:
    """드라이브 등록 파일을 이 PC 사본으로 받는다. 못 올린 변경이 있으면 합쳐서 올린다."""
    global _last_pull
    fid = folder_id()
    if not fid or (not force and time.monotonic() - _last_pull < PULL_SEC):
        return
    _last_pull = time.monotonic()
    st = _state()
    local: list[dict[str, Any]] = st.get("customers", [])
    ch = _changes(st)
    if st.get("pending") and not any(ch.values()):
        # 12-10 전 형식(변경 기록 없음): 드라이브에 없는 번호만 이 PC가 더한 것으로 본다
        rows, res = customer_drive.pull(fid)
        if not res.ok:
            _save_state(local, message=res.message)
            return
        on_drive = {str(r.get("customer_id")) for r in rows or []}
        ch["added"] = [
            str(r.get("customer_id")) for r in local if r.get("customer_id") not in on_drive
        ]
        _save_state(local, changes=ch)
    if any(ch.values()):
        _sync(local)
        return
    rows, res = customer_drive.pull(fid)
    if not res.ok:
        _save_state(local, message=res.message)
    elif rows is None:
        if local:
            _sync(local)  # 드라이브에 아직 파일이 없으면 처음 올린다
        else:
            _save_state(local, pending=False, message=res.message)
    else:
        last = last_id(rows, st.get("last_id", 0), res.last_id)
        _save_state(rows, pending=False, message=res.message, synced_at=_now(), last_id=last)


def _read() -> list[ManualCustomer]:
    refresh()
    return [ManualCustomer.model_validate(_legacy(r)) for r in _state().get("customers", [])]


def _legacy(row: dict[str, Any]) -> dict[str, Any]:
    """12-09 시험 중 형식(keyword_list 표, replace_base)을 읽는다: 표는 추가 키워드 글로."""
    out = {k: v for k, v in row.items() if k not in ("keyword_list", "replace_base")}
    raw = row.get("keyword_list")
    if raw is None:
        return out
    # 모르는 나라(검사 전에 저장된 오타)는 전 국가로 읽는다 → 화면 표에서 다시 고친다
    table = [
        k.model_copy(update={"origin_country": known_country(k.origin_country)})
        for k in (Keyword.model_validate(x) for x in raw)
    ]
    orig = _originals(row.get("base_id"))
    if orig is None:  # 화면에서 등록한 고객사: 표가 곧 키워드
        text, origins = table_text(table)
        out.update(products=text, food_types=[], words=[], origins=origins)
        return out
    # 계약 고객사: 표를 원본과 비교해 추가·제외로 (set_keywords와 같은 방식)
    text, origins = table_text([k for k in table if not _in(k, orig)])
    out.update(products=text, food_types=[], words=[], origins=origins)
    out["excluded"] = lines_text([o for o in orig if not _in(o, table)])
    out["seen_base"] = [k.model_dump() for k in orig]
    return out


def lines_text(keywords: list[Keyword]) -> str:
    """키워드 → 줄마다 "영국: 위스키" 형식 글 (원산지 칸 없이). 제외 칸에 쓴다."""
    return _lines([(k.origin_country, (k.group, k.food_type)) for k in keywords])


def excluded_of(r: ManualInput) -> list[Keyword]:
    """제외 칸 글 → 키워드. 제외는 늘 원본 키워드를 한 줄에 하나씩 적은 것(lines_text)이라
    한 줄을 통째로 하나로 읽는다. 괄호·쉼표로 나누지 않는다 (12-13):
    "무착색유리제(가열조리용)", "폴리시클로헥산-1,4-디메틸렌테레프탈레이트"처럼
    재질 이름 안의 괄호·쉼표를 나누면 원본과 같지 않게 되어 그 원본이 영영 빠지지 않았다."""
    out: list[Keyword] = []
    for line in r.excluded.splitlines():
        origin, rest = origin_line(line)
        part = rest.strip()
        if not part:
            continue
        k = Keyword(food_type=normalize_food_type(part) or part, origin_country=origin)
        if not _in(k, out):
            out.append(k)
    return out


def _write(rows: list[ManualCustomer], used: int = 0) -> None:
    new = [r.model_dump(mode="json") for r in rows]
    st = _state()
    ch = _changes(st)
    _record(st.get("customers", []), new, ch)
    _save_state(st.get("customers", []), changes=ch)  # 기록 먼저 (올리다 꺼져도 남게)
    _sync(new, used)


def status() -> StoreStatus:
    from app.b1_select.match import drive_status
    from app.b1_select.match.customers import load_error

    st = _state()
    fid = folder_id()
    pending = bool(st.get("pending"))
    message = str(st.get("message", ""))
    ch = _changes(st)
    # 문제 글: 등록 파일 대기 이유, 없으면 계약 고객사(드라이브) 읽기 실패
    problem = (message if pending else "") or load_error()
    drv = drive_status.state(fid, problem)
    return StoreStatus(
        where="drive" if fid else "local",
        pending=pending,
        message=message,
        synced_at=st.get("synced_at"),
        folder_name=drv.folder_name,
        folder_tail=drv.folder_tail,
        pending_count=len({x for k in CHANGE_KEYS for x in ch[k]}),
        cause=drv.cause,
        cause_text=drv.cause_text,
    )


def merged_text(r: ManualInput) -> str:
    """취급 품목·식품유형·키워드를 한 키워드 글로 합친다 (12-07 사용자 결정: 화면 칸 하나로).

    예전에 칸을 나눠 저장한 등록도 그대로 읽힌다.
    """
    return "\n".join(x for x in [r.products.strip(), *r.food_types, *r.words] if x.strip())


def terms(text: str) -> list[str]:
    """글자 비교에 쓸 단어: "주류(과실주, 위스키)" → 주류, 과실주, 위스키."""
    out: list[str] = []
    rest = "\n".join(origin_line(line)[1] for line in text.splitlines())  # 줄 앞 나라는 빼고
    for part in _split_top(rest):
        m = re.fullmatch(r"(.+?)\s*[(（](.*)[)）]", part)
        words = [m.group(1), *re.split(r"[,、/]", m.group(2))] if m else [part]
        out.extend(w.strip() for w in words)
    return _clean(out)


def _to_customer(r: ManualCustomer) -> Customer:
    """키워드 하나를 두 가지로 쓴다 (12-07).

    - 식품유형·재질로: 분류표 상하위까지 비교 (품목 규칙·원산지+식품유형 규칙)
    - 글자로: 제품명·식품유형·본문에 나오면 '검토 필요' (키워드 규칙). 제품명·상표도 여기서 잡힌다
    """
    text = merged_text(r)
    one = r.model_copy(update={"products": text, "food_types": [], "words": []})
    return Customer(
        customer_id=r.customer_id,
        display_name=r.display_name,
        keywords=keywords_of(one),
        excluded=excluded_of(r) if r.base_id else [],
        seen_base=r.seen_base if r.base_id else None,
        makers=list(r.makers),
        words=terms(text),
        manual=True,
        products=text,
        base_id=r.base_id,
        domain=r.domain.value if r.domain else None,
        origins=list(r.origins),
        food_types=list(r.food_types),
    )


def load() -> list[Customer]:
    return [_to_customer(r) for r in _read()]


def _clean(xs: list[str]) -> list[str]:
    out: list[str] = []
    for x in (s.strip() for s in xs):
        if x and x not in out:
            out.append(x)
    return out


def _check(body: ManualInput) -> ManualInput:
    name = body.display_name.strip()
    if not name:
        raise ManualError("고객사(화주) 이름을 입력해 주세요.")
    out = body.model_copy(
        update={
            "display_name": name,
            "products": body.products.strip(),
            "base_id": body.base_id or None,
            "food_types": _clean(body.food_types),
            "origins": _clean(body.origins),
            "makers": _clean(body.makers),
            "words": _clean(body.words),
            "excluded": body.excluded.strip() if body.base_id else "",
        }
    )
    bad = [o for o in out.origins if o.replace(" ", "") not in NO_ORIGIN and not known_country(o)]
    if bad:  # 오타면 그 원산지 키워드가 영영 맞지 않으므로 저장하지 않는다 (12-09)
        raise ManualError(unknown_country(bad))
    # 계약 고객사에 덧붙인 등록은 제외만 있거나 원본 확인 기록만 있어도 된다
    tracked = bool(out.base_id and (out.excluded or out.seen_base is not None))
    if not (keywords_of(out) or out.makers or out.words or tracked):
        raise ManualError("키워드(또는 품목)를 하나 이상 입력해 주세요. 예) 전분, 옥수수")
    return out


def add_words(body: ManualInput) -> Customer:
    """[키워드 추가] 팝업: 같은 고객사 등록에 키워드를 더한다.

    같은 고객사 = 계약 고객사면 같은 base_id, 새 고객사면 같은 이름. 등록이 없으면 새로 만든다.
    이미 있는 키워드는 다시 넣지 않는다.
    """
    body = _check(body)
    for r in _read():
        same = (
            r.base_id == body.base_id
            if body.base_id
            else (not r.base_id and r.display_name == body.display_name)
        )
        if same:
            merged = r.model_copy(update={"words": _clean([*r.words, *body.words])})
            return update(r.customer_id, ManualInput(**merged.model_dump(exclude={"customer_id"})))
    return add(body)


def _originals(base_id: str | None) -> list[Keyword] | None:
    from app.b1_select.match.customers import originals

    return originals().get(base_id) if base_id else None


def _seen(body: ManualInput) -> ManualInput:
    """계약 고객사에 덧붙인 등록을 만들거나 고칠 때 원본 확인 기록이 없으면 지금 원본으로 둔다."""
    if body.base_id and body.seen_base is None:
        return body.model_copy(update={"seen_base": _originals(body.base_id)})
    return body


def add(body: ManualInput) -> Customer:
    body = _check(_seen(body))
    rows = _read()
    # 지운 번호도 다시 쓰지 않는다: 남은 번호와 기록해 둔 마지막 번호 중 큰 쪽 + 1
    n = last_id([r.model_dump(mode="json") for r in rows], _state().get("last_id", 0)) + 1
    row = ManualCustomer(customer_id=f"{ID_PREFIX}{n:03d}", **body.model_dump())
    _write([*rows, row], n)
    return _to_customer(row)


def update(customer_id: str, body: ManualInput) -> Customer:
    # 화면이 보내지 않은 칸(원본 확인 기록, 예전 화면의 제외 칸)은 저장된 값을 지킨다
    keep = [f for f in ("seen_base", "excluded") if f not in body.model_fields_set]
    rows = _read()
    for i, r in enumerate(rows):
        if r.customer_id == customer_id:
            body = body.model_copy(update={f: getattr(r, f) for f in keep})
            body = _check(_seen(body))
            rows[i] = ManualCustomer(customer_id=customer_id, **body.model_dump())
            _write(rows)
            return _to_customer(rows[i])
    raise KeyError(customer_id)


def delete(customer_id: str) -> None:
    rows = _read()
    left = [r for r in rows if r.customer_id != customer_id]
    if len(left) == len(rows):
        raise KeyError(customer_id)
    _write(left, _num(customer_id))  # 지운 번호를 기록해 다음 화주가 다시 받지 않게


NO_ORIGIN = {"전국가", "전체", "전체국가", "모든국가"}
UNKNOWN_PREFIX = "알 수 없는 나라 이름: "


def clean_keywords(keywords: list[Keyword]) -> list[Keyword]:
    """화면에서 고친 표 정리: 식품유형·원산지 표준 이름으로, 빈 줄·같은 줄은 뺀다.
    모르는 나라 이름이면 저장하지 않고 알린다 (오타면 그 줄이 영영 맞지 않으므로)."""
    out: list[Keyword] = []
    unknown: list[str] = []
    for k in keywords:
        food = (normalize_food_type(k.food_type) or k.food_type.strip()) if k.food_type else ""
        if not food:
            continue
        raw = (k.origin_country or "").strip()
        origin = None
        if raw and raw.replace(" ", "") not in NO_ORIGIN:
            origin = known_country(raw)
            if origin is None:
                unknown.append(raw)
                continue
        kw = Keyword(food_type=food, origin_country=origin, group=k.group or None)
        if kw not in out:
            out.append(kw)
    if unknown:
        raise ManualError(unknown_country(unknown))
    return out


def unknown_country(names: list[str]) -> str:
    """화면이 이 글에서 나라 이름을 찾아 그 칸을 빨갛게 표시한다
    (UNKNOWN_PREFIX 뒤, 첫 "." 앞까지를 쉼표로 나눔)."""
    listed = ", ".join(dict.fromkeys(names))
    return f"{UNKNOWN_PREFIX}{listed}. 나라 이름을 확인해 주세요 (비우면 전 국가)."


def _in(k: Keyword, ks: list[Keyword]) -> bool:
    return any(same_keyword(k, x) for x in ks)


def _base_rows(rows: list[ManualCustomer], base_id: str) -> list[ManualCustomer]:
    return [r for r in rows if r.base_id == base_id]


def _keep_first(base_id: str, patch: dict[str, Any], display_name: str) -> None:
    """계약 고객사에 덧붙인 등록 하나에 patch를 둔다 (없으면 만든다).

    같은 고객사에 덧붙인 다른 등록의 키워드·제외는 patch에 이미 들어 있으므로 비운다
    (제조사만 남기고, 제조사도 없으면 등록을 지운다)."""
    rows = _read()
    mine = _base_rows(rows, base_id)
    if not mine:
        add(ManualInput(display_name=display_name, base_id=base_id, **patch))
        return
    first, others = mine[0], mine[1:]
    if others:
        empty = {"products": "", "food_types": [], "words": [], "origins": [], "excluded": ""}
        drop = {r.customer_id for r in others if not r.makers}
        _write(
            [
                r.model_copy(update=empty) if r in others else r
                for r in rows
                if r.customer_id not in drop
            ]
        )
    body = ManualInput(**first.model_dump(exclude={"customer_id"}))
    update(first.customer_id, body.model_copy(update=patch))


def set_keywords(customer_id: str, keywords: list[Keyword], display_name: str) -> None:
    """[키워드 보기] → [수정]: 고객사 키워드·원산지 표를 저장한다 (12-09 사용자 요청).

    표는 등록으로 바꿔 저장한다 → 등록/수정 탭에도 같은 내용이 보인다 (쌍방향).
    - 화면에서 등록한 고객사: 그 등록의 키워드 글·원산지 칸을 표대로 바꾼다.
    - 계약 고객사(드라이브·샘플): 원본과 비교해 원본에 없는 줄 = 추가(등록 글),
      표에서 지운 원본 줄 = 제외. 원본 줄의 원산지를 바꾸면 원본 줄 제외 + 바뀐 줄 추가.
      드라이브 원본 파일은 고치지 않는다.
    """
    table = clean_keywords(keywords)
    if not table:
        raise ManualError(
            "키워드를 한 줄 이상 남겨 주세요. 원본으로 돌리려면 [원본으로 되돌리기]를 누르세요."
        )
    orig = _originals(customer_id)
    if orig is None:  # 화면에서 등록한 고객사
        text, origins = table_text(table)
        for r in _read():
            if r.customer_id == customer_id:
                body = ManualInput(**r.model_dump(exclude={"customer_id"}))
                patch = {"products": text, "food_types": [], "words": [], "origins": origins}
                update(customer_id, body.model_copy(update=patch))
                return
        raise KeyError(customer_id)
    added = [k for k in table if not _in(k, orig)]
    text, origins = table_text(added)
    patch = {
        "products": text,
        "food_types": [],
        "words": [],
        "origins": origins,
        "excluded": lines_text([o for o in orig if not _in(o, table)]),
        "seen_base": orig,
    }
    _keep_first(customer_id, patch, display_name)


def ack_base(customer_id: str, exclude: list[Keyword], display_name: str) -> None:
    """ "원본에 새 키워드" 알림 [확인]·[제외하기]: 지금 원본을 본 것으로 기록한다.
    exclude에 든 새 키워드는 제외 칸에 더한다."""
    orig = _originals(customer_id)
    if orig is None:
        raise KeyError(customer_id)
    rows = _base_rows(_read(), customer_id)
    old = [k for r in rows for k in excluded_of(r)]
    adds = [k for k in exclude if _in(k, orig) and not _in(k, old)]
    patch: dict[str, Any] = {"seen_base": orig}
    if rows:
        r = rows[0]
        patch["excluded"] = "\n".join(x for x in (r.excluded, lines_text(adds)) if x)
        body = ManualInput(**r.model_dump(exclude={"customer_id"}))
        update(r.customer_id, body.model_copy(update=patch))
    else:
        patch["excluded"] = lines_text(adds)
        add(ManualInput(display_name=display_name, base_id=customer_id, **patch))


def reset_base(customer_id: str) -> None:
    """[원본으로 되돌리기]: 계약 고객사에 덧붙인 키워드 추가·제외를 모두 지운다.
    해외 제조사만 든 등록은 제조사를 남긴다. 원본 확인 기록은 지금 원본으로 둔다."""
    orig = _originals(customer_id)
    if orig is None:
        raise KeyError(customer_id)
    rows = _read()
    empty = {"products": "", "food_types": [], "words": [], "origins": [], "excluded": ""}
    out = []
    for r in rows:
        if r.base_id != customer_id:
            out.append(r)
        elif r.makers:
            out.append(r.model_copy(update={**empty, "seen_base": orig}))
    _write(out)
