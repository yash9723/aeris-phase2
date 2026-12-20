"""R5.3 judge: Lighthouse on a 360 px phone for every page x language (en / te / hi), with real content on screen.

    python scripts/lighthouse_audit.py        # needs Node (npx fetches lighthouse) and a Chromium

A throwaway local server is seeded first: one critical alert (ack + dispatch forms), a camera frame (feed tile)
and a task sent to field1 (field task card). Per language one Chromium runs with --lang=<lang>, the way a phone
sets it; Playwright logs in and marks onboarding as seen, then Lighthouse audits through that same browser
(--port, --disable-storage-reset). Each report is checked for the te/hi string file actually loading.
Writes trimmed reports to evidence/lighthouse/<page>-<lang>.json and the scores to evidence/lighthouse/summary.json."""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.local_server import ROOT, local_server, login  # noqa: E402

OUT = os.path.join(ROOT, "evidence", "lighthouse")
PAGES = {"login": ("/login", None), "ops": ("/ops", "supervisor1"), "field": ("/field", "field1")}
LANGS = ("en", "te", "hi")
CATS = ("accessibility", "best-practices", "performance", "seo")
HEAVY = ("screenshot-thumbnails", "final-screenshot", "full-page-screenshot")   # base64 images: drop


def chromium():
    if os.environ.get("CHROME_PATH"):
        return os.environ["CHROME_PATH"]
    found = sorted(glob.glob(os.path.expanduser(r"~\AppData\Local\ms-playwright\chromium-*\chrome-win*\chrome.exe"))
                   + glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome"))
                   + glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/*.app/Contents/MacOS/*")))
    if not found:
        sys.exit("No Chromium found: set CHROME_PATH or run `python -m playwright install chromium`")
    return found[-1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def seed(url, pw, token):
    """What an operator sees mid-event: a critical zone on feed-B with its frame, and a task out to field1."""
    feed = json.load(open(os.path.join(ROOT, "config", "feeds.json"), encoding="utf-8"))["feeds"][1]
    zones = [dict(z, count=round(z["area_m2"] * d, 1), density=d) for z, d in zip(feed["zones"], (5.2, 2.1, 1.0))]
    hdr = {"X-Worker-Token": token}
    requests.post(url + "/api/vision/update", headers=hdr, timeout=10, json={
        "feed_id": feed["id"], "name": feed["name"], "captured_at": time.time(), "fps": 16, "count": sum(z["count"] for z in zones),
        "frame_w": 960, "frame_h": 540, "blur": True, "zones": zones}).raise_for_status()
    from eval.load_test import jpeg
    requests.post(f"{url}/api/vision/frame/{feed['id']}", data=jpeg(), headers=hdr, timeout=10).raise_for_status()
    sup = login(url, "supervisor1", pw)
    alert = sup.get(url + "/api/alerts?open=1", timeout=10).json()[0]
    sup.post(f"{url}/api/alerts/{alert['id']}/dispatch", json={"assignee": "field1", "text": "Hold the crowd at gate 4"},
             timeout=10).raise_for_status()


def lighthouse(url, port, out_path):
    cmd = [shutil.which("npx"), "--yes", "lighthouse@12", url, "--quiet", "--output=json", f"--output-path={out_path}",
           f"--port={port}", "--disable-storage-reset", f"--only-categories={','.join(CATS)}", "--form-factor=mobile",
           "--screenEmulation.mobile", "--screenEmulation.width=360", "--screenEmulation.height=780",
           "--screenEmulation.deviceScaleFactor=2"]
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if not os.path.exists(out_path):
        raise RuntimeError(f"lighthouse failed for {url}:\n{p.stderr[-1500:]}")
    with open(out_path, encoding="utf-8") as fh:
        rep = json.load(fh)
    for k in HEAVY:
        rep["audits"].pop(k, None)
    rep.pop("i18n", None)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rep, fh)
    return rep


def summarize(rep, lang):
    fails = [{"id": a["id"], "title": a["title"]} for ref in rep["categories"]["accessibility"]["auditRefs"]
             if ref["weight"] and (a := rep["audits"][ref["id"]])["score"] is not None and a["score"] < 1]
    urls = [i.get("url", "") for i in rep["audits"]["network-requests"]["details"]["items"]]
    return {c: round(rep["categories"][c]["score"] * 100) for c in CATS} | {
        "lang_file_loaded": True if lang == "en" else any(u.endswith(f"/static/i18n/{lang}.json") for u in urls),
        "a11y_failures": fails, "final_url": rep["finalDisplayedUrl"], "lighthouse": rep["lighthouseVersion"]}


def main():
    os.makedirs(OUT, exist_ok=True)
    results = {}
    with local_server() as (url, pw, token), sync_playwright() as pwr:
        seed(url, pw, token)
        jars = {u: [{"name": k, "value": v, "url": url} for k, v in login(url, u, pw).cookies.items()]
                for u in ("supervisor1", "field1")}
        for lang in LANGS:
            port = free_port()
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
                chrome = subprocess.Popen([chromium(), "--headless=new", f"--remote-debugging-port={port}",
                                           f"--user-data-dir={prof}", f"--lang={lang}", "--no-first-run",
                                           "--no-default-browser-check", "about:blank"],
                                          env={**os.environ, "LANGUAGE": lang})   # Linux ignores --lang; it reads LANGUAGE
                try:
                    for _ in range(50):
                        try:
                            requests.get(f"http://127.0.0.1:{port}/json/version", timeout=1)
                            break
                        except requests.RequestException:
                            time.sleep(0.2)
                    browser = pwr.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                    ctx = browser.contexts[0]
                    page = ctx.new_page()
                    page.goto(url + "/login")
                    page.evaluate("localStorage.setItem('aeris.onb', '1')")   # onboarding seen: audit the working screen
                    page.close()
                    for name, (path, user) in PAGES.items():
                        ctx.clear_cookies()
                        if user:
                            ctx.add_cookies(jars[user])
                        key = f"{name}-{lang}"
                        rep = lighthouse(url + path, port, os.path.join(OUT, key + ".json"))
                        results[key] = r = summarize(rep, lang)
                        print(f"{key:9} a11y {r['accessibility']:3}  best {r['best-practices']:3}  perf {r['performance']:3}  "
                              f"seo {r['seo']:3}  lang-file {r['lang_file_loaded']}  {r['final_url'].split('/', 3)[3]}  "
                              f"{' '.join(f['id'] for f in r['a11y_failures'])}", flush=True)
                    browser.close()
                finally:
                    chrome.terminate()
                    chrome.wait(10)
    summary = {"viewport": "360x780 @2x, mobile emulation, Lighthouse default mobile throttling",
               "state": "seeded: 1 critical alert with ack + dispatch forms, 1 feed tile, 1 task on field1's phone; "
                        "onboarding already seen; language from the browser (--lang)",
               "server": "local, throwaway database", "runs": results,
               "min": {c: min(r[c] for r in results.values()) for c in CATS},
               "all_languages_loaded": all(r["lang_file_loaded"] for r in results.values())}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1, ensure_ascii=False)
    print("min:", summary["min"], " all languages loaded:", summary["all_languages_loaded"])


if __name__ == "__main__":
    main()
