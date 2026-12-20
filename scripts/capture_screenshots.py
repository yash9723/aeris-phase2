"""Submission screenshots of the drone portal, control room and field phone app from a real server run.

    python scripts/capture_screenshots.py     # ~4 min; needs the model weights; writes screenshots/NN_name.png

Throwaway server and database, fictional demo users; the demo password never appears on screen.
The control-room shots come from the real GPU vision worker on the 3 demo feeds, plus a labelled drill that adds
synthetic people to Ghat B steps (B1) only; it is marked DRILL on screen and in the API.
Without MediaMTX and live drones every portal station shows "Waiting for drone camera stream", as it would on site."""
import os
import re
import subprocess
import sys
import time

import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.local_server import ROOT, local_server, login  # noqa: E402

OUT = os.path.join(ROOT, "screenshots")
DESK = {"width": 1440, "height": 900}
PHONE = {"width": 360, "height": 780}
STATIONS = 60
LIVE = ("document.querySelectorAll('#tiles article img:not([hidden])').length >= 3 && "
        "[...document.querySelectorAll('#tiles article img:not([hidden])')].every(i => i.naturalWidth > 0)")
TILES = "[...document.querySelectorAll('*')].filter(e => /^DRONE \\d+$/.test((e.childNodes[0]?.textContent || '').trim())).length"


def wait(cond, what, limit=300):
    t = time.time()
    while time.time() - t < limit:
        v = cond()
        if v:
            return v
        time.sleep(2)
    raise TimeoutError(what)


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):                      # old shots of pages that no longer exist must not linger
        if f.endswith(".png"):
            os.remove(os.path.join(OUT, f))
    with local_server() as (url, pw, token), sync_playwright() as p:
        b = p.chromium.launch()

        jars = {}

        def page(user, size=DESK, lang="en"):
            ctx = b.new_context(viewport=size, device_scale_factor=1, service_workers="block")
            ctx.add_init_script(f"localStorage.setItem('aeris.lang', '{lang}'); localStorage.setItem('aeris.onb', '1');")
            if user:                               # one login per user: the login guard allows 5 a minute per IP
                if user not in jars:
                    jars[user] = login(url, user, pw).cookies.items()
                ctx.add_cookies([{"name": k, "value": v, "url": url} for k, v in jars[user]])
            return ctx.new_page()

        def shot(pg, name, full=False):
            pg.wait_for_timeout(800)
            pg.screenshot(path=os.path.join(OUT, name + ".png"), full_page=full)
            print("saved", name, flush=True)

        pg = page(None)
        pg.goto(url + "/login")
        shot(pg, "01_login")

        sup = page("supervisor1")
        sup.goto(url + "/")
        sup.wait_for_function(f"{TILES} >= {STATIONS}")
        shot(sup, "02_dashboard_60_drone_stations")

        adm = page("admin1")
        adm.goto(url + "/admin")
        adm.wait_for_function(f"{TILES} >= {STATIONS}")
        shot(adm, "03_admin_feed_manager")
        adm.get_by_role("button", name="Drone Analytics").click()
        adm.wait_for_function("document.getElementById('kpi-total-stations')?.textContent.includes('60 PS Stations')")
        shot(adm, "04_admin_drone_analytics_60_stations")
        adm.locator("tbody tr:visible").filter(has_text=re.compile(r"\bDRONE 60\b")).first.scroll_into_view_if_needed()
        shot(adm, "05_admin_station_table_ends_at_60")

        te = page("supervisor1", lang="te")
        te.goto(url + "/")
        te.wait_for_function("/[\\u0C00-\\u0C7F]/.test(document.body.innerText)")
        shot(te, "06_dashboard_in_telugu")

        # Phase 2 from a real run: the GPU worker counts the 3 demo feeds; a labelled drill pushes Ghat B steps over
        # its safe density, so the forecast alert, the density alert, ack + dispatch and the report are all real.
        worker = subprocess.Popen([sys.executable, "vision_worker.py", "--drill", "feed-B:B1", "--drill-minutes", "2.5"],
                                  cwd=ROOT, env=dict(os.environ, AERIS_SERVER=url, WORKER_TOKEN=token),
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            api = requests.Session()
            api.cookies.update(dict(jars.get("supervisor1") or login(url, "supervisor1", pw).cookies.items()))
            alerts = lambda: api.get(url + "/api/alerts?open=1").json()
            ops = page("supervisor1", {"width": 1440, "height": 1320})   # tall enough for all 3 feeds
            ops.goto(url + "/ops")
            ops.wait_for_function(LIVE, timeout=120_000)
            shot(ops, "07_control_room_3_live_feeds")
            wait(lambda: [a for a in alerts() if a.get("kind") == "forecast"], "forecast alert")
            shot(ops, "08_forecast_alert_before_limit")
            wait(lambda: [a for a in alerts() if a["level"] in ("warning", "critical") and a.get("kind") != "forecast"],
                 "density alert")
            field = page("field1", PHONE)
            field.goto(url + "/field")
            card = ops.locator("#alerts article").first
            card.locator("form.ack textarea").fill("Holding pilgrims at gate 2, opening gate 4")
            card.locator("form.ack button").click()
            ops.wait_for_timeout(800)
            card.locator("form.disp select").select_option("field1")
            card.locator("form.disp input").fill("Open gate 4 and guide pilgrims to Ghat A")
            card.locator("form.disp button").click()
            field.locator("#tasks article").first.wait_for(timeout=10_000)
            shot(ops, "09_alert_acknowledged_and_dispatched")
            shot(field, "10_field_phone_task_received")
            hi = page("field1", PHONE, lang="hi")
            hi.goto(url + "/field")
            hi.locator("#tasks article").first.wait_for(timeout=10_000)
            hi.wait_for_function("/[\\u0900-\\u097F]/.test(document.body.innerText)")
            shot(hi, "11_field_phone_in_hindi")
            ops.goto(url + "/ops#report")
            ops.wait_for_function("document.querySelector('#peaks table')")
            shot(ops, "12_event_report_peaks_and_alert_times", full=True)
        finally:
            worker.terminate()
            worker.wait(15)

        op = page("operator1", {"width": 720, "height": 90})
        op.goto(url + "/api/audit")
        shot(op, "13_operator_gets_403_on_audit_log")

        adm.goto(url + "/ops#audit")                       # R4.4: the ack above, with user, time and action
        adm.wait_for_function("document.querySelector('#audit table')")
        shot(adm, "14_admin_audit_log_shows_ack")

        onb = page("supervisor1")                          # R5.4: onboarding replayed from Help
        onb.goto(url + "/ops")
        onb.locator("#help").click()
        onb.locator("#onb[open]").wait_for()
        shot(onb, "16_onboarding_replay")

        flood = page(None, {"width": 900, "height": 300})  # R4.2: last, every login above is already done
        flood.goto(url + "/login")
        codes = flood.evaluate("""async () => { const out = [];
          for (let i = 0; i < 7; i++) out.push((await fetch('/login', {method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({username: 'intruder', password: 'wrong-' + i})})).status);
          return out; }""")
        flood.set_content("<pre style='font:28px Consolas;padding:30px'>POST /login x 7 with a wrong password\n"
                          f"status: {' '.join(map(str, codes))}</pre>")
        assert codes[-1] == 429, codes
        shot(flood, "15_login_flood_gets_429")
        b.close()


if __name__ == "__main__":
    main()
