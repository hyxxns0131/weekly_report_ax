"""B1-15 출처·고객사 키워드 설정 엔드포인트."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.b1_select.match import customer_sync, manual_customers
from app.b1_select.match.customers import Customer, CustomerSource, Keyword
from app.b1_select.match.customers import status as customer_status
from app.b1_select.match.manual_customers import ManualError, ManualInput, StoreStatus
from app.b1_select.settings import customers, sources

router = APIRouter(prefix="/settings")


@router.get("/sources", response_model=list[sources.SourceSetting])
def get_sources() -> list[sources.SourceSetting]:
    return sources.load()


@router.put("/sources", response_model=list[sources.SourceSetting])
def put_sources(body: list[sources.SourceSetting]) -> list[sources.SourceSetting]:
    return sources.save(body)


@router.get("/customers", response_model=list[Customer])
def get_customers() -> list[Customer]:
    customer_sync.check()  # 화주 목록이 바뀌었으면 열린 주를 다시 판단 (12-12 KHS)
    return customers.load()


@router.get("/customers/source", response_model=CustomerSource)
def get_customer_source() -> CustomerSource:
    """고객사를 어디서 읽었는지(드라이브·샘플)와 개수·실패 이유."""
    return customer_status()


@router.get("/customers/manual", response_model=list[Customer])
def get_manual_customers() -> list[Customer]:
    """화면에서 입력한 화주·품목 (계약 고객사에 덧붙인 것도 따로 보인다)."""
    return manual_customers.load()


@router.get("/customers/manual/status", response_model=StoreStatus)
def get_manual_status() -> StoreStatus:
    """보고서용 고객사 등록이 드라이브에 저장됐는지(대기 중인지)."""
    return manual_customers.status()


class ReloadResult(StoreStatus):
    rejudged_runs: int = 0  # 화주 목록이 바뀌어 다시 판단한 열린 주 수


@router.post("/customers/reload", response_model=ReloadResult)
def reload_customers() -> ReloadResult:
    """[드라이브에서 다시 받기] (12-12 KHS 요청 3): 5분 기다리지 않고 바로 받는다.

    계약 고객사(드라이브)·보고서용 고객사 등록을 다시 받고(못 올린 변경이 있으면 합쳐 올림),
    화주 목록이 바뀌었으면 열린 주의 고객사 판단을 다시 한다.
    """
    from app.b1_select.match import drive_status
    from app.b1_select.match.customers import clear_cache

    clear_cache()
    drive_status.clear()
    manual_customers.refresh(force=True)
    n = customer_sync.check()
    return ReloadResult(**manual_customers.status().model_dump(), rejudged_runs=n)


@router.post("/customers/manual/sync", response_model=StoreStatus)
def sync_manual_customers() -> StoreStatus:
    """[다시 올리기]: 대기 중이면 드라이브에 올리고, 아니면 드라이브에서 다시 읽는다."""
    manual_customers.refresh(force=True)
    return manual_customers.status()


@router.post("/customers/manual/words", response_model=Customer)
def add_customer_words(body: ManualInput) -> Customer:
    """[키워드 추가] 팝업: 고객사에 키워드를 더한다 (그 고객사 등록이 없으면 새로 만든다)."""
    try:
        return manual_customers.add_words(body)
    except ManualError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/customers/manual", response_model=Customer)
def add_manual_customer(body: ManualInput) -> Customer:
    """보고서용 고객사 등록 (드라이브 고객사 폴더 + 이 PC 사본)."""
    try:
        return manual_customers.add(body)
    except ManualError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.put("/customers/manual/{customer_id}", response_model=Customer)
def update_manual_customer(customer_id: str, body: ManualInput) -> Customer:
    try:
        return manual_customers.update(customer_id, body)
    except ManualError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except KeyError as e:
        raise HTTPException(status_code=404, detail="입력한 화주를 찾을 수 없습니다.") from e


class KeywordTable(BaseModel):
    keywords: list[Keyword]


def _customer(customer_id: str) -> Customer:
    found = next((c for c in customers.load() if c.customer_id == customer_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail="고객사를 찾을 수 없습니다.")
    return found


def _after(job: Callable[[], None], customer_id: str) -> Customer:
    try:
        job()
    except ManualError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except KeyError as e:
        raise HTTPException(status_code=400, detail="계약 고객사가 아닙니다.") from e
    return _customer(customer_id)


@router.put("/customers/{customer_id}/keywords", response_model=Customer)
def put_customer_keywords(customer_id: str, body: KeywordTable) -> Customer:
    """전체 키워드 탭 [수정] (12-09): 고객사 키워드·원산지 표를 저장한다.
    보고서용 고객사 등록으로 저장한다 → 등록/수정 탭과 같은 내용 (쌍방향).
    계약 고객사는 원본에 대한 추가·제외만 기록하고 드라이브 원본은 그대로 둔다."""
    name = _customer(customer_id).display_name
    return _after(
        lambda: manual_customers.set_keywords(customer_id, body.keywords, name), customer_id
    )


@router.post("/customers/{customer_id}/keywords/ack", response_model=Customer)
def ack_base_keywords(customer_id: str, body: KeywordTable) -> Customer:
    """ "원본에 새 키워드" 알림 (12-09): [확인]은 빈 목록, [제외하기]는 뺄 새 키워드."""
    name = _customer(customer_id).display_name
    return _after(lambda: manual_customers.ack_base(customer_id, body.keywords, name), customer_id)


@router.delete("/customers/{customer_id}/keywords", response_model=Customer)
def reset_customer_keywords(customer_id: str) -> Customer:
    """[원본으로 되돌리기] (12-09): 계약 고객사의 키워드 추가·제외를 모두 지운다."""
    _customer(customer_id)
    return _after(lambda: manual_customers.reset_base(customer_id), customer_id)


@router.delete("/customers/manual/{customer_id}", status_code=204)
def delete_manual_customer(customer_id: str) -> None:
    try:
        manual_customers.delete(customer_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail="입력한 화주를 찾을 수 없습니다.") from e
