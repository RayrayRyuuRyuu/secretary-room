import json, pathlib
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path("/workspace/secretary-room")
import os
URL = os.environ.get("BASE", "http://127.0.0.1:8765/index.html")

JS_OVERFLOW = """() => {
  const de = document.documentElement;
  const wide = [...document.querySelectorAll('body *')]
    .filter(el => el.getBoundingClientRect().right > de.clientWidth + 1)
    .filter(el => !el.closest('.chips'))
    .slice(0, 8).map(el => el.tagName + '.' + (el.className||'').toString().slice(0,40));
  return {pageScrollW: de.scrollWidth, clientW: de.clientWidth, wide};
}"""

out = {}
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    for label, w, h, dpr in [("mobile", 390, 844, 2), ("desktop", 1280, 900, 1)]:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        msgs = []
        pg.on("console", lambda m: msgs.append((m.type, m.text)))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e))))
        pg.goto(URL, wait_until="load")
        pg.wait_for_timeout(2000)
        pg.screenshot(path=str(ROOT / f"preview-{label}.png"))
        pg.screenshot(path=str(ROOT / f"preview-{label}-full.png"), full_page=True)
        out[label] = {
            "console": [m for m in msgs if m[0] in ("error", "warning", "pageerror")],
            "overflow": pg.evaluate(JS_OVERFLOW),
            "badge": pg.evaluate("""() => ({
                temp: document.querySelector('#wxTemp').textContent,
                desc: document.querySelector('#wxDesc').textContent,
                range: document.querySelector('#wxRange').textContent,
                dust: document.querySelector('#wxDust').innerText,
                weekend: document.querySelector('#wxWeekend').innerText,
                chip: document.querySelector('#dayChipText').textContent
            })"""),
            "heights": pg.evaluate("""() => ({
                schedule: Math.round(document.querySelector('#scheduleList').getBoundingClientRect().height),
                check: Math.round(document.querySelector('#checkList').getBoundingClientRect().height),
                guide: Math.round(document.querySelector('.guide').getBoundingClientRect().height)
            })"""),
        }
        pg.close()

    # interactions
    pg = b.new_page(viewport={"width": 390, "height": 844})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(URL, wait_until="load")
    pg.wait_for_timeout(1500)
    pg.evaluate("() => localStorage.clear()")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(2000)
    inter = {}

    # 4 tiles
    for v in ["todo", "info", "apps", "memo"]:
        pg.click(f'[data-go="{v}"]')
        pg.wait_for_timeout(500)
        inter[f"tile_{v}"] = pg.is_visible(f'[data-view="{v}"]') and not pg.is_visible('[data-view="home"]')
        if v == "todo":
            pg.screenshot(path=str(ROOT / "preview-mobile-todo.png"))
        if v == "memo":
            pg.screenshot(path=str(ROOT / "preview-mobile-memo.png"))
        pg.locator(f'[data-view="{v}"] [data-back]').click()
        pg.wait_for_timeout(500)
        inter[f"back_{v}_home"] = pg.is_visible('[data-view="home"]')

    # check toggle + persist
    pg.locator('#checkList .cbox').first.click()
    pg.wait_for_timeout(300)
    inter["check_done"] = "done" in (pg.locator('#checkList .ckrow').first.get_attribute("class") or "")
    inter["check_count"] = pg.text_content('#checkCount')
    pg.reload(wait_until="load")
    pg.wait_for_timeout(1200)
    inter["check_persist"] = "done" in (pg.locator('#checkList .ckrow').first.get_attribute("class") or "")

    # add check item
    pg.click('#checkAddBtn')
    pg.fill('#checkInput', '테스트 항목')
    pg.press('#checkInput', 'Enter')
    pg.wait_for_timeout(300)
    inter["check_added"] = pg.evaluate("() => [...document.querySelectorAll('.ckt')].some(e => e.textContent === '테스트 항목')")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(900)
    inter["check_add_persist"] = pg.evaluate("() => [...document.querySelectorAll('.ckt')].some(e => e.textContent === '테스트 항목')")
    # delete custom
    pg.locator('#checkList .cdel').last.click()
    pg.wait_for_timeout(250)
    inter["check_deleted"] = pg.evaluate("() => ![...document.querySelectorAll('.ckt')].some(e => e.textContent === '테스트 항목')")

    # todo check persist
    pg.click('[data-go="todo"]')
    pg.wait_for_timeout(400)
    pg.locator('#todoGroups .cbox').first.click()
    pg.wait_for_timeout(300)
    inter["todo_done"] = "done" in (pg.locator('#todoGroups .task').first.get_attribute("class") or "")
    inter["todo_prog"] = pg.text_content('#todoProg')
    pg.reload(wait_until="load")
    pg.wait_for_timeout(700)
    pg.goto(URL + "#todo", wait_until="load")
    pg.wait_for_timeout(600)
    inter["todo_persist"] = "done" in (pg.locator('#todoGroups .task').first.get_attribute("class") or "")
    inter["hash_route"] = pg.is_visible('[data-view="todo"]')

    # memo
    pg.locator('[data-view="todo"] [data-back]').click()
    pg.wait_for_timeout(400)
    pg.click('[data-go="memo"]')
    pg.wait_for_timeout(400)
    pg.fill('#memoText', '메모 자동저장 테스트')
    pg.wait_for_timeout(900)
    inter["memo_stat"] = pg.text_content('#memoStat')
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)
    pg.goto(URL + "#memo", wait_until="load")
    pg.wait_for_timeout(600)
    inter["memo_persist"] = pg.input_value('#memoText')
    inter["tile_memo"] = pg.evaluate("() => { location.hash=''; return 1 }")

    # weather modal
    pg.goto(URL, wait_until="load")
    pg.wait_for_timeout(1800)
    pg.click('#wx')
    pg.wait_for_timeout(2200)
    inter["modal_open"] = pg.is_visible('#wxModal')
    inter["modal_hour_rows"] = pg.evaluate("() => document.querySelectorAll('#wxBody .hrow').length")
    inter["modal_day_rows"] = pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length")
    inter["modal_events"] = pg.evaluate("() => [...document.querySelectorAll('#wxBody .evt b')].map(e => e.textContent)")
    inter["modal_overflow"] = pg.evaluate("() => { const b=document.querySelector('#wxBody'); return b.scrollWidth > b.clientWidth + 1 }")
    pg.screenshot(path=str(ROOT / "preview-mobile-weather.png"))
    pg.click('#wxTabs [data-place="seoul"]')
    pg.wait_for_timeout(2500)
    inter["seoul_rows"] = pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length")
    inter["seoul_title"] = pg.evaluate("() => [...document.querySelectorAll('#wxBody h3')].map(e=>e.textContent)")
    pg.screenshot(path=str(ROOT / "preview-mobile-weather-seoul.png"))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    inter["modal_closed"] = pg.evaluate("() => document.querySelector('#wxModal').hidden")
    inter["page_errors"] = errs
    out["interactions"] = inter

    # desktop modal shot
    pg2 = b.new_page(viewport={"width": 1280, "height": 900})
    pg2.goto(URL, wait_until="load")
    pg2.wait_for_timeout(1800)
    pg2.click('#wx')
    pg2.wait_for_timeout(2000)
    pg2.screenshot(path=str(ROOT / "preview-desktop-weather.png"))
    pg2.close()
    pg.close()
    b.close()

print(json.dumps(out, ensure_ascii=False, indent=2))
