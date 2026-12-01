"""비서실 DB 로딩 · 안내 스와이프 숨김/실행취소 · 스케쥴 완료 체크 테스트.

Supabase 응답을 가로채 가짜 세션·가짜 DB 행(test-fixture.json: 개인정보 없는 샘플)으로 UI를 검증한다.
  로컬:  python3 -m http.server 8765  (secretary-room 폴더에서)
         BASE=http://127.0.0.1:8765/ python3 test_app_db.py
"""
import json, os, pathlib, re, time, urllib.request
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent
BASE = os.environ.get("BASE", "http://127.0.0.1:8765/")
TAG = "?t=" + str(int(time.time()))
CONTENT = json.loads((ROOT / "test-fixture.json").read_text(encoding="utf-8"))

# 개인정보 낱말 목록은 공개 저장소에 두지 않는다(비공개 파일 경로를 LEAK_WORDS 로 넘긴다).
LEAK_WORDS = os.environ.get("LEAK_WORDS", "")
SENSITIVE = [w for w in (pathlib.Path(LEAK_WORDS).read_text(encoding="utf-8").split() if LEAK_WORDS and pathlib.Path(LEAK_WORDS).exists() else [])]

FAKE = {
    "access_token": "fake-access-token-for-ui-test",
    "refresh_token": "fake-refresh-token",
    "expires_in": 3600,
    "expires_at": int(time.time()) + 3600,
    "token_type": "bearer",
    "user": {"id": "11111111-2222-3333-4444-555555555555", "email": "ui-test@example.com"},
}

out = {}

# ── 1) 소스 수준 개인정보 검사(로그인 전 HTML만 봐도 보이면 안 됨) ──
src = urllib.request.urlopen(BASE + TAG, timeout=20).read().decode("utf-8", "replace")
out["source"] = {
    "bytes": len(src.encode("utf-8")),
    "leaks": [w for w in SENSITIVE if w in src],
    "data_constants": [k for k in ["const SCHEDULE", "const GUIDE_BLOCKS", "const CHECK_DEFAULT", "const GROUPS", "const INFO"] if k in src],
}


def route_state(route, request, patched):
    if request.method == "GET":
        route.fulfill(status=200, content_type="application/json", body=json.dumps(
            [{"content": CONTENT, "prefs": {"sched": {"done": {}, "at": 1}}, "updated_at": "2026-12-01T00:00:00Z"}]))
    elif request.method in ("PATCH", "POST"):
        try:
            body = json.loads(request.post_data or "{}")
        except Exception:
            body = {}
        if request.method == "PATCH":
            patched.append(body)
            route.fulfill(status=200, content_type="application/json", body=json.dumps([body]))
        else:
            route.fulfill(status=201, content_type="application/json", body="[]")
    else:
        route.fulfill(status=200, content_type="application/json", body="[]")


with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])

    def new_page(w, h, dpr):
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        pg.patched = []
        pg.route("**/auth/v1/token*", lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(FAKE)))
        pg.route("**/rest/v1/secretary_state*", lambda route, request: route_state(route, request, pg.patched))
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
        pg.on("console", lambda m: msgs.append((m.type, m.text[:200])))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e)[:200])))
        pg.goto(BASE + TAG, wait_until="load")
        pg.wait_for_timeout(400)
        pg.fill("#gateEmail", "ui-test@example.com")
        pg.fill("#gatePw", "fake-password-123")
        pg.click("#gateSubmit")
        pg.wait_for_selector("#appRoot:not([hidden])", timeout=8000)
        pg.wait_for_timeout(1400)

        info = {}
        info["gate_hidden"] = pg.evaluate("() => document.getElementById('authGate').hidden")
        info["schedule_rows"] = pg.evaluate("() => document.querySelectorAll('#scheduleList .srow').length")
        info["guide_blocks"] = pg.evaluate("() => document.querySelectorAll('#guideBlocks .gblock').length")
        info["guide_rows"] = pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length")
        info["check_rows"] = pg.evaluate("() => document.querySelectorAll('#checkList .ckrow').length")
        info["todo_tasks"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
        info["info_cards"] = pg.evaluate("() => document.querySelectorAll('#infoList .icard').length")
        info["apps"] = pg.evaluate("() => document.querySelectorAll('#appList .appcard').length")
        info["data_note_hidden"] = pg.evaluate("() => document.getElementById('dataNote').hidden")
        info["overflow"] = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")

        # ── 스케쥴 완료 토글(회색) + DB 저장 ──
        first = pg.locator("#scheduleList .srow").first
        sched = {"color_before": pg.evaluate("() => getComputedStyle(document.querySelector('#scheduleList .srow .s')).color")}
        first.click()
        pg.wait_for_timeout(900)
        sched["done_class"] = pg.evaluate("() => document.querySelector('#scheduleList .srow').classList.contains('done')")
        sched["aria"] = first.get_attribute("aria-pressed")
        sched["color_after"] = pg.evaluate("() => getComputedStyle(document.querySelector('#scheduleList .srow .s')).color")
        sched["strike"] = pg.evaluate("() => getComputedStyle(document.querySelector('#scheduleList .srow .s')).textDecorationLine")
        sched["patched_keys"] = sorted((pg.patched[-1] if pg.patched else {}).keys())
        sched["patched_done"] = bool(pg.patched and pg.patched[-1].get("prefs", {}).get("sched", {}).get("done"))
        first.click()
        pg.wait_for_timeout(400)
        sched["undone"] = pg.evaluate("() => !document.querySelector('#scheduleList .srow').classList.contains('done')")
        info["sched_toggle"] = sched

        # ── 스와이프 숨김 + 실행 취소 ──
        rows_before = pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length")
        target = pg.locator("#guideBlocks .grow").nth(1)
        box = target.bounding_box()
        sx = box["x"] + box["width"] * 0.45
        sy = box["y"] + box["height"] / 2
        pg.mouse.move(sx, sy)
        pg.mouse.down()
        for i in range(1, 12):
            pg.mouse.move(sx - i * 12, sy + 1)
            pg.wait_for_timeout(16)
        pg.mouse.up()
        pg.wait_for_timeout(500)
        sw = {
            "rows_after_hide": pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length"),
            "toast_visible": pg.is_visible("#toast"),
            "toast_text": pg.evaluate("() => document.getElementById('toastMsg').textContent"),
            "undo_visible": pg.is_visible("#toastUndo"),
            "patched_hidden": len((pg.patched[-1] if pg.patched else {}).get("prefs", {}).get("hidden", {}).get("items", []) or []),
            "saved_local": pg.evaluate("() => (JSON.parse(localStorage.getItem('ttokttok-prefs-v2')||'{}').hidden||{}).items?.length || 0"),
        }
        try:
            pg.click("#toastUndo", timeout=5000)
        except Exception as e:
            sw["undo_click_error"] = str(e)[:100]
        pg.wait_for_timeout(500)
        sw["rows_after_undo"] = pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length")
        sw["restored_equals"] = sw["rows_after_undo"] == rows_before
        sw["toast_after_undo"] = pg.evaluate("() => document.getElementById('toastMsg').textContent")
        info["swipe"] = sw

        # ── × 버튼 숨김 → 새로고침 뒤 유지 → 전체 되돌리기 ──
        pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow')[2].querySelector('.gdel').click()")
        pg.wait_for_timeout(600)
        px = {
            "rows_after_x": pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length"),
            "restore_button": pg.evaluate("() => !!document.getElementById('guideRestore')"),
        }
        if pg.is_visible("#toastClose"):
            pg.click("#toastClose")
        pg.reload(wait_until="load")
        login(pg)
        pg.wait_for_timeout(1000)
        px["gate_after_reload"] = pg.is_visible("#gateEmail")
        px["hidden_after_reload"] = pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length")
        pg.click("#guideRestore")
        pg.wait_for_timeout(400)
        px["rows_after_restore_all"] = pg.evaluate("() => document.querySelectorAll('#guideBlocks .grow').length")
        info["x_button"] = px

        # ── 체크 토글 ──
        pg.click("#checkList .ckrow .cbox")
        pg.wait_for_timeout(400)
        info["check_toggle"] = {
            "done": pg.evaluate("() => document.querySelector('#checkList .ckrow').classList.contains('done')"),
            "count": pg.evaluate("() => document.getElementById('checkCount').textContent"),
            "patched_check": bool(pg.patched and pg.patched[-1].get("prefs", {}).get("check", {}).get("done")),
        }

        # ── 화면 이동 · 날씨 모달 ──
        nav = {}
        for v in ["todo", "info", "apps", "memo"]:
            pg.click(f'[data-go="{v}"]')
            pg.wait_for_timeout(300)
            nav[v] = pg.is_visible(f'[data-view="{v}"]')
            pg.locator(f'[data-view="{v}"] [data-back]').click()
            pg.wait_for_timeout(200)
        info["views"] = nav
        pg.click("#wx")
        pg.wait_for_timeout(3500)
        info["modal"] = {
            "open": pg.is_visible("#wxModal"),
            "hours": pg.evaluate("() => document.querySelectorAll('#wxBody .hrow').length"),
            "days": pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length"),
        }
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(250)
        info["modal"]["closed"] = pg.evaluate("() => document.getElementById('wxModal').hidden")

        info["console"] = [m for m in msgs if m[0] in ("error", "pageerror")]
        pg.screenshot(path=str(ROOT / f"db-{label}.png"), full_page=True)
        out[label] = info
        print(label, json.dumps(info, ensure_ascii=False))
        pg.close()

    b.close()

print(json.dumps(out, ensure_ascii=False, indent=2))
