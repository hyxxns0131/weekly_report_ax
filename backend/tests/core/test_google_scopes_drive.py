"""구글 권한 범위·드라이브 올리기·설정 칸 (C-04·C-05, KHW B2-05·08 요청).

가짜 값만 쓴다. 구글 서버는 부르지 않는다.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from app.core import gmail_client
from app.core.config import get_settings
from app.core.storage import drive


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_login_scopes_include_gmail_compose_and_full_drive() -> None:
    """12/12 LSH 요청: drive.file → drive 전체 (다른 계정이 만든 고객사 등록 파일 저장 403)."""
    assert gmail_client.DRIVE_READ in gmail_client.SCOPES
    assert gmail_client.GMAIL_COMPOSE in gmail_client.SCOPES
    assert gmail_client.DRIVE in gmail_client.SCOPES
    assert gmail_client.DRIVE_FILE not in gmail_client.SCOPES
    assert not any("gmail.readonly" in s for s in gmail_client.SCOPES)  # 수신 기능 삭제 (#72)


def _token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scopes: list[str]) -> None:
    token = tmp_path / "token.json"
    token.write_text(
        json.dumps(
            {
                "token": "fake-access",
                "refresh_token": "fake-refresh",
                "client_id": "fake-id",
                "client_secret": "fake-secret",
                "token_uri": gmail_client.TOKEN_URI,
                "scopes": scopes,
                "expiry": "2999-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GOOGLE_TOKEN_FILE", str(token))


def test_old_read_only_token_still_reads_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _token(tmp_path, monkeypatch, [gmail_client.DRIVE_READ])
    creds = gmail_client.get_credentials()
    assert creds.valid


def test_old_token_without_gmail_says_login_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _token(tmp_path, monkeypatch, [gmail_client.DRIVE_READ])
    with pytest.raises(gmail_client.GoogleAuthError) as e:
        gmail_client.get_credentials([gmail_client.GMAIL_COMPOSE])
    assert "gmail.compose" in str(e.value)
    assert "fake-secret" not in str(e.value)


def test_new_token_has_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _token(tmp_path, monkeypatch, gmail_client.SCOPES)
    assert gmail_client.get_credentials([gmail_client.GMAIL_COMPOSE]).valid
    assert gmail_client.get_credentials([gmail_client.DRIVE_READ, gmail_client.DRIVE]).valid


def test_config_reads_report_folder_sender_staff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRIVE_REPORTS_FOLDER_ID", "fake-folder  # 보관 폴더")
    monkeypatch.setenv("GMAIL_SENDER", " sender@example.com ")
    monkeypatch.setenv("GMAIL_STAFF_TO", "a@example.com,b@example.com")
    s = get_settings()
    assert s.drive_reports_folder_id == "fake-folder"
    assert s.gmail_sender == "sender@example.com"
    assert s.gmail_staff_to == "a@example.com,b@example.com"


class _Call:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result

    def execute(self, **kw: Any) -> dict[str, Any]:
        assert kw.get("num_retries") == drive.RETRIES  # 일시 오류는 저절로 다시 시도
        return self.result


class _Files:
    """드라이브 files() 가짜. 만든 것·바꾼 것을 기록한다."""

    def __init__(self, existing: list[dict[str, Any]]) -> None:
        self.existing = existing
        self.created: list[dict[str, Any]] = []
        self.updated: list[str] = []
        self.restrictions: list[tuple[str, bool]] = []  # (파일 ID, 잠금 여부) 순서대로

    def list(self, **kw: Any) -> _Call:
        q = kw["q"]
        hits = [f for f in self.existing if f"name = '{f['name']}'" in q]
        return _Call({"files": hits[:1]})

    def create(self, body: dict[str, Any], **kw: Any) -> _Call:
        self.created.append(body)
        return _Call(
            {
                "id": f"new{len(self.created)}",
                "name": body["name"],
                "mimeType": body.get("mimeType", "text/plain"),
                "modifiedTime": "2026-11-27T00:00:00Z",
            }
        )

    def update(self, fileId: str, **kw: Any) -> _Call:  # noqa: N803 (구글 API 인자 이름)
        rules = (kw.get("body") or {}).get("contentRestrictions")
        if rules:
            self.restrictions.append((fileId, rules[0]["readOnly"]))
            return _Call({})
        self.updated.append(fileId)
        return _Call(
            {"id": fileId, "name": "보고서.md", "mimeType": "text/plain", "modifiedTime": "t"}
        )


class _Svc:
    def __init__(self, files: _Files) -> None:
        self._files = files

    def files(self) -> _Files:
        return self._files


def _fake(monkeypatch: pytest.MonkeyPatch, existing: list[dict[str, Any]]) -> _Files:
    files = _Files(existing)
    seen: list[bool] = []

    def fake_service(write: bool = False) -> _Svc:
        seen.append(write)
        assert write is True  # 올리기는 쓰기 권한으로
        return _Svc(files)

    monkeypatch.setattr(drive, "_service", fake_service)
    return files


def test_ensure_week_folder_creates_once(monkeypatch: pytest.MonkeyPatch) -> None:
    files = _fake(monkeypatch, [])
    fid = drive.ensure_folder("parent", "2026년 11월 4주차")
    assert fid == "new1"
    assert files.created[0]["mimeType"] == drive.FOLDER
    assert files.created[0]["parents"] == ["parent"]

    files2 = _fake(monkeypatch, [{"id": "old", "name": "2026년 11월 4주차"}])
    assert drive.ensure_folder("parent", "2026년 11월 4주차") == "old"
    assert files2.created == []


def test_upload_new_and_replace(monkeypatch: pytest.MonkeyPatch) -> None:
    files = _fake(monkeypatch, [])
    f = drive.upload_file("folder", "보고서.md", "A사 가상 본문", mime_type="text/markdown")
    assert f.id == "new1" and f.name == "보고서.md"
    assert files.created[0]["parents"] == ["folder"]

    files2 = _fake(monkeypatch, [{"id": "f9", "name": "보고서.md"}])
    f2 = drive.upload_file("folder", "보고서.md", b"bytes", replace=True)
    assert f2.id == "f9" and files2.updated == ["f9"] and files2.created == []


def test_upload_without_folder_says_why() -> None:
    with pytest.raises(drive.DriveError) as e:
        drive.upload_file("", "x.md", "본문")
    assert "DRIVE_REPORTS_FOLDER_ID" in str(e.value)


def test_refresh_keeps_all_granted_scopes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Gmail 권한만 요청해 갱신해도 token.json의 드라이브 권한이 남는다 (KHW 11/30 요청)."""
    _token(tmp_path, monkeypatch, gmail_client.SCOPES)
    token = tmp_path / "token.json"
    info = json.loads(token.read_text(encoding="utf-8"))
    info["expiry"] = "2000-01-01T00:00:00Z"  # 만료된 토큰
    token.write_text(json.dumps(info), encoding="utf-8")

    def fake_refresh(self: Any, request: Any) -> None:
        self.token = "fake-new-access"
        self.expiry = None

    monkeypatch.setattr(gmail_client.Credentials, "refresh", fake_refresh)
    creds = gmail_client.get_credentials([gmail_client.GMAIL_COMPOSE])
    assert creds.token == "fake-new-access"
    saved = json.loads(token.read_text(encoding="utf-8"))
    assert saved["scopes"] == gmail_client.SCOPES
    assert saved["token"] == "fake-new-access"
    # 그 뒤 드라이브 권한으로 불러도 된다
    assert gmail_client.get_credentials([gmail_client.DRIVE_READ, gmail_client.DRIVE]).valid


def test_refresh_requests_all_granted_scopes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """드라이브 권한만 요청해 갱신해도 새 토큰은 파일의 권한 전체로 받는다 (KHW 12/2, Gmail 403)."""
    _token(tmp_path, monkeypatch, gmail_client.SCOPES)
    token = tmp_path / "token.json"
    info = json.loads(token.read_text(encoding="utf-8"))
    info["expiry"] = "2000-01-01T00:00:00Z"
    token.write_text(json.dumps(info), encoding="utf-8")
    asked: list[list[str]] = []

    def fake_refresh(self: Any, request: Any) -> None:
        asked.append(list(self.scopes or []))
        self.token = "fake-new-access"
        self.expiry = None

    monkeypatch.setattr(gmail_client.Credentials, "refresh", fake_refresh)
    gmail_client.get_credentials([gmail_client.DRIVE_READ])
    assert asked == [gmail_client.SCOPES]


def test_upload_lock_sets_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """lock을 주면 새 파일에 잠금(읽기 전용)을 걸고, 바꿀 때는 풀고 → 올리고 → 다시 건다."""
    files = _fake(monkeypatch, [])
    drive.upload_file(
        "folder", "요약", "<p>가상</p>", "text/html", as_doc=True, lock="고치지 마세요"
    )
    assert files.created[0]["mimeType"] == drive.DOC
    assert files.restrictions == [("new1", True)]

    files2 = _fake(monkeypatch, [{"id": "d7", "name": "요약"}])
    drive.upload_file(
        "folder", "요약", "<p>새</p>", "text/html", replace=True, lock="고치지 마세요"
    )
    assert files2.restrictions == [("d7", False), ("d7", True)] and files2.updated == ["d7"]


def test_upload_without_lock_leaves_file_open(monkeypatch: pytest.MonkeyPatch) -> None:
    files = _fake(monkeypatch, [{"id": "f9", "name": "보고서.md"}])
    drive.upload_file("folder", "보고서.md", b"bytes", replace=True)
    assert files.restrictions == []


def test_locked_replace_retries_when_unlock_is_slow(monkeypatch: pytest.MonkeyPatch) -> None:
    """잠금을 푼 직후 드라이브가 늦게 반영해 403이 나면 잠깐 뒤 다시 올린다."""
    import httplib2
    from googleapiclient.errors import HttpError

    files = _fake(monkeypatch, [{"id": "d7", "name": "요약"}])
    monkeypatch.setattr(drive, "LOCK_WAIT_SEC", (0.0, 0.0, 0.0))
    real_update = files.update
    fails = [1]

    def slow_update(fileId: str, **kw: Any) -> _Call:  # noqa: N803 (구글 API 인자 이름)
        if "media_body" in kw and fails:
            fails.pop()
            raise HttpError(httplib2.Response({"status": 403}), b"insufficientFilePermissions")
        return real_update(fileId, **kw)

    monkeypatch.setattr(files, "update", slow_update)
    drive.upload_file(
        "folder", "요약", "<p>새</p>", "text/html", replace=True, lock="고치지 마세요"
    )
    assert files.updated == ["d7"]
    assert files.restrictions == [("d7", False), ("d7", True)]


def test_replace_without_lock_does_not_retry_403(monkeypatch: pytest.MonkeyPatch) -> None:
    import httplib2
    from googleapiclient.errors import HttpError

    files = _fake(monkeypatch, [{"id": "f9", "name": "보고서.md"}])

    def denied(fileId: str, **kw: Any) -> _Call:  # noqa: N803 (구글 API 인자 이름)
        raise HttpError(httplib2.Response({"status": 403}), b"denied")

    monkeypatch.setattr(files, "update", denied)
    with pytest.raises(drive.DriveError, match="403"):
        drive.upload_file("folder", "보고서.md", b"bytes", replace=True)


def test_locked_replace_relocks_when_upload_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """다시 저장이 끝내 실패해도 옛 문서를 잠긴 채로 둔다 (#151 리뷰)."""
    import httplib2
    from googleapiclient.errors import HttpError

    files = _fake(monkeypatch, [{"id": "d7", "name": "요약"}])
    monkeypatch.setattr(drive, "LOCK_WAIT_SEC", (0.0,))
    real_update = files.update

    def broken(fileId: str, **kw: Any) -> _Call:  # noqa: N803 (구글 API 인자 이름)
        if "media_body" in kw:
            raise HttpError(httplib2.Response({"status": 403}), b"denied")
        return real_update(fileId, **kw)

    monkeypatch.setattr(files, "update", broken)
    with pytest.raises(drive.DriveError, match="403"):
        drive.upload_file("folder", "요약", "<p>새</p>", "text/html", replace=True, lock="잠금")
    assert files.restrictions == [("d7", False), ("d7", True)]


# ── 12/12 drive 전체 권한: 다시 로그인 전 옛 토큰·403 이유별 안내 ─────────────


def _http_error(status: int, reason: str | None) -> Exception:
    import httplib2
    from googleapiclient.errors import HttpError

    body = {"error": {"code": status, "errors": [{"reason": reason}] if reason else []}}
    return HttpError(httplib2.Response({"status": status}), json.dumps(body).encode())


def test_full_drive_covers_read_and_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """동의 화면에서 drive.readonly 칸을 꺼도 drive 전체가 있으면 읽기·저장 모두 된다."""
    _token(tmp_path, monkeypatch, [gmail_client.DRIVE, gmail_client.GMAIL_COMPOSE])
    assert gmail_client.get_credentials().valid  # 읽기(DRIVE_READ)
    assert gmail_client.get_credentials([gmail_client.DRIVE_READ, gmail_client.DRIVE_FILE]).valid
    assert gmail_client.drive_write_scope() == gmail_client.DRIVE
    # 거꾸로는 아니다: drive.file만으로 drive 전체가 생기지 않는다
    assert not gmail_client.has_scopes([gmail_client.DRIVE_FILE], [gmail_client.DRIVE])


def test_old_drive_file_token_still_uploads_own_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """다시 로그인 전 옛 토큰(drive.file): 막지 않고 drive.file로 올린다(새 파일·자기 파일은 됨)."""
    old = [gmail_client.DRIVE_READ, gmail_client.DRIVE_FILE, gmail_client.GMAIL_COMPOSE]
    _token(tmp_path, monkeypatch, old)
    assert gmail_client.drive_write_scope() == gmail_client.DRIVE_FILE
    assert gmail_client.get_credentials([gmail_client.DRIVE_READ, gmail_client.DRIVE_FILE]).valid


def test_no_or_broken_token_asks_full_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_TOKEN_FILE", str(tmp_path / "none.json"))
    assert gmail_client.token_scopes() is None
    assert gmail_client.drive_write_scope() == gmail_client.DRIVE
    (tmp_path / "none.json").write_text("{깨진", encoding="utf-8")
    assert gmail_client.token_scopes() is None


def test_other_accounts_file_with_old_token_says_login_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LSH 12/12 증상: 남이 만든 등록 파일 + drive.file → 403(appNotAuthorizedToFile) → 재로그인."""
    _token(tmp_path, monkeypatch, [gmail_client.DRIVE_READ, gmail_client.DRIVE_FILE])
    files = _fake(monkeypatch, [{"id": "c1", "name": "등록.json"}])

    def denied(fileId: str, **kw: Any) -> _Call:  # noqa: N803 (구글 API 인자 이름)
        raise _http_error(403, "appNotAuthorizedToFile")

    monkeypatch.setattr(files, "update", denied)
    with pytest.raises(drive.DriveError) as e:
        drive.upload_file("folder", "등록.json", "{}", "application/json", replace=True)
    assert "403" in str(e.value) and "다시 로그인" in str(e.value)
    assert files.created == []  # 같은 이름 파일을 새로 만들어 둘로 갈라지지 않는다


def test_viewer_share_with_full_drive_says_share_as_editor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """drive 전체가 있어도 폴더가 '뷰어'로만 공유되면 403 → 편집자 공유 안내(다시 로그인 아님)."""
    _token(tmp_path, monkeypatch, gmail_client.SCOPES)
    files = _fake(monkeypatch, [{"id": "c1", "name": "등록.json"}])

    def denied(fileId: str, **kw: Any) -> _Call:  # noqa: N803 (구글 API 인자 이름)
        raise _http_error(403, "insufficientFilePermissions")

    monkeypatch.setattr(files, "update", denied)
    with pytest.raises(drive.DriveError) as e:
        drive.upload_file("folder", "등록.json", "{}", "application/json", replace=True)
    assert "편집자" in str(e.value) and "다시 로그인" not in str(e.value)


@pytest.mark.parametrize(
    ("status", "reason", "words"),
    [
        (401, None, "로그인이 풀렸"),
        (403, "insufficientPermissions", "다시 로그인"),
        (403, "ACCESS_TOKEN_SCOPE_INSUFFICIENT", "다시 로그인"),
        (403, "userRateLimitExceeded", "1~2분 뒤"),
        (429, None, "1~2분 뒤"),
        (403, "storageQuotaExceeded", "저장 공간"),
        (403, "domainPolicy", "회사 구글 관리자"),
        (404, "notFound", "폴더 ID"),
        (503, None, "잠시 뒤"),
    ],
)
def test_explain_each_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int, reason: str | None, words: str
) -> None:
    _token(tmp_path, monkeypatch, gmail_client.SCOPES)
    assert words in drive.explain(_http_error(status, reason))


def test_explain_unreadable_body_does_not_break(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httplib2
    from googleapiclient.errors import HttpError

    _token(tmp_path, monkeypatch, gmail_client.SCOPES)
    e = HttpError(httplib2.Response({"status": 403}), b"<html>not json</html>")
    assert drive.error_reasons(e) == set()
    assert "편집자" in drive.explain(e)
    # 읽기 실패는 '공유돼 있는지'로 안내 (읽기는 뷰어로 충분)
    assert "공유돼 있는지" in drive.explain(e, write=False)


def test_find_picks_newest_of_same_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """같은 이름 파일이 여럿이면 가장 최근 것을 고친다(읽기 list_folder와 같은 순서)."""
    files = _fake(monkeypatch, [{"id": "c1", "name": "등록.json"}])
    seen: list[dict[str, Any]] = []
    real_list = files.list

    def spy(**kw: Any) -> _Call:
        seen.append(kw)
        return real_list(**kw)

    monkeypatch.setattr(files, "list", spy)
    drive.upload_file("folder", "등록.json", "{}", "application/json", replace=True)
    assert seen[0]["orderBy"] == "modifiedTime desc"
