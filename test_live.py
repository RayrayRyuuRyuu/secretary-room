import json, pathlib, hashlib, urllib.request
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path("/workspace/secretary-room")
BASE = "https://rayrayryuuryuu.github.io/secretary-room/"
URL = BASE + "?v=20261201b"

JS_OVERFLOW = """() => {
  const de = document.documentElement;
  return {pageScrollW: de.scrollWidth, clientW: de.clientWidth};
}"""

out = {"sha": {}}
local = (ROOT / "index.html").read_bytes()
out["sha"]["local"] = hashlib.sha256(local).hexdigest()
try:
    live = urllib.request.urlopen(URL).read()
    out["sha"]["live"] = hashlib.sha256(live).hexdigest()
    out["sha"]["equal"] = hashlib.sha256(live).hexdigest() == hashlib.sha256(local).hexdigest()
    out["sha"]["live_len"] = len(live)
except Exception as e:
    out["sha"]["error"] = str(e)

with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    for label, w, h, dpr in [("mobile", 390, 844, 2), ("desktop", 1280, 900, 1)]:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        msgs = []
        pg.on("console", lambda m: msgs.append((m.type, m.text)))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e))))
        pg.goto(URL, wait_until="load")
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(ROOT / f"preview-{label}.png"))
        pg.screenshot(path=str(ROOT / f"preview-{label}-full.png"), full_page=True)
        out[label] = {
            "http_title": pg.title(),
            "h1": pg.text_content("#todayTitle"),
            "console": [m for m in msgs if m[0] in ("error", "warning", "pageerror")],
            "overflow": pg.evaluate(JS_OVERFLOW),
            "weather": pg.evaluate("""() => ({
                temp: wxTemp.textContent, desc: wxDesc.textContent, range: wxRange.textContent,
                dust: wxDust.innerText, weekend: wxWeekend.innerText })"""),
            "tiles": pg.evaluate("() => [...document.querySelectorAll('.tile b')].map(e=>e.textContent)"),
        }
        pg.close()

    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(URL, wait_until="load")
    pg.wait_for_timeout(2500)
    inter = {}
    for v in ["todo", "info", "apps", "memo"]:
        pg.click(f'[data-go="{v}"]')
        pg.wait_for_timeout(450)
        inter[v] = {
            "visible": pg.is_visible(f'[data-view="{v}"]'),
            "hash": pg.evaluate("() => location.hash"),
            "count": pg.evaluate(f"""() => document.querySelectorAll('[data-view="{v}"] .task, [data-view="{v}"] .icard, [data-view="{v}"] .appcard, [data-view="{v}"] .memo-card').length"""),
        }
        if v == "todo":
            pg.screenshot(path=str(ROOT / "preview-mobile-todo.png"))
        pg.locator(f'[data-view="{v}"] [data-back]').click()
        pg.wait_for_timeout(400)
        inter[v]["back_home"] = pg.is_visible('[data-view="home"]')

    pg.click("#wx")
    pg.wait_for_timeout(2500)
    inter["modal"] = {
        "open": pg.is_visible("#wxModal"),
        "events": pg.evaluate("() => [...document.querySelectorAll('#wxBody .evt b')].map(e=>e.textContent)"),
        "hours": pg.evaluate("() => document.querySelectorAll('#wxBody .hrow').length"),
        "days": pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length"),
        "wet_days": pg.evaluate("() => [...document.querySelectorAll('#wxBody .drow.wet, #wxBody .drow.wetsnow')].length"),
    }
    pg.screenshot(path=str(ROOT / "preview-mobile-weather.png"))
    pg.click('#wxTabs [data-place="seoul"]')
    pg.wait_for_timeout(2500)
    inter["modal"]["seoul_titles"] = pg.evaluate("() => [...document.querySelectorAll('#wxBody h3')].map(e=>e.textContent)")
    inter["modal"]["seoul_days"] = pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length")
    pg.screenshot(path=str(ROOT / "preview-mobile-weather-seoul.png"))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    inter["modal"]["closed"] = pg.evaluate("() => document.querySelector('#wxModal').hidden")
    inter["errors"] = errs
    out["interactions"] = inter
    pg.close()
    b.close()

print(json.dumps(out, ensure_ascii=False, indent=2))
