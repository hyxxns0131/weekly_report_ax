"""B1-11 검역 이력(엑셀) → 용기 고객사 제조사·재질. 가상 고객사(A사)·가상 제조사만 쓴다."""

import io
import zipfile

import pytest

from app.b1_select.match import customers, history
from app.b1_select.match.service import judge
from app.b1_select.match.xlsx_reader import read_xlsx
from app.core.schema import Confidence, ExtractedInfo, MatchRule
from app.core.storage import drive


def make_xlsx(sheets: dict[str, list[list[str]]]) -> bytes:
    """테스트용 최소 xlsx (인라인 문자열)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        book = "".join(
            f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, 1)
        )
        z.writestr("xl/workbook.xml", f"<workbook><sheets>{book}</sheets></workbook>")
        rels = "".join(
            f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        z.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{rels}</Relationships>")
        for i, rows in enumerate(sheets.values(), 1):
            body = ""
            for r, row in enumerate(rows, 1):
                cells = "".join(
                    f'<c r="{chr(65 + c)}{r}" t="inlineStr"><is><t>{v}</t></is></c>'
                    for c, v in enumerate(row)
                )
                body += f"<row>{cells}</row>"
            z.writestr(
                f"xl/worksheets/sheet{i}.xml",
                f"<worksheet><sheetData>{body}</sheetData></worksheet>",
            )
    return buf.getvalue()


BOOK = {
    "A사": [
        ["시트 행", "제조사", "재질 (자동 변환)", "실적 재질 구분 (깊이·용량·용도)"],
        [
            "3",
            "Virtual Kitchen Co., Ltd. (CN000000001)",
            "고무제, 금속제(불소수지도장), PP",
            "깊이 2.5cm 이상",
        ],
        [
            "4",
            "Virtual Kitchen Co., Ltd. (CN000000001)",
            "스테인레스, 신고서 실적번호 수정 필요",
            "",
        ],
    ],
    "A사 실적": [
        ["실적접수번호", "제조사(해외제조업소 코드)", "재질 구분", "검체 재질"],
        [
            "1",
            "Virtual Glass Co. (CN000000002)",
            "무착색유리제(가열조리용) [규격 구분: 가열조리용]",
            "금속제(도자기도장)",
        ],
    ],
    "A사_백업_20261106": [["제조사", "재질"], ["Old Co.", "종이제"]],
    "안내": [["설명"], ["이 탭은 안내입니다"]],
}


def test_materials_rules() -> None:
    assert history.materials("금속제(불소수지도장)") == ["금속제", "불소수지"]
    assert history.materials("금속제(불소수지 도장)") == ["금속제", "불소수지"]
    assert history.materials("PP, SS") == ["폴리프로필렌", "스테인레스"]
    assert history.materials("무착색유리제(가열조리용) [규격 구분: 깊이]") == [
        "무착색유리제(가열조리용)"
    ]
    assert history.materials("폴리시클로헥산-1,4-디메틸렌테레프탈레이트") == [
        "폴리시클로헥산-1,4-디메틸렌테레프탈레이트"
    ]
    assert history.materials("ㄴ 녹색 재질은 정밀검사 끝나야") == []
    assert history.maker_name("Virtual Co. (CN000000001)") == "Virtual Co."


def test_workbook_to_customer() -> None:
    [c] = history.from_workbook(read_xlsx(make_xlsx(BOOK)), {"A사": "C201"})
    assert c.customer_id == "C201" and c.display_name == "A사"
    assert c.makers == ["Virtual Kitchen Co., Ltd.", "Virtual Glass Co."]
    mats = [k.food_type for k in c.keywords]
    assert mats == [
        "고무제",
        "금속제",
        "불소수지",
        "폴리프로필렌",
        "스테인레스",
        "무착색유리제(가열조리용)",
        "도자기제",
    ]
    assert "종이제" not in mats  # 백업 탭은 건너뜀
    assert all(k.origin_country is None for k in c.keywords)


def test_container_match_same_and_similar() -> None:
    [c] = history.from_workbook(read_xlsx(make_xlsx(BOOK)), {})
    same = ExtractedInfo(item_id="x", origin_country="중국", food_type_raw="폴리프로필렌")
    [m] = judge(same, [c])
    assert (m.rule, m.confidence) == (MatchRule.origin_food_type, Confidence.high)
    maker = ExtractedInfo(item_id="y", maker="VIRTUAL KITCHEN CO., LTD")
    assert judge(maker, [c])[0].rule == MatchRule.maker
    similar = ExtractedInfo(item_id="z", origin_country="중국", food_type_raw="폴리에틸렌")
    [m2] = judge(similar, [c])  # 폴리프로필렌과 같은 올레핀계
    assert (m2.rule, m2.confidence) == (MatchRule.food_type_parent, Confidence.medium)
    assert "올레핀계" in m2.reason


def test_drive_folder_reads_xlsx(monkeypatch: pytest.MonkeyPatch) -> None:
    table = "고객사 ID,고객사명,원산지,식품유형\nC201,A사,중국,냉동새우\n".encode()
    files = {
        "t": (
            drive.DriveFile(
                id="t",
                name="키워드.csv",
                mime_type="text/csv",
                modified_time="1",
                path="키워드.csv",
            ),
            table,
        ),
        "x": (
            drive.DriveFile(
                id="x",
                name="검역 이력.xlsx",
                mime_type="application/octet-stream",
                modified_time="1",
                path="검역 이력.xlsx",
            ),
            make_xlsx(BOOK),
        ),
    }
    monkeypatch.setattr(drive, "list_folder", lambda fid: [f for f, _ in files.values()])
    monkeypatch.setattr(drive, "fetch_bytes", lambda f: files[f.id][1])
    monkeypatch.setenv(customers.FOLDER_ENV, "folder-h")
    customers.clear_cache()
    [c] = customers.load_customers()  # 표의 C201과 엑셀의 A사가 합쳐짐
    assert c.customer_id == "C201"
    foods = [k.food_type for k in c.keywords]
    assert foods[0] == "냉동새우" and "폴리프로필렌" in foods
