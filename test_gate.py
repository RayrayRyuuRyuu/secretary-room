"""로그인 게이트 + 헤더 스와이프 테스트.

BASE 환경변수로 로컬(http) 또는 라이브(https)를 지정한다. 기본은 로컬 서버.
  로컬:  python3 -m http.server 8765  (secretary-room 폴더에서)
         BASE=http://127.0.0.1:8765/ python3 test_gate.py
  라이브: BASE=https://rayrayryuu...github.io/secretary-room/ python3 test_gate.py --live

--live 는 실제 로그인까지 하지 않고(비밀번호는 저장소에 없다) 게이트·스와이프만 확인한다.
"""
import json, os, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent
BASE = os.environ.get("BASE", "http://127.0.0.1:8765/")
DIARY = "https://rayrayryuu.github.io/learning-diary/"
TAG = "?t=" + str(int(__import__("time").time()))

# 개인정보 낱말 목록은 공개 저장소에 두지 않는다(비공개 파일 경로를 LEAK_WORDS 로 넘긴다).
LEAK_WORDS = os.environ.get("LEAK_WORDS", "")
SENSITIVE = [w for w in (pathlib.Path(LEAK_WORDS).read_text(encoding="utf-8").split() if LEAK_WORDS and pathlib.Path(LEAK_WORDS).exists() else [])]


def check_gate(pg, label, out):
    pg.goto(BASE + TAG, wait_until="load")
    pg.wait_for_timeout(1200)
    info = {}
    info["gate_visible"] = pg.is_visible("#authGate")
    info["app_hidden"] = not pg.is_visible("#appRoot")
    info["title"] = pg.title()
    info["has_email"] = pg.is_visible("#gateEmail")
    info["has_pw"] = pg.is_visible("#gatePw")
    info["has_signup"] = pg.evaluate("() => !!document.querySelector('#authGate [data-signup], #gateSignup, #gateTabUp')")
    # 로그인 전 화면 텍스트(보이는 것)에 민감한 내용이 없어야 한다
    body_text = pg.evaluate("() => document.getElementById('authGate').innerText")
    info["leaks_in_gate"] = [w for w in SENSITIVE if w in body_text]
    # 앱 돔은 비어 있어야 한다(부팅 전)
    info["schedule_rendered"] = pg.evaluate("() => document.getElementById('scheduleList').children.length")
    info["todo_rendered"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
    info["info_rendered"] = pg.evaluate("() => document.querySelectorAll('#infoList .icard').length")
    info["console"] = out.setdefault("console", {}).get(label, [])
    pg.screenshot(path=str(ROOT / f"gate-{label}.png"))
    return info


with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    result = {}
    for label, w, h, dpr in [("mobile", 390, 844, 2), ("desktop", 1280, 900, 1)]:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        msgs = []
        pg.on("console", lambda m: msgs.append((m.type, m.text[:200])))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e)[:200])))
        result[label] = check_gate(pg, label, {})
        result[label]["console"] = [m for m in msgs if m[0] in ("error", "pageerror")]
        result[label]["overflow"] = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")

        # 빈 제출 → 안내 문구
        pg.click("#gateSubmit")
        pg.wait_for_timeout(300)
        result[label]["empty_msg"] = pg.evaluate("() => document.getElementById('gateMsg').innerText")

        # 짧은 비밀번호 → 안내 문구
        pg.fill("#gateEmail", "ui-test@example.com")
        pg.fill("#gatePw", "123")
        pg.click("#gateSubmit")
        pg.wait_for_timeout(300)
        result[label]["short_msg"] = pg.evaluate("() => document.getElementById('gateMsg').innerText")
        pg.close()

    # 실제 로그인 흐름(잘못된 비밀번호) — 네트워크가 되는 경우에만 의미가 있다
    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    msgs = []
    pg.on("console", lambda m: msgs.append((m.type, m.text[:200])))
    pg.goto(BASE + TAG, wait_until="load")
    pg.wait_for_timeout(500)
    pg.fill("#gateEmail", "ui-test@example.com")
    pg.fill("#gatePw", "wrong-password-test-123")
    pg.click("#gateSubmit")
    pg.wait_for_timeout(4000)
    result["wrong_login"] = {
        "msg": pg.evaluate("() => document.getElementById('gateMsg').innerText"),
        "still_gated": not pg.is_visible("#appRoot"),
        "console": [m for m in msgs if m[0] in ("error", "pageerror")],
    }
    pg.screenshot(path=str(ROOT / "gate-wrong-login.png"))
    pg.close()

    # 헤더 스와이프 (로그인 뒤에만 동작) — 부팅 없이 스와이프 코드만 있는지 확인
    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    pg.goto(BASE + TAG, wait_until="load")
    pg.wait_for_timeout(600)
    box = pg.evaluate("""() => {
        const t = document.querySelector('.top'); if(!t) return null;
        const r = t.getBoundingClientRect();
        return {x: r.x, y: r.y, w: r.width, h: r.height};
    }""")
    result["header_exists_before_login"] = bool(box)
    pg.close()
    b.close()

print(json.dumps(result, ensure_ascii=False, indent=2))
