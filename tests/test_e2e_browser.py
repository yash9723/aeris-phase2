"""NFR.3 end-to-end, in a real browser at 360 px: supervisor and field phone side by side.

alert raised by the vision API -> card on the control room -> ack with a note -> dispatch ->
task arrives on the field phone (<10 s) -> done -> language switch -> no sideways scrolling.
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
PHONE = {"width": 360, "height": 780}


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


def login(browser, url, user):
    ctx = browser.new_context(viewport=PHONE, service_workers="block")
    page = ctx.new_page()
    page.goto(url + "/login")
    page.fill("#u", user)
    page.fill("#p", os.environ["DEMO_PASSWORD"])
    page.click("#f button")
    page.wait_for_url("**/" + ("field" if user.startswith("field") else "ops") + "*")
    return page


def no_sideways_scroll(page):
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.req("R3.2")
@pytest.mark.req("R5.3")
@pytest.mark.req("NFR.3")
def test_alert_ack_dispatch_reaches_phone_in_browser(server, browser):
    sup = login(browser, server, "supervisor1")
    sup.wait_for_function("document.querySelector('#onb').open", timeout=5000)   # first visit: onboarding
    for _ in range(3):
        sup.click("#onb-next")
    assert "4" in sup.inner_text("#onb-n")                                  # 4 steps (spec: at most 5)
    sup.click("#onb-next")
    assert not sup.locator("#onb").evaluate("d => d.open")

    field = login(browser, server, "field1")

    r = requests.post(server + "/api/vision/update", headers={"X-Worker-Token": os.environ["WORKER_TOKEN"]}, json={
        "feed_id": "e2e", "name": "E2E feed", "captured_at": time.time(), "fps": 16, "count": 520, "frame_w": 960,
        "frame_h": 540, "blur": True,
        "zones": [{"id": "B1", "name": "Ghat steps", "count": 520, "density": 5.2, "area_m2": 100, "safe": 3.5}]})
    assert r.ok
    card = sup.locator("article[id^='al-']").first
    card.wait_for(timeout=5000)                                              # NFR.1: alert on screen < 5 s
    card.locator("form.ack textarea").fill("Holding gate 2")
    card.locator("form.ack button").click()
    sup.wait_for_function("document.querySelector(\"article[id^='al-'] .acked\").textContent.includes('Holding gate 2')")

    card.locator("form.disp select").select_option("field1")
    card.locator("form.disp input").fill("Open gate 4")
    t0 = time.monotonic()
    card.locator("form.disp button").click()
    task = field.locator("#tasks article", has_text="Open gate 4")
    task.wait_for(timeout=10_000)                                            # R3.2: on the phone < 10 s
    assert time.monotonic() - t0 < 10
    task.locator("button.done").click()
    field.wait_for_function("document.querySelector('#tasks button.done').disabled")

    sup.select_option("#lang", "te")
    sup.wait_for_function("/[\\u0C00-\\u0C7F]/.test(document.body.innerText)")   # Telugu on screen
    assert no_sideways_scroll(sup) and no_sideways_scroll(field)            # R5.3: usable at 360 px


@pytest.mark.req("R5.2")
def test_alarm_waiting_at_page_load_plays_on_first_tap(server, browser):
    """Browsers block sound/speech/vibration before the first tap; a task already waiting must not be lost."""
    r = requests.post(server + "/api/vision/update", headers={"X-Worker-Token": os.environ["WORKER_TOKEN"]}, json={
        "feed_id": "e2e-held", "name": "Held", "captured_at": time.time(), "fps": 16, "count": 600, "frame_w": 960,
        "frame_h": 540, "blur": True,
        "zones": [{"id": "H1", "name": "Bridge", "count": 600, "density": 6.0, "area_m2": 100, "safe": 3.5}]})
    assert r.ok
    sup = requests.Session()
    sup.post(server + "/login", json={"username": "supervisor1", "password": os.environ["DEMO_PASSWORD"]}).raise_for_status()
    alert = next(a for a in sup.get(server + "/api/alerts?open=1").json() if a["camera_id"] == "e2e-held")
    sup.post(f"{server}/api/alerts/{alert['id']}/dispatch", json={"assignee": "field2", "text": "Close bridge"}).raise_for_status()

    ctx = browser.new_context(viewport=PHONE, service_workers="block")
    # Automated Chromium reports the page as already activated, so emulate a real phone: no activation until a tap.
    # (Real Chrome blocks the pre-tap alarm; scripts/lighthouse_audit.py saw it as a console error before the fix.)
    ctx.add_init_script("""window.__spoke = 0; speechSynthesis.speak = () => { window.__spoke++; };
        let active = false; addEventListener("pointerdown", () => { active = true; }, true);
        Object.defineProperty(Navigator.prototype, "userActivation",
            { get: () => ({ get hasBeenActive() { return active; }, get isActive() { return active; } }) });""")
    page = ctx.new_page()
    page.goto(server + "/login")
    page.fill("#u", "field2")
    page.fill("#p", os.environ["DEMO_PASSWORD"])
    page.click("#f button")
    page.wait_for_url("**/field*")
    page = ctx.new_page()                       # reopened from the home-screen icon: a fresh page, no tap yet
    page.goto(server + "/field")
    page.locator("#tasks article", has_text="Close bridge").wait_for(timeout=10_000)
    page.wait_for_timeout(500)
    spoke_before = page.evaluate("window.__spoke")
    page.mouse.click(180, 700)                                              # the user's first tap anywhere
    page.wait_for_function("window.__spoke > 0", timeout=3000)
    assert spoke_before == 0                                                # nothing was spoken into the void


@pytest.mark.req("R1.4")
def test_control_room_shows_feeds_as_a_grid(server, browser):
    import cv2
    ok, img = cv2.imencode(".jpg", cv2.resize(cv2.imread(os.path.join(ROOT, "static", "field", "icon-512.png")), (960, 540)))
    hdr = {"X-Worker-Token": os.environ["WORKER_TOKEN"]}
    for i in range(3):
        fid = f"grid-{i}"
        requests.post(server + "/api/vision/update", headers=hdr, json={
            "feed_id": fid, "name": f"Grid {i}", "captured_at": time.time(), "fps": 16, "count": 120 + i, "frame_w": 960,
            "frame_h": 540, "blur": True,
            "zones": [{"id": "Z1", "name": "Steps", "count": 120 + i, "density": 1.2, "area_m2": 100, "safe": 3.5}]}).raise_for_status()
        requests.post(f"{server}/api/vision/frame/{fid}", data=img.tobytes(), headers=hdr).raise_for_status()
    page = login(browser, server, "operator1")
    page.evaluate("localStorage.setItem('aeris.onb', '1')")
    for width, min_cols, max_cols in ((1440, 2, 9), (360, 1, 1)):
        page.set_viewport_size({"width": width, "height": 900})
        page.reload()
        page.wait_for_function("""[0,1,2].every(i => { const im = document.querySelector('#tile-grid-' + i + ' img');
                                   return im && im.naturalWidth > 0; })""", timeout=10_000)
        tiles = page.evaluate("""[0,1,2].map(i => { const t = document.querySelector('#tile-grid-' + i), r = t.getBoundingClientRect();
                                  return {x: Math.round(r.left), text: t.innerText}; })""")
        cols = len({t["x"] for t in tiles})
        assert min_cols <= cols <= max_cols, (width, cols)
        assert all("Steps" in t["text"] for t in tiles)                       # zone rows with counts in every tile
    # a frame fetch that fails (server busy, Wi-Fi blip) must keep the last good picture, not blank the tile
    page.route("**/frame.jpg*", lambda route: route.abort())
    page.wait_for_timeout(2500)
    assert page.evaluate("[0,1,2].every(i => document.querySelector('#tile-grid-' + i + ' img:not([hidden])').naturalWidth > 0)")
