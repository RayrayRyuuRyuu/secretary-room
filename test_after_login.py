"""로그인 이후 화면 테스트 — Supabase 응답을 가로채 가짜 세션·가짜 DB 행으로 통과시킨다(비밀번호 없이 UI 검증).

개인정보 없는 샘플 데이터(test-fixture.json)를 쓴다.
  로컬:  python3 -m http.server 8765  (secretary-room 폴더에서)
         BASE=http://127.0.0.1:8765/ python3 test_after_login.py
"""
import json, os, pathlib, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent
BASE = os.environ.get("BASE", "http://127.0.0.1:8765/")
TAG = "?t=" + str(int(time.time()))
CONTENT = json.loads((ROOT / "test-fixture.json").read_text(encoding="utf-8"))

FAKE = {
    "access_token": "fake-access-token-for-ui-test",
    "refresh_token": "fake-refresh-token",
    "expires_in": 3600,
    "expires_at": int(time.time()) + 3600,
    "token_type": "bearer",
    "user": {"id": "11111111-2222-3333-4444-555555555555", "email": "ui-test@example.com"},
}

out = {}


def route_state(route, request):
    if request.method == "GET":
        route.fulfill(status=200, content_type="application/json", body=json.dumps(
            [{"content": CONTENT, "prefs": {}, "updated_at": "2026-12-01T00:00:00Z"}]))
    else:
        route.fulfill(status=200, content_type="application/json", body="[]")


with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])

    def new_page(w, h, dpr):
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        pg.route("**/auth/v1/token*", lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(FAKE)))
        pg.route("**/rest/v1/secretary_state*", route_state)
        return pg

    def login(pg):
        pg.wait_for_timeout(400)
        if pg.is_visible("#gateEmail"):
            pg.fill("#gateEmail", "ui-test@example.com")
            pg.fill("#gatePw", "fake-password-123")
            pg.click("#gateSubmit")
        pg.wait_for_selector("#appRoot:not([hidden])", timeout=8000)

    for label, w, h, dpr in [("mobile", 390, 844, 2), ("desktop", 1280, 900, 1)]:
        pg = new_page(w, h, dpr)
        msgs = []
        pg.on("console", lambda m: msgs.append((m.type, m.text[:160])))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e)[:160])))
        pg.goto(BASE + TAG, wait_until="load")
        pg.wait_for_timeout(500)
        pg.fill("#gateEmail", "ui-test@example.com")
        pg.fill("#gatePw", "fake-password-123")
        pg.click("#gateSubmit")
        pg.wait_for_selector("#appRoot:not([hidden])", timeout=8000)
        pg.wait_for_timeout(2000)
        info = {
            "gate_hidden": pg.evaluate("() => document.getElementById('authGate').hidden"),
            "schedule_rows": pg.evaluate("() => document.querySelectorAll('#scheduleList .srow').length"),
            "guide_blocks": pg.evaluate("() => document.querySelectorAll('#guideBlocks .gblock').length"),
            "check_rows": pg.evaluate("() => document.querySelectorAll('#checkList .ckrow').length"),
            "tiles": pg.evaluate("() => [...document.querySelectorAll('.tile b')].map(e=>e.textContent)"),
            "weather": pg.evaluate("() => ({t: wxTemp.textContent, d: wxDesc.textContent, dust: wxDust.innerText.replace(/\\n/g,' ')})"),
            "diary_href": pg.get_attribute("#diaryLink", "href"),
            "logout_visible": pg.is_visible("#logoutBtn"),
            "session_saved": pg.evaluate("() => !!localStorage.getItem('ttokttok-sb-session-v1')"),
            "overflow": pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"),
        }
        info["header_overflow"] = pg.evaluate("""() => {
            const r = document.querySelector('.top').getBoundingClientRect();
            const chips = [...document.querySelectorAll('.top-actions > *')].map(e => {
                const b = e.getBoundingClientRect(); return {t: e.id || e.className, x: Math.round(b.x), right: Math.round(b.right)};
            });
            return {top_right: Math.round(r.right), vw: document.documentElement.clientWidth, chips};
        }""")
        pg.screenshot(path=str(ROOT / f"after-login-{label}.png"))
        pg.screenshot(path=str(ROOT / f"after-login-{label}-full.png"), full_page=True)

        nav = {}
        for v in ["todo", "info", "apps", "memo"]:
            pg.click(f'[data-go="{v}"]')
            pg.wait_for_timeout(320)
            nav[v] = pg.is_visible(f'[data-view="{v}"]')
            pg.locator(f'[data-view="{v}"] [data-back]').click()
            pg.wait_for_timeout(220)
        info["views"] = nav

        pg.click("#wx")
        pg.wait_for_timeout(3500)
        info["modal"] = {
            "open": pg.is_visible("#wxModal"),
            "hours": pg.evaluate("() => document.querySelectorAll('#wxBody .hrow').length"),
            "days": pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length"),
        }
        pg.screenshot(path=str(ROOT / f"after-login-{label}-weather.png"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)
        info["modal"]["closed"] = pg.evaluate("() => document.getElementById('wxModal').hidden")

        info["console"] = [m for m in msgs if m[0] in ("error", "pageerror")]
        out[label] = info
        pg.close()

    # ── 헤더 스와이프 / 버튼 클릭 ──
    pg = new_page(390, 844, 2)
    hits = {"diary": 0}
    pg.on("request", lambda r: hits.__setitem__("diary", hits["diary"] + 1) if "learning-diary" in r.url else None)
    def on_dialog(d): d.dismiss()
    pg.on("dialog", on_dialog)
    pg.goto(BASE + TAG, wait_until="load")
    login(pg)
    pg.wait_for_timeout(1500)

    sw = {}
    sw["link_href"] = pg.get_attribute("#diaryLink", "href")
    sw["link_target"] = pg.get_attribute("#diaryLink", "target")

    # 1) 헤더(브랜드)에서 왼쪽으로 80px 스와이프 → 다이어리로 실제 이동
    box = pg.evaluate("""() => { const r = document.querySelector('.brand').getBoundingClientRect();
        return {x: r.x + r.width/2, y: r.y + r.height/2}; }""")
    pg.mouse.move(box["x"], box["y"])
    pg.mouse.down()
    for i in range(1, 9):
        pg.mouse.move(box["x"] - i * 10, box["y"] + 1)
        pg.wait_for_timeout(20)
    pg.mouse.up()
    pg.wait_for_timeout(2500)
    sw["swipe_navigated"] = "learning-diary" in pg.url

    # 2) 비서실로 돌아오면 세션이 살아 있어야 한다
    pg.goto(BASE + TAG, wait_until="load")
    pg.wait_for_timeout(2000)
    sw["app_after_return"] = pg.is_visible("#appRoot")

    # 3) 로그아웃 버튼 위에서 시작한 드래그는 스와이프로 잡히면 안 된다
    before = hits["diary"]
    lb = pg.evaluate("""() => { const r = document.getElementById('logoutBtn').getBoundingClientRect();
        return {x: r.x + r.width/2, y: r.y + r.height/2}; }""")
    pg.mouse.move(lb["x"], lb["y"])
    pg.mouse.down()
    for i in range(1, 9):
        pg.mouse.move(lb["x"] - i * 10, lb["y"] + 1)
        pg.wait_for_timeout(20)
    pg.mouse.up()
    pg.wait_for_timeout(1200)
    sw["button_drag_navigated"] = (hits["diary"] > before) or ("learning-diary" in pg.url)
    sw["app_alive"] = pg.is_visible("#appRoot")
    out["swipe"] = sw

    # ── 로그아웃 ──
    pg.remove_listener("dialog", on_dialog)
    pg.on("dialog", lambda d: d.accept())
    pg.click("#logoutBtn")
    pg.wait_for_timeout(2500)
    out["logout"] = {
        "gate_visible": pg.is_visible("#authGate"),
        "app_hidden": not pg.is_visible("#appRoot"),
        "session_cleared": pg.evaluate("() => !localStorage.getItem('ttokttok-sb-session-v1')"),
        "email_prefilled": pg.input_value("#gateEmail"),
    }
    pg.screenshot(path=str(ROOT / "after-logout.png"))
    pg.close()
    b.close()

print(json.dumps(out, ensure_ascii=False, indent=2))
