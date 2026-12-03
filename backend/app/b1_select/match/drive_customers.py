"""B1-11 구글 드라이브 고객사 폴더(DRIVE_CUSTOMERS_FOLDER_ID) → Customer 목록.

폴더 안에서 읽는 것
- `*.json`: 저장소 샘플(config/b1/customers/sample_*.json)과 같은 모양 1개 = 고객사 1곳.
- 구글 시트·CSV "키워드 표": 1행 = 키워드 1개. 칸 이름은 COLUMNS 별칭(공백 무시).
  같은 고객사 ID(없으면 고객사명)의 행을 모아 고객사 1곳으로 만든다.
- 엑셀(xlsx) 검역 이력: 탭마다 고객사 1곳의 제조사·재질 (match/history.py).
  구글 시트로 된 검역 이력은 core/storage/drive.py가 첫 탭만 CSV로 내보내서 아직 못 읽는다
  (여러 탭을 xlsx로 받는 기능은 KHS에 요청).
- 그 밖의 파일은 건너뛰고 개수만 알린다.

고객사 실명은 드라이브와 이 PC 화면에만 있다. 저장소·Supabase·LLM으로 보내지 않는다(AGENTS.md 0-3).
고객사 ID가 없는 표는 이름의 해시로 가명 ID(H로 시작)를 만든다.
"""

import csv
import hashlib
import io
import json

from pydantic import BaseModel, Field, ValidationError

from app.b1_select.match import customer_drive, history
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.xlsx_reader import read_xlsx
from app.core.storage import drive

TABLE_TYPES = {drive.SHEET, "text/csv"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
VIRTUAL_MARK = "가상"  # 파일 이름에 이 말이 있으면 시연용 가상 고객사 (화면에 "가상" 표시)


def _mark(customers: list[Customer], f: drive.DriveFile) -> list[Customer]:
    if VIRTUAL_MARK in f.name:
        for c in customers:
            c.virtual = True
    return customers


COLUMNS: dict[str, list[str]] = {
    "customer_id": ["고객사ID", "고객사아이디", "가명ID", "ID"],
    "display_name": ["고객사명", "고객사", "화주명", "화주", "회사명"],
    "origin_country": ["원산지", "제조국", "제조국가", "국가"],
    "food_type": ["식품유형", "재질", "식품유형/재질", "품목", "품목명", "품목(재질)"],
    "maker": ["제조사", "제조업소", "해외제조업소", "제조/수출회사"],
    "hs_code": ["HS코드", "HS", "HSCODE"],
}


class DriveCustomers(BaseModel):
    customers: list[Customer] = Field(default_factory=list)
    files: int = 0
    skipped: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)

    def message(self) -> str:
        parts = [f"드라이브 고객사 {len(self.customers)}곳 (파일 {self.files}개)"]
        if self.skipped:
            parts.append(f"읽지 않은 파일 {len(self.skipped)}개")
        parts += self.errors
        return " · ".join(parts)


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _key(name: str) -> str:
    return "".join(name.split()).upper()


def _column_map(header: list[str]) -> dict[str, int]:
    keys = [_key(h) for h in header]
    out: dict[str, int] = {}
    for field, names in COLUMNS.items():
        for n in names:
            if _key(n) in keys:
                out[field] = keys.index(_key(n))
                break
    return out


def pseudo_id(name: str) -> str:
    return "H" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:6].upper()


def from_table(text: str, path: str) -> tuple[list[Customer], str | None]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return [], None
    cols = _column_map(rows[0])
    if "display_name" not in cols and "customer_id" not in cols:
        return [], f"{path}: 고객사ID·고객사명 칸이 없어 건너뜀"

    def cell(row: list[str], field: str) -> str:
        i = cols.get(field)
        return row[i].strip() if i is not None and i < len(row) else ""

    by_id: dict[str, Customer] = {}
    for row in rows[1:]:
        name, cid = cell(row, "display_name"), cell(row, "customer_id")
        if not (name or cid):
            continue
        cid = cid or pseudo_id(name)
        c = by_id.setdefault(cid, Customer(customer_id=cid, display_name=name or cid))
        food, origin = cell(row, "food_type"), cell(row, "origin_country")
        if food:
            kw = Keyword(origin_country=origin or None, food_type=food)
            if kw not in c.keywords:
                c.keywords.append(kw)
        maker, hs = cell(row, "maker"), cell(row, "hs_code")
        if maker and maker not in c.makers:
            c.makers.append(maker)
        if hs and hs not in c.hs_codes:
            c.hs_codes.append(hs)
    return list(by_id.values()), None


def merge(customers: list[Customer]) -> list[Customer]:
    """같은 고객사 ID는 키워드·제조사·HS를 합친다."""
    out: dict[str, Customer] = {}
    for c in customers:
        if c.customer_id not in out:
            out[c.customer_id] = c.model_copy(deep=True)
            continue
        m = out[c.customer_id]
        m.keywords += [k for k in c.keywords if k not in m.keywords]
        m.makers += [x for x in c.makers if x not in m.makers]
        m.hs_codes += [x for x in c.hs_codes if x not in m.hs_codes]
        m.persona = m.persona or c.persona
        m.virtual = m.virtual or c.virtual
    return list(out.values())


def fetch(folder_id: str) -> DriveCustomers:
    """폴더 전체를 읽는다. 파일 내용은 drive.fetch_bytes 캐시(수정 시각 기준)를 쓴다.

    엑셀(xlsx) 검역 이력은 키워드 표·JSON을 다 읽은 뒤에 읽어, 같은 고객사 이름이면
    표에 적힌 가명 ID를 쓴다(match/history.py).
    """
    result = DriveCustomers()
    found: list[Customer] = []
    workbooks: list[drive.DriveFile] = []
    for f in drive.list_folder(folder_id):
        if f.name == customer_drive.FILE_NAME:
            continue  # 보고서용 고객사 등록 파일은 manual_customers가 따로 읽는다
        is_json = f.name.lower().endswith(".json")
        is_table = f.mime_type in TABLE_TYPES or f.name.lower().endswith(".csv")
        if f.mime_type == XLSX or f.name.lower().endswith(".xlsx"):
            workbooks.append(f)
            continue
        if not (is_json or is_table):
            result.skipped.append(f.path)
            continue
        result.files += 1
        text = _decode(drive.fetch_bytes(f))
        if is_json:
            try:
                found += _mark([Customer.model_validate(json.loads(text))], f)
            except (ValueError, ValidationError):
                result.errors.append(f"{f.path}: 고객사 JSON 형식 오류")
            continue
        rows, err = from_table(text, f.path)
        found += _mark(rows, f)
        if err:
            result.errors.append(err)
    ids = {c.display_name: c.customer_id for c in found}
    for f in workbooks:
        result.files += 1
        try:
            found += _mark(history.from_workbook(read_xlsx(drive.fetch_bytes(f)), ids), f)
        except (ValueError, KeyError):
            result.errors.append(f"{f.path}: 엑셀 형식을 읽지 못함")
    result.customers = merge(found)
    return result
