import json, pathlib, datetime
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path("/workspace/secretary-room")
import os
URL = os.environ.get("BASE", "http://127.0.0.1:8765/index.html")

# 2026-12-01 00:00부터 시간당 48시간
start = datetime.datetime(2026, 12, 1, 0, 0)
hours = [start + datetime.timedelta(hours=i) for i in range(48)]
temp = []
prob = []
prec = []
snow = []
codes = []
for i, h in enumerate(hours):
    temp.append(round(4 + 10 * max(0, min(1, (h.hour - 6) / 9)) + (i % 3) * 0.4, 1))
    d2night = h.day == 2 and h.hour >= 21
    d3 = h.day == 3
    if d2night:
        prob.append(70); prec.append(1.2); snow.append(0.0); codes.append(63)
    elif d3:
        prob.append(80); prec.append(0.0); snow.append(0.7); codes.append(73)
    else:
        prob.append(5); prec.append(0.0); snow.append(0.0); codes.append(2)

days = [datetime.date(2026, 12, 1) + datetime.timedelta(days=i) for i in range(10)]
daily = {
    "time": [d.isoformat() for d in days],
    "weather_code": [2, 63, 73, 3, 61, 65, 3, 2, 1, 0],
    "temperature_2m_max": [15, 16, 12, 13, 18, 17, 14, 12, 11, 10],
    "temperature_2m_min": [4, 1, -1, 0, 3, 14, 11, 6, 5, 3],
    "precipitation_probability_max": [0, 61, 79, 10, 86, 92, 74, 20, 10, 0],
    "precipitation_sum": [0, 3.4, 0.2, 0, 12.6, 22.1, 4.2, 0, 0, 0],
    "snowfall_sum": [0, 0, 1.8, 0, 0, 0, 0, 0, 0, 0],
    "sunrise": [d.isoformat() + "T07:23" for d in days],
    "sunset": [d.isoformat() + "T17:15" for d in days],
}
payload = {
    "current": {"temperature_2m": 13.4, "relative_humidity_2m": 65, "apparent_temperature": 14.6,
                "weather_code": 2, "precipitation": 0, "wind_speed_10m": 6.1},
    "hourly": {"time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
               "temperature_2m": temp, "precipitation_probability": prob,
               "precipitation": prec, "snowfall": snow, "weather_code": codes},
    "daily": daily,
}
aq = {"current": {"pm10": 80.0, "pm2_5": 44.0}}

out = {}
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    def handler(route):
        u = route.request.url
        if "air-quality" in u:
            body = aq
        else:
            body = payload
        route.fulfill(status=200, content_type="application/json",
                      headers={"access-control-allow-origin": "*"}, body=json.dumps(body))

    pg.route("**://api.open-meteo.com/**", handler)
    pg.route("**://air-quality-api.open-meteo.com/**", handler)
    pg.goto(URL, wait_until="load")
    pg.wait_for_timeout(1500)

    out["badge"] = pg.evaluate("""() => ({
        temp: wxTemp.textContent, desc: wxDesc.textContent, range: wxRange.textContent,
        dust: wxDust.innerText, weekend: wxWeekend.innerText, chip: dayChipText.textContent,
        at: wxAt.textContent })""")

    pg.click("#wx")
    pg.wait_for_timeout(700)
    out["modal"] = {
        "open": pg.is_visible("#wxModal"),
        "events": pg.evaluate("() => [...document.querySelectorAll('#wxBody .evt b')].map(e=>e.textContent)"),
        "event_details": pg.evaluate("() => [...document.querySelectorAll('#wxBody .evt p')].map(e=>e.textContent)"),
        "hour_rows": pg.evaluate("() => document.querySelectorAll('#wxBody .hrow').length"),
        "wet_hours": pg.evaluate("() => document.querySelectorAll('#wxBody .hrow.wet, #wxBody .hrow.wetsnow').length"),
        "day_rows": pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length"),
        "wet_days": pg.evaluate("() => [...document.querySelectorAll('#wxBody .drow.wet, #wxBody .drow.wetsnow')].map(e=>e.innerText.replace(/\\n/g,' '))"),
        "overflow": pg.evaluate("() => { const b = document.querySelector('#wxBody'); return b.scrollWidth > b.clientWidth + 1 }"),
    }
    pg.screenshot(path=str(ROOT / "preview-mobile-weather.png"))
    pg.evaluate("() => { const b = document.querySelector('#wxBody'); b.scrollTop = 320 }")
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(ROOT / "preview-mobile-weather2.png"))

    pg.click('#wxTabs [data-place="seoul"]')
    pg.wait_for_timeout(600)
    out["seoul"] = {
        "titles": pg.evaluate("() => [...document.querySelectorAll('#wxBody h3')].map(e=>e.textContent)"),
        "day_rows": pg.evaluate("() => document.querySelectorAll('#wxBody .drow').length"),
    }
    pg.screenshot(path=str(ROOT / "preview-mobile-weather-seoul.png"))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(200)
    out["closed"] = pg.evaluate("() => document.querySelector('#wxModal').hidden")
    out["errors"] = errs

    pg2 = b.new_page(viewport={"width": 1280, "height": 900})
    pg2.route("**://api.open-meteo.com/**", handler)
    pg2.route("**://air-quality-api.open-meteo.com/**", handler)
    pg2.goto(URL, wait_until="load")
    pg2.wait_for_timeout(1200)
    pg2.click("#wx")
    pg2.wait_for_timeout(600)
    pg2.screenshot(path=str(ROOT / "preview-desktop-weather.png"))
    pg2.close()
    b.close()

print(json.dumps(out, ensure_ascii=False, indent=2))
