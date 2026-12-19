"""The Phase 1 drone portal in a real browser: log in through login.html, then every one of the 60
drone stations (MAX_DRONE_SLOTS) is on the dashboard and in the admin analytics.
Starts its own server on a free port with a temporary database. Skips if Playwright/Chromium is missing."""
import os
import socket
import subprocess
import sys
import time

import pytest
import requests

sync_api = pytest.importorskip("playwright.sync_api")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DESK = {"width": 1440, "height": 900}
STATIONS = 60


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, AERIS_DB=str(tmp_path_factory.mktemp("e2e") / "e2e.db"), AERIS_NO_MEDIAMTX="1")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "lite_server:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            if requests.get(url + "/health", timeout=1).ok:
                break
        except requests.RequestException:
            time.sleep(0.5)
    else:
        proc.kill()
        pytest.fail("server did not start")
    yield url
    proc.terminate()
    proc.wait(10)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:                      # browser binary not installed
            pytest.skip(f"chromium unavailable: {e}")
        yield b
        b.close()


def login(browser, url, user, redirect="/"):
    page = browser.new_context(viewport=DESK).new_page()
    page.goto(f"{url}/login?redirect={redirect}")
    page.fill("#username", user)
    page.fill("#password", os.environ["DEMO_PASSWORD"])
    page.click("#loginForm button[type=submit]")
    page.wait_for_url(url + redirect)
    return page


DRONE_TILES = "[...document.querySelectorAll('*')].filter(e => /^DRONE \\d+$/.test((e.childNodes[0]?.textContent || '').trim())).length"


def test_dashboard_shows_all_60_drone_stations(server, browser):
    page = login(browser, server, "supervisor1")
    page.wait_for_function(f"{DRONE_TILES} >= {STATIONS}", timeout=15000)
    assert page.evaluate(DRONE_TILES) == STATIONS
    page.context.close()


def test_admin_analytics_counts_all_60_stations(server, browser):
    page = login(browser, server, "admin1", "/admin")
    page.get_by_role("button", name="Drone Analytics").click()
    page.wait_for_function("document.getElementById('kpi-total-stations')?.textContent.includes('60 PS Stations')", timeout=15000)
    rows = page.evaluate("[...document.querySelectorAll('tbody tr')].filter(r => r.offsetParent && /DRONE \\d+/.test(r.textContent)).length")
    assert rows == STATIONS
    page.context.close()
