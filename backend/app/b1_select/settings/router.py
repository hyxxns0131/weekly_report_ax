"""B1-15 출처·고객사 키워드 설정 엔드포인트."""

from fastapi import APIRouter, HTTPException

from app.b1_select.match import manual_customers
from app.b1_select.match.customers import Customer, CustomerSource
from app.b1_select.match.customers import status as customer_status
from app.b1_select.match.manual_customers import ManualError, ManualInput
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
    return customers.load()


@router.get("/customers/source", response_model=CustomerSource)
def get_customer_source() -> CustomerSource:
    """고객사를 어디서 읽었는지(드라이브·샘플)와 개수·실패 이유."""
    return customer_status()


@router.get("/customers/manual", response_model=list[Customer])
def get_manual_customers() -> list[Customer]:
    """화면에서 입력한 화주·품목 (계약 고객사에 덧붙인 것도 따로 보인다)."""
    return manual_customers.load()


@router.post("/customers/manual", response_model=Customer)
def add_manual_customer(body: ManualInput) -> Customer:
    """화주 + 품목 입력 (data/ 로컬 파일에만 저장)."""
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


@router.delete("/customers/manual/{customer_id}", status_code=204)
def delete_manual_customer(customer_id: str) -> None:
    try:
        manual_customers.delete(customer_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail="입력한 화주를 찾을 수 없습니다.") from e
