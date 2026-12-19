"""Submission screenshots from a real run: GPU vision worker on the 3 demo feeds + a labelled drill surge.

    python scripts/capture_screenshots.py     # ~4 min; writes screenshots/NN_name.png

Throwaway server and database, fictional demo users; the demo password never appears on screen.
The drill adds synthetic people to Ghat B steps (B1) only, and is marked DRILL on screen and in the API."""
import os
import subprocess
import sys
import time

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.local_server import ROOT, local_server, login  # noqa: E402

OUT = os.path.join(ROOT, "screenshots")
DESK, PHONE = {"width": 1440, "height": 900}, {"width": 360, "height": 780}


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
    with local_server() as (url, pw, token), sync_playwright() as p:
        env = dict(os.environ, AERIS_SERVER=url, WORKER_TOKEN=token)
        worker = subprocess.Popen([sys.executable, "vision_worker.py", "--drill", "feed-B:B1", "--drill-minutes", "2.5"],
                                  cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            sup = login(url, "supervisor1", pw)
            wait(lambda: len(sup.get(url + "/api/feeds").json()) >= 3, "3 feeds online")
            b = p.chromium.launch()
            cookies = {}  # one login per user: /login allows 5 a minute (R4.2), and this script is no exception


            def page(user, size, lang="en", onboarded=True):
                ctx = b.new_context(viewport=size, locale=lang, service_workers="block", device_scale_factor=1)
                if user:
                    if user not in cookies:
                        cookies[user] = sup.cookies if user == "supervisor1" else login(url, user, pw).cookies
                    ctx.add_cookies([{"name": k, "value": v, "url": url} for k, v in cookies[user].items()])
                if onboarded:
                    ctx.add_init_script("localStorage.setItem('aeris.onb', '1')")
                return ctx.new_page()

            def shot(pg, name, full=False):
                pg.wait_for_timeout(1200)
                for attempt in range(4):        # a live tile painted black is a bug, not a picture: report it, retry
                    png = pg.screenshot(full_page=full)
                    gray = cv2.imdecode(np.frombuffer(png, np.uint8), 0)
                    black = []
                    for i, t in enumerate(pg.locator("#tiles img:not([hidden])").all()):
                        b = t.bounding_box()
                        if b and b["width"] > 10:
                            y0, x0 = max(int(b["y"]), 0), max(int(b["x"]), 0)
                            crop = gray[y0:int(b["y"] + b["height"]), x0:int(b["x"] + b["width"])]
                            if crop.size > 100 and crop.mean() < 8:
                                black.append(i)
                    if not black:
                        break
                    print(f"black tile {black} in {name} (attempt {attempt + 1})", flush=True)
                    pg.wait_for_timeout(500)
                with open(os.path.join(OUT, name + ".png"), "wb") as fh:
                    fh.write(png)
                print("saved", name, flush=True)

            pg = page(None, PHONE)
            pg.goto(url + "/login")
            shot(pg, "01_login_phone_en")
            pg = page("supervisor1", DESK, onboarded=False)
            pg.goto(url + "/ops")
            pg.wait_for_function("document.querySelector('#onb').open")
            shot(pg, "02_onboarding_step1")

            desk = page("supervisor1", DESK)
            desk.goto(url + "/ops")
            desk.wait_for_function("document.querySelectorAll('#tiles article img:not([hidden])').length >= 3 && "
                                   "[...document.querySelectorAll('#tiles article img:not([hidden])')].every(i => i.naturalWidth > 0)")
            shot(desk, "03_grid_3_live_feeds_desktop")
            fa = wait(lambda: [a for a in sup.get(url + "/api/alerts?open=1").json() if a.get("kind") == "forecast"],
                      "forecast alert")
            print("forecast alert", fa[0]["zone"], flush=True)
            shot(desk, "04_forecast_alert_before_limit")
            wait(lambda: [a for a in sup.get(url + "/api/alerts?open=1").json() if a["level"] in ("warning", "critical")
                          and a.get("kind") != "forecast"], "density alert")
            shot(desk, "05_density_alert_raised")

            card = desk.locator("#alerts article").first
            card.locator("form.ack textarea").fill("Holding pilgrims at gate 2, opening gate 4")
            card.locator("form.ack button").click()
            desk.wait_for_timeout(800)
            field = page("field1", PHONE)
            field.goto(url + "/field")
            card.locator("form.disp select").select_option("field1")
            card.locator("form.disp input").fill("Open gate 4 and guide pilgrims to Ghat A")
            card.locator("form.disp button").click()
            field.locator("#tasks article").first.wait_for(timeout=10_000)
            shot(desk, "06_acknowledged_with_note_and_dispatched")
            shot(field, "07_field_phone_task_received")

            for lang in ("te", "hi"):
                ph = page("operator1", PHONE, lang)
                ph.goto(url + "/ops")
                ph.wait_for_function("document.querySelector('#tiles article img:not([hidden])')?.naturalWidth > 0")
                shot(ph, f"08_ops_phone_{lang}")
                fp = page("field2", PHONE, lang)
                fp.goto(url + "/field")
                shot(fp, f"09_field_phone_{lang}")

            desk.goto(url + "/ops#report")
            desk.wait_for_function("document.querySelector('#peaks table')")
            shot(desk, "10_event_report_peaks_and_alert_times", full=True)
            adm = page("admin1", DESK)
            adm.goto(url + "/ops#audit")
            adm.wait_for_function("document.querySelector('#audit table')")
            shot(adm, "11_admin_audit_log")
            adm.goto(url + "/ops#proof")
            adm.wait_for_function("document.querySelector('#proof table')")
            shot(adm, "12_admin_proof_page", full=True)
            op = page("operator1", {"width": 720, "height": 90})
            op.goto(url + "/api/audit")
            shot(op, "13_operator_gets_403_on_audit_log")
            b.close()
        finally:
            worker.terminate()
            worker.wait(15)


if __name__ == "__main__":
    main()
