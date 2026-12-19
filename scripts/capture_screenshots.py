"""Submission screenshots of the drone portal, control room and field phone app from a real server run.

    python scripts/capture_screenshots.py     # ~1 min; writes screenshots/NN_name.png

Throwaway server and database, fictional demo users; the demo password never appears on screen.
Without MediaMTX and live drones every station shows "Waiting for drone camera stream", as it would on site."""
import os
import re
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
TILES = "[...document.querySelectorAll('*')].filter(e => /^DRONE \\d+$/.test((e.childNodes[0]?.textContent || '').trim())).length"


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

        # Phase 2: a zone over its safe density raises an alert in the control room; it is acked and sent to a phone.
        requests.post(url + "/api/vision/update", headers={"X-Worker-Token": token}, json={
            "feed_id": "ghat-cam", "name": "Pushkar Ghat", "captured_at": time.time(), "fps": 16, "count": 520,
            "frame_w": 960, "frame_h": 540, "blur": True,
            "zones": [{"id": "B1", "name": "Ghat steps", "count": 520, "density": 5.2, "area_m2": 100, "safe": 3.5}]}).raise_for_status()
        import cv2                                 # a still for the feed tile (the hero photo; no live camera here)
        _, jpg = cv2.imencode(".jpg", cv2.resize(cv2.imread(os.path.join(ROOT, "static", "monitor", "img", "hero.webp")), (960, 540)))
        requests.post(url + "/api/vision/frame/ghat-cam", data=jpg.tobytes(), headers={"X-Worker-Token": token}).raise_for_status()
        ops = page("supervisor1")
        ops.goto(url + "/ops")
        card = ops.locator("article[id^='al-']").first
        card.wait_for(timeout=10_000)
        shot(ops, "07_control_room_density_alert")
        field = page("field1", PHONE)
        field.goto(url + "/field")
        card.locator("form.ack textarea").fill("Holding gate 2")
        card.locator("form.ack button").click()
        ops.wait_for_function("document.querySelector(\"article[id^='al-'] .acked\")?.textContent.includes('Holding gate 2')")
        card.locator("form.disp select").select_option("field1")
        card.locator("form.disp input").fill("Open gate 4")
        card.locator("form.disp button").click()
        shot(ops, "08_acknowledged_and_dispatched")
        field.locator("#tasks article", has_text="Open gate 4").wait_for(timeout=10_000)
        shot(field, "09_field_phone_task_received")
        hi = page("field1", PHONE, lang="hi")
        hi.goto(url + "/field")
        hi.locator("#tasks article").first.wait_for(timeout=10_000)
        hi.wait_for_function("/[\\u0900-\\u097F]/.test(document.body.innerText)")
        shot(hi, "10_field_phone_in_hindi")

        op = page("operator1", {"width": 720, "height": 90})
        op.goto(url + "/api/audit")
        shot(op, "11_operator_gets_403_on_audit_log")
        b.close()


if __name__ == "__main__":
    main()
