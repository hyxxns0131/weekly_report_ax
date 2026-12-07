"""B1-15 보고서용 고객사 등록: 새 칸(분야·식품유형·원산지·제조사·키워드) + 드라이브 저장·대기.

드라이브는 가짜(메모리)로 바꾼다. 고객사는 모두 가상(A사·B사).
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.match import (
    customer_drive,
    customers,
    drive_customers,
    manual_customers,
    service,
)
from app.b1_select.match.manual_customers import ManualInput
from app.core.schema import ExtractedInfo, MatchRule
from app.core.storage import drive
from app.core.storage.drive import DriveError, DriveFile


class FakeDrive:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.can_write = True

    def list_folder(self, folder_id: str, recursive: bool = True) -> list[DriveFile]:
        return [
            DriveFile(id=n, name=n, mime_type="application/json", modified_time="1", path=n)
            for n in self.files
        ]

    def fetch_bytes(self, f: DriveFile) -> bytes:
        return self.files[f.name]

    def upload_file(
        self, folder_id: str, name: str, content: Any, mime: str = "", replace: bool = False
    ) -> DriveFile:
        if not self.can_write:
            raise DriveError("드라이브 올리기 실패(403)")
        self.files[name] = content.encode("utf-8") if isinstance(content, str) else content
        return DriveFile(id=name, name=name, mime_type=mime, modified_time="1", path=name)

    def rows(self) -> list[dict[str, Any]]:
        return list(json.loads(self.files[customer_drive.FILE_NAME])["customers"])


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeDrive:
    d = FakeDrive()
    monkeypatch.setenv(customers.FOLDER_ENV, "folder-x")
    monkeypatch.setattr(manual_customers, "_last_pull", 0.0)
    monkeypatch.setattr(manual_customers, "PULL_SEC", 0)
    for name in ("list_folder", "fetch_bytes", "upload_file"):
        monkeypatch.setattr(drive, name, getattr(d, name))
    return d


def test_new_fields_become_match_data() -> None:
    body = ManualInput(
        display_name="A사",
        domain="additive",
        food_types=["전분", " 전분 "],
        origins=["중국"],
        makers=["Virtual Starch Co."],
        words=["옥수수"],
    )
    c = manual_customers.add(body)
    # 12-07 키워드 칸 하나: 식품유형·키워드 칸 값이 모두 유형 비교와 글자 비교에 같이 쓰인다
    keys = [(k.origin_country, k.food_type) for k in c.keywords]
    assert keys == [("중국", "전분"), ("중국", "옥수수")]
    assert c.makers == ["Virtual Starch Co."] and c.words == ["전분", "옥수수"]
    assert c.domain == "additive" and c.food_types == ["전분"]
    [m] = service.judge(
        ExtractedInfo(item_id="x", food_type_raw="전분", origin_country="중국"), [c]
    )
    assert m.rule == MatchRule.origin_food_type


def test_maker_only_is_enough_but_empty_is_not() -> None:
    assert manual_customers.add(ManualInput(display_name="B사", makers=["Virtual Co."])).makers
    with pytest.raises(manual_customers.ManualError):
        manual_customers.add(ManualInput(display_name="B사"))


def test_no_folder_means_local_only() -> None:
    manual_customers.add(ManualInput(display_name="A사", products="전분"))
    st = manual_customers.status()
    assert st.where == "local" and not st.pending and "이 PC에만" in st.message


def test_saved_to_drive(fake: FakeDrive) -> None:
    manual_customers.add(ManualInput(display_name="A사", products="전분"))
    assert [r["display_name"] for r in fake.rows()] == ["A사"]
    st = manual_customers.status()
    assert st.where == "drive" and not st.pending and st.synced_at


def test_no_permission_keeps_local_then_retries(fake: FakeDrive) -> None:
    fake.can_write = False
    manual_customers.add(ManualInput(display_name="A사", products="전분"))
    st = manual_customers.status()
    assert st.pending and "대기" in st.message
    assert [c.display_name for c in manual_customers.load()] == ["A사"]  # 이 PC 사본은 남음
    fake.can_write = True
    manual_customers.refresh(force=True)
    assert not manual_customers.status().pending
    assert [r["display_name"] for r in fake.rows()] == ["A사"]


def test_drive_is_source_of_truth(fake: FakeDrive) -> None:
    row = {"customer_id": "M007", "display_name": "B사", "products": "냉동새우"}
    fake.files[customer_drive.FILE_NAME] = json.dumps({"customers": [row]}).encode()
    assert [c.customer_id for c in manual_customers.load()] == ["M007"]
    added = manual_customers.add(ManualInput(display_name="A사", products="전분"))
    assert added.customer_id == "M008"


def test_customer_folder_reader_skips_register_file(fake: FakeDrive) -> None:
    fake.files[customer_drive.FILE_NAME] = b'{"customers": []}'
    res = drive_customers.fetch("folder-x")
    assert res.files == 0 and not res.errors


def test_status_and_sync_api(
    client: TestClient, auth_headers: dict[str, str], fake: FakeDrive
) -> None:
    base = "/api/b1/settings/customers/manual"
    body = {"display_name": "A사", "food_types": ["전분"], "domain": "food"}
    assert client.post(base, json=body, headers=auth_headers).status_code == 200
    st = client.get(f"{base}/status", headers=auth_headers).json()
    assert st["where"] == "drive" and st["pending"] is False
    assert client.post(f"{base}/sync", headers=auth_headers).json()["pending"] is False
