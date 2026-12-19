"""Submission screenshots of the Phase 1 drone portal from a real server run.

    python scripts/capture_screenshots.py     # ~1 min; writes screenshots/NN_name.png

Throwaway server and database, fictional demo users; the demo password never appears on screen.
Without MediaMTX and live drones every station shows "Waiting for drone camera stream", as it would on site."""
import os
import re
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.local_server import ROOT, local_server, login  # noqa: E402

OUT = os.path.join(ROOT, "screenshots")
DESK = {"width": 1440, "height": 900}
STATIONS = 60
TILES = "[...document.querySelectorAll('*')].filter(e => /^DRONE \\d+$/.test((e.childNodes[0]?.textContent || '').trim())).length"


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):                      # old shots of pages that no longer exist must not linger
        if f.endswith(".png"):
            os.remove(os.path.join(OUT, f))
    with local_server() as (url, pw, _), sync_playwright() as p:
        b = p.chromium.launch()

        def page(user, size=DESK):
            ctx = b.new_context(viewport=size, device_scale_factor=1)
            if user:
                ctx.add_cookies([{"name": k, "value": v, "url": url} for k, v in login(url, user, pw).cookies.items()])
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

        op = page("operator1", {"width": 720, "height": 90})
        op.goto(url + "/api/audit")
        shot(op, "06_operator_gets_403_on_audit_log")
        b.close()


if __name__ == "__main__":
    main()
