"""exe 만들기 (GitHub Actions의 Windows에서 실행). 기존 코드는 읽기만 한다.

python exe_build/build.py → exe_build/dist/주간보고서/ (이 폴더째로 전달)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

NAME = "주간보고서"
PORT = 8000
PAGES = ["/", "/login/", "/collect/", "/drafts/", "/auto-report/", "/evaluate/", "/connections/"]
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BACKEND = ROOT / "backend"
FRONT = ROOT / "frontend"
OUT = HERE / "dist" / NAME
BLANK_KEYS = {"SUPABASE_URL"}  # 이관본에는 우리 팀 Supabase 주소를 넣지 않는다
FORBIDDEN_DIRS = {"samples", "supabase"}  # 예시 서류·DB 정의는 전달하지 않는다
FORBIDDEN = {".env", ".env.local", "credentials.json", "token.json", "mask_names.json"}


def tracked(folder: str) -> list[Path]:
    """Git에 올라간 파일만. PC에만 있는 고객사 자료·키가 섞이지 않게 한다."""
    r = subprocess.run(["git", "ls-files", "-z", folder], cwd=ROOT, capture_output=True, check=True)
    return [ROOT / p for p in r.stdout.decode("utf-8").split("\0") if p]


def copy_tracked(folder: str, dest: Path) -> None:
    for src in tracked(folder):
        to = dest / src.relative_to(ROOT / folder)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, to)


def build_web() -> None:
    npm = shutil.which("npm")
    env = {**os.environ, "NEXT_PUBLIC_API_BASE": "/api", "NEXT_TELEMETRY_DISABLED": "1"}
    subprocess.run([npm, "ci"], cwd=FRONT, check=True, env=env)
    subprocess.run([npm, "run", "build"], cwd=FRONT, check=True, env=env)


def app_modules() -> list[str]:
    mods = []
    for p in tracked("backend/app"):
        rel = p.relative_to(BACKEND)
        if p.suffix != ".py" or "tests" in rel.parts:
            continue
        parts = rel.with_suffix("").parts
        mods.append(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
    return mods


def build_exe() -> None:
    shutil.rmtree(HERE / "dist", ignore_errors=True)
    stage = HERE / "build" / "stage"
    shutil.rmtree(stage, ignore_errors=True)
    args = ["--name", NAME, "--onedir", "--console", "--noconfirm", "--clean"]
    args += ["--distpath", str(HERE / "dist"), "--workpath", str(HERE / "build" / "work")]
    args += ["--specpath", str(HERE / "build"), "--paths", str(BACKEND)]
    # _internal 안: 화면, 프롬프트·규칙·양식, app 폴더 안의 .py가 아닌 파일
    args += ["--add-data", f"{FRONT / 'out'}{os.pathsep}web"]
    for d in ["prompts"]:
        copy_tracked(f"backend/{d}", stage / d)
        args += ["--add-data", f"{stage / d}{os.pathsep}{d}"]
    for p in tracked("backend/app"):
        if p.suffix not in (".py", "") and "tests" not in p.parts:
            args += ["--add-data", f"{p}{os.pathsep}{p.parent.relative_to(BACKEND)}"]
    for m in app_modules():
        args += ["--hidden-import", m]
    args += ["--collect-submodules", "uvicorn", "--collect-data", "tzdata"]
    subprocess.run([sys.executable, "-m", "PyInstaller", *args, str(HERE / "launcher.py")], check=True)


def clean_env_example() -> str:
    """값 뒤 설명('KEY=   # 설명')을 윗줄로 옮긴다. 그대로 두면 빈 값 대신 설명 글이 값으로 읽힌다."""
    out = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Z0-9_]+)=(.*?)(?:(?:^|\s+)#\s*(.*))?$", line)
        if not m:
            out.append(line)
            continue
        key, value, note = m[1], m[2].strip(), m[3]
        if value.startswith("#"):
            value, note = "", value.lstrip("# ")
        if note:
            out.append(f"# {note}")
        if key in BLANK_KEYS:
            value = ""
        out.append(f"{key}={value}")
    return "\n".join(out) + "\n"


def add_side_files() -> None:
    for folder in ["backend/config", "backend/prompts", "backend/templates"]:  # exe 옆에서 찾는 폴더
        copy_tracked(folder, OUT / folder)
    # 시연용 가상 고객사(A사·B사·C사)는 이관본에서 뺀다. 저장소에는 그대로 둔다
    for p in (OUT / "backend/config/b1/customers").glob("sample_*.json"):
        p.unlink()
    (OUT / "env.example").write_text(clean_env_example(), encoding="utf-8")
    shutil.copy2(HERE / "사용방법.txt", OUT / "사용방법.txt")


def check_no_secrets() -> None:
    bad = [p for p in OUT.rglob("*") if p.name in FORBIDDEN or p.suffix in (".db", ".pem", ".key")]
    bad = [p for p in bad if p.name != "cacert.pem"]
    bad += [p for p in OUT.rglob("*") if p.is_dir() and p.name in FORBIDDEN_DIRS]
    bad += [p for p in OUT.rglob("*.xlsx")]
    if bad:
        raise SystemExit(f"전달 폴더에 있으면 안 되는 파일: {bad}")


def get(path: str, port: int) -> tuple[int, bytes, str]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return r.status, r.read(), r.headers.get("content-type", "")


def customers(token: str, body: dict | None = None) -> list | dict:
    url = f"http://127.0.0.1:{PORT}/api/b1/settings/customers" + ("/manual" if body else "")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=60) as r:
        return json.load(r)


def check_customers(token: str) -> None:
    """가상 고객사가 없고, 화면에서 등록한 고객사만 보이는지."""
    assert customers(token) == [], "가상 고객사가 남아 있음"
    customers(token, {"display_name": "시험상사", "products": "주류(과실주, 위스키)"})
    names = [c["display_name"] for c in customers(token)]
    assert names == ["시험상사"], names
    print("가상 고객사 없음·고객사 직접 등록 OK")


def smoke_test() -> None:
    """복사본을 다른 위치에서 실제로 켜서 첫 실행·로그인·모든 화면이 되는지 본다."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home = Path(tmp) / "한글 폴더" / NAME
        shutil.copytree(OUT, home)
        exe = home / (NAME + (".exe" if sys.platform == "win32" else ""))
        env = {k: v for k, v in os.environ.items() if k in KEEP_ENV}
        env["EXE_NO_BROWSER"] = "1"
        # 1) 첫 실행: .env를 만들고 끝나야 한다
        subprocess.run([str(exe)], env=env, check=True, timeout=120)
        dotenv = home / ".env"
        text = dotenv.read_text(encoding="utf-8")
        assert (home / "env.example").exists(), "env.example 없음"
        assert re.search(r"^AUTH_SECRET_KEY=\S{40,}$", text, re.M), "AUTH_SECRET_KEY 자동 생성 실패"
        text = re.sub(r"^ADMIN_USERNAME=.*$", "ADMIN_USERNAME=smoke", text, flags=re.M)
        text = re.sub(r"^ADMIN_PASSWORD=.*$", "ADMIN_PASSWORD=smoke-test-1234", text, flags=re.M)
        text = re.sub(r"^SUPABASE_URL=.*$", "SUPABASE_URL=", text, flags=re.M)
        dotenv.write_text(text + "\nB1_AUTO_COLLECT=off\n", encoding="utf-8")
        # 2) 켜기 (OpenAI 키 없이도 켜져야 한다)
        proc = subprocess.Popen([str(exe)], env=env)
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise SystemExit("exe가 켜지다가 꺼졌습니다")
                try:
                    get("/api/core/health", PORT)
                    break
                except OSError:
                    time.sleep(1)
            else:
                raise SystemExit("exe가 2분 안에 켜지지 않았습니다")
            for page in PAGES:
                status, body, kind = get(page, PORT)
                assert status == 200 and "text/html" in kind and b"/_next/" in body, page
                print("화면 OK", page)
            js = re.search(rb'/_next/static/[^"]+\.js', get("/", PORT)[1])[0].decode()
            assert "javascript" in get(js, PORT)[2], "js 형식"
            req = urllib.request.Request(
                f"http://127.0.0.1:{PORT}/api/core/auth/login",
                json.dumps({"username": "smoke", "password": "smoke-test-1234"}).encode(),
                {"content-type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                token = json.load(r)["token"]
            print("로그인 OK")
            check_customers(token)
            assert list((home / "data").glob("*.db")), "data 폴더에 DB가 없음"
        finally:
            proc.kill()
            proc.wait()


KEEP_ENV = {
    "PATH", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "USERPROFILE", "APPDATA",
    "LOCALAPPDATA", "COMSPEC", "WINDIR", "HOME", "LANG",
}  # fmt: skip

if __name__ == "__main__":
    build_web()
    build_exe()
    add_side_files()
    check_no_secrets()
    smoke_test()
    print("완료:", OUT)
