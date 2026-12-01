"""#3 완료된 할 일 숨기기(+실행취소·다시 보기) · #5 정보칸 별표/맨 위 고정/수정 테스트.

Supabase 응답을 가로채 가짜 세션·가짜 DB 행(test-fixture.json: 개인정보 없는 샘플)으로 UI를 검증한다.
  로컬:  python3 -m http.server 8765  (secretary-room 폴더에서)
         BASE=http://127.0.0.1:8765/ python3 test_features.py
"""
import json, os, pathlib, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent
BASE = os.environ.get("BASE", "http://127.0.0.1:8765/")
TAG = "?f=" + str(int(time.time()))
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


def route_state(route, request, patched):
    if request.method == "GET":
        route.fulfill(status=200, content_type="application/json", body=json.dumps(
            [{"content": CONTENT, "prefs": {}, "updated_at": "2026-12-02T00:00:00Z"}]))
    elif request.method == "PATCH":
        try:
            body = json.loads(request.post_data or "{}")
        except Exception:
            body = {}
        patched.append(body)
        route.fulfill(status=200, content_type="application/json", body=json.dumps([body]))
    else:
        route.fulfill(status=200, content_type="application/json", body="[]")


with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])

    for label, w, h, dpr in [("mobile", 390, 844, 2), ("desktop", 1280, 900, 1)]:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        patched = []
        msgs = []
        pg.on("console", lambda m: msgs.append((m.type, m.text[:200])))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e)[:200])))
        pg.route("**/auth/v1/token*", lambda route, request=None: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(FAKE)))
        pg.route("**/rest/v1/secretary_state*", lambda route, request: route_state(route, request, patched))
        pg.goto(BASE + TAG, wait_until="load")
        pg.wait_for_timeout(400)
        pg.fill("#gateEmail", "ui-test@example.com")
        pg.fill("#gatePw", "fake-password-123")
        pg.click("#gateSubmit")
        pg.wait_for_selector("#appRoot:not([hidden])", timeout=8000)
        pg.wait_for_timeout(1200)

        info = {}

        # ── #3 완료된 할 일 숨기기 ──
        pg.click('[data-go="todo"]')
        pg.wait_for_timeout(300)
        t3 = {}
        t3["tasks_before"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
        t3["progress_before"] = pg.evaluate("() => document.getElementById('todoProg').textContent")
        first_title = pg.evaluate("() => document.querySelector('#todoGroups .task .tt').textContent")
        pg.locator("#todoGroups .task .cbox").first.click()
        pg.wait_for_timeout(500)
        t3["tasks_after"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
        t3["progress_after"] = pg.evaluate("() => document.getElementById('todoProg').textContent")
        t3["toast"] = pg.evaluate("() => document.getElementById('toastMsg').textContent")
        t3["undo_visible"] = pg.is_visible("#toastUndo")
        t3["hidden_title_gone"] = first_title not in pg.evaluate(
            "() => document.getElementById('todoGroups').textContent")
        t3["patched_todo"] = bool(patched and patched[-1].get("prefs", {}).get("todo", {}).get("done"))
        t3["show_btn_text"] = pg.evaluate("() => { const b=document.getElementById('todoShowDone'); return b && b.hidden ? null : b.textContent; }")
        pg.click("#toastUndo")
        pg.wait_for_timeout(400)
        t3["tasks_after_undo"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
        t3["title_back"] = first_title in pg.evaluate("() => document.getElementById('todoGroups').textContent")

        # 완료 → 다시 보기 토글로 확인
        pg.locator("#todoGroups .task .cbox").first.click()
        pg.wait_for_timeout(500)
        pg.click("#todoShowDone")
        pg.wait_for_timeout(300)
        t3["tasks_showing_done"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
        t3["done_row_visible"] = pg.evaluate("() => !!document.querySelector('#todoGroups .task.done')")
        t3["show_btn_pressed"] = pg.get_attribute("#todoShowDone", "aria-pressed")
        t3["btn_label_when_showing"] = pg.evaluate("() => document.getElementById('todoShowDone').textContent")
        # 다시 보기 상태에서 체크 해제하면 목록으로 돌아온다
        pg.evaluate("() => document.querySelector('#todoGroups .task.done .cbox').click()")
        pg.wait_for_timeout(400)
        t3["done_after_uncheck"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task.done').length")
        t3["tasks_after_uncheck"] = pg.evaluate("() => document.querySelectorAll('#todoGroups .task').length")
        t3["show_wrap_hidden_at_zero"] = pg.evaluate("() => document.getElementById('todoShowWrap').hidden")
        # 한 건 더 완료하면 다시 버튼이 나타나고, 끄면 완료 줄이 숨는다
        pg.locator("#todoGroups .task .cbox").first.click()
        pg.wait_for_timeout(500)
        t3["show_wrap_back"] = pg.evaluate("() => !document.getElementById('todoShowWrap').hidden")
        pg.click("#todoShowDone")
        pg.wait_for_timeout(300)
        t3["show_btn_after_toggle_back"] = pg.get_attribute("#todoShowDone", "aria-pressed")
        t3["overflow_todo"] = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
        info["todo_hide"] = t3
        pg.screenshot(path=str(ROOT / f"feat-todo-{label}.png"), full_page=True)

        # ── #5 정보 별표 · 맨 위 고정 · 수정 ──
        pg.click('[data-view="todo"] [data-back]')
        pg.wait_for_timeout(200)
        pg.click('[data-go="info"]')
        pg.wait_for_timeout(300)
        t5 = {}
        t5["rows"] = pg.evaluate("() => document.querySelectorAll('#infoList .irow').length")
        t5["order_before"] = pg.evaluate("() => Array.from(document.querySelectorAll('#infoList .irow b')).map(x => x.textContent)")
        # 3번째 줄에 별표
        pg.evaluate("() => document.querySelectorAll('#infoList .irow .istar')[2].click()")
        pg.wait_for_timeout(400)
        t5["order_after_star"] = pg.evaluate("() => Array.from(document.querySelectorAll('#infoList .irow b')).map(x => x.textContent)")
        t5["star_pressed"] = pg.evaluate("() => document.querySelector('#infoList .irow .istar').getAttribute('aria-pressed')")
        t5["starred_first"] = pg.evaluate("() => !!document.querySelector('#infoList .irow').classList.contains('starred')")
        t5["star_saved"] = pg.evaluate("() => Object.keys((JSON.parse(localStorage.getItem('ttokttok-prefs-v2')||'{}').info||{}).starred||{}).length")
        t5["patched_star"] = bool(patched and (patched[-1].get("prefs", {}).get("info", {}).get("starred") or {}))
        pg.wait_for_timeout(600)
        t5["patched_star"] = bool(patched and (patched[-1].get("prefs", {}).get("info", {}).get("starred") or {}))
        # 수정: 제목·내용 바꿔 저장
        pg.evaluate("() => document.querySelectorAll('#infoList .irow .iedit')[0].click()")
        pg.wait_for_timeout(300)
        t5["edit_form"] = pg.is_visible("#infoList form.ieditform")
        pg.fill('#infoList form.ieditform input[name="h"]', "고친 제목")
        pg.fill('#infoList form.ieditform input[name="m"]', "고친 기간")
        pg.fill('#infoList form.ieditform textarea[name="p"]', "고친 참고 내용")
        pg.click('#infoList form.ieditform button[type="submit"]')
        pg.wait_for_timeout(500)
        t5["edited_title"] = pg.evaluate("() => document.querySelector('#infoList .irow b').textContent")
        t5["edited_meta"] = pg.evaluate("() => document.querySelector('#infoList .irow .im').textContent")
        t5["edited_body"] = pg.evaluate("() => document.querySelector('#infoList .irow p').textContent")
        t5["edits_saved"] = pg.evaluate("() => Object.keys((JSON.parse(localStorage.getItem('ttokttok-prefs-v2')||'{}').info||{}).edits||{}).length")
        pg.wait_for_timeout(600)
        t5["patched_edit"] = bool(patched and (patched[-1].get("prefs", {}).get("info", {}).get("edits") or {}))
        # 새로고침 뒤 유지
        pg.reload(wait_until="load")
        pg.wait_for_timeout(600)
        if pg.is_visible("#gateEmail"):
            pg.fill("#gateEmail", "ui-test@example.com")
            pg.fill("#gatePw", "fake-password-123")
            pg.click("#gateSubmit")
        pg.wait_for_selector("#appRoot:not([hidden])", timeout=8000)
        pg.wait_for_timeout(1200)
        if not pg.is_visible('[data-view="info"]'):
            pg.click('[data-go="info"]')
        pg.wait_for_timeout(400)
        t5["after_reload_order"] = pg.evaluate("() => Array.from(document.querySelectorAll('#infoList .irow b')).map(x => x.textContent)")
        t5["after_reload_edited"] = pg.evaluate("() => document.querySelector('#infoList .irow b').textContent")
        # 원래대로
        pg.evaluate("() => document.querySelectorAll('#infoList .irow .iedit')[0].click()")
        pg.wait_for_timeout(250)
        pg.click("#infoList form.ieditform .ireset")
        pg.wait_for_timeout(400)
        t5["after_reset"] = pg.evaluate("() => document.querySelector('#infoList .irow b').textContent")
        t5["star_still"] = pg.evaluate("() => document.querySelector('#infoList .irow .istar').getAttribute('aria-pressed')")
        t5["overflow_info"] = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
        info["info_star_edit"] = t5
        pg.screenshot(path=str(ROOT / f"feat-info-{label}.png"), full_page=True)

        info["console"] = [m for m in msgs if m[0] in ("error", "pageerror")]
        out[label] = info
        print(label, json.dumps(info, ensure_ascii=False))
        pg.close()

    b.close()

fails = []
for label, info in out.items():
    if info["console"]:
        fails.append(f"{label}: console {info['console']}")
    for key in ("overflow_todo", "overflow_info"):
        o = info.get("todo_hide", {}).get(key) or info.get("info_star_edit", {}).get(key)
        if o and o["sw"] > o["cw"]:
            fails.append(f"{label}: overflow {key} {o}")
t = out["mobile"]["todo_hide"]
if not (t["tasks_after"] == t["tasks_before"] - 1 and t["title_back"] and t["tasks_showing_done"] > t["tasks_after"]):
    fails.append("todo hide/undo/toggle flow")
if t["hidden_title_gone"] is False:
    fails.append("checked task still visible")
i = out["mobile"]["info_star_edit"]
if i["order_after_star"][0] != i["order_before"][2]:
    fails.append("star does not pin to top")
if i["after_reload_edited"] != "고친 제목" or i["after_reset"] == "고친 제목":
    fails.append("edit persist/reset")
print("FAILS:", fails or "none")
