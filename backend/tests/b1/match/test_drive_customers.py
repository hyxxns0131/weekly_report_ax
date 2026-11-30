"""B1-11 드라이브 고객사 읽기. 가짜 드라이브, 가상 고객사(A사·B사)만 쓴다."""

import json

import pytest
from fastapi.testclient import TestClient

from app.b1_select.match import customers, drive_customers
from app.core.gmail_client import GoogleAuthError
from app.core.storage import drive

TABLE = (
    "고객사 ID,고객사명,원산지,식품유형,제조사,HS 코드\n"
    "C101,A사,중국,냉동새우,Ocean Foods Co.,0306.17\n"
    "C101,A사,베트남,냉동새우,,\n"
    "C101,A사,,폴리프로필렌,,\n"
    ",B사,영국,위스키,,\n"
)
JSON_C = {"customer_id": "C101", "display_name": "A사", "keywords": [{"food_type": "과자"}]}


def _file(fid: str, name: str, mime: str) -> drive.DriveFile:
    return drive.DriveFile(id=fid, name=name, mime_type=mime, modified_time="1", path=name)


@pytest.fixture
def fake_drive(monkeypatch: pytest.MonkeyPatch) -> None:
    files = {
        "f1": (_file("f1", "키워드", drive.SHEET), TABLE.encode("utf-8")),
        "f2": (_file("f2", "a.json", "application/json"), json.dumps(JSON_C).encode()),
        "f3": (_file("f3", "메모.pdf", "application/pdf"), b""),
    }
    monkeypatch.setattr(drive, "list_folder", lambda fid: [f for f, _ in files.values()])
    monkeypatch.setattr(drive, "fetch_bytes", lambda f: files[f.id][1])
    monkeypatch.setenv(customers.FOLDER_ENV, "folder-x")
    customers.clear_cache()


def test_table_and_json_merge(fake_drive: None) -> None:
    got = {c.display_name: c for c in customers.load_customers()}
    a = got["A사"]
    assert a.customer_id == "C101"
    assert [(k.origin_country, k.food_type) for k in a.keywords] == [
        ("중국", "냉동새우"),
        ("베트남", "냉동새우"),
        (None, "폴리프로필렌"),  # 원산지 없는 키워드(용기 재질 등)
        (None, "과자"),  # JSON 파일과 합침
    ]
    assert a.makers == ["Ocean Foods Co."] and a.hs_codes == ["0306.17"]
    assert got["B사"].customer_id.startswith("H")  # ID 없는 행은 가명 ID
    st = customers.status()
    assert st.source == "drive" and st.count == 2 and "읽지 않은 파일 1개" in st.message


def test_drive_failure_gives_empty_not_samples(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_token(fid: str) -> list[drive.DriveFile]:
        raise GoogleAuthError("토큰 없음")

    monkeypatch.setattr(drive, "list_folder", no_token)
    monkeypatch.setenv(customers.FOLDER_ENV, "folder-y")
    customers.clear_cache()
    assert customers.load_customers() == []
    assert "드라이브 고객사 읽기 실패" in customers.status().message


def test_table_without_name_columns_is_reported() -> None:
    rows, err = drive_customers.from_table("원산지,식품유형\n중국,새우\n", "x.csv")
    assert rows == [] and err and "건너뜀" in err


def test_sample_source_and_endpoint(client: TestClient, auth_headers: dict[str, str]) -> None:
    res = client.get("/api/b1/settings/customers/source", headers=auth_headers).json()
    assert res["source"] == "sample" and res["count"] == 3
