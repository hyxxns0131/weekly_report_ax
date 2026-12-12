"""PC끼리 작업 공유 상태·바로 맞추기 (core/sync, 12/12 HS)."""

from fastapi import APIRouter

from app.core.sync import engine

router = APIRouter(tags=["core: sync"])


@router.get("/sync", response_model=engine.SyncStatus)
def sync_status() -> engine.SyncStatus:
    """공유 켜짐 여부, 마지막으로 맞춘 시각, 다른 PC 값을 받은 횟수(version)."""
    return engine.status()


@router.post("/sync", response_model=engine.SyncStatus)
def sync_now() -> engine.SyncStatus:
    """기다리지 않고 지금 한 번 맞춘다."""
    return engine.run_once()
