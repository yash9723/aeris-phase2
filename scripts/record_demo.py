"""3-minute Phase-2 demo video from a real run: dist/HWA26-FGDS_demo.mp4.

    python scripts/record_demo.py --intro <team video.mp4>     # ~8 min; Windows (offline voice), GPU worker, ffmpeg

Same setup as scripts/capture_screenshots.py: throwaway server and database, fictional demo users, the real GPU
worker on the 3 demo feeds, and a drill that adds synthetic people to Ghat B steps (B1) only, labelled DRILL.
Each part is captioned with its requirement ID and narrated by the offline Windows voice (System.Speech).
The demo password never appears on screen. Optional --intro: the team's own opening (problem + presenter) is cut
from that video and put first."""
import argparse
import json
import re
import os
import subprocess
import sys
import time
import wave

import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.capture_screenshots import LIVE, wait  # noqa: E402
from scripts.local_server import ROOT, local_server, login  # noqa: E402

OUT = os.path.join(ROOT, "dist", "demo_build")
FINAL = os.path.join(ROOT, "dist", "HWA26-FGDS_demo.mp4")
W, H = 1280, 720
PHONE = {"width": 360, "height": 780}
ZOOM = "document.body.style.zoom = '0.6'"   # all 3 feeds on one 720p screen
INTRO_CUTS = [(0.0, 19.1), (20.5, 25.0), (28.2, 36.6)]   # cold open (Pushkar Ghat 2015), presenter intro

# part: (narration, [(fraction of the part, caption), ...])
PARTS = {
    "r1": ("This is the AERIS control room, running live. The vision worker counts three drone feeds at once, at "
           "seventeen frames per second per feed on a laptop GPU. Every tile shows the density heat map, the zones "
           "with their capacity, optical flow arrows, and the count and alert level.",
           [(0, "R1 · Multi-feed crowd counting: 3 live drone feeds in one grid"),
            (0.4, "R1 · Density heat map, zones with capacity, flow arrows on every feed"),
            (0.7, "R1 · Count + alert level on each tile · 17 fps per feed, RTX 4060 laptop (evidence/perf.csv)")]),
    "r2": ("Accuracy is measured on ShanghaiTech: mean absolute error eleven point nine seven on part B. Every zone is "
           "forecast five and ten minutes ahead. In this labelled drill the forecast crosses the safe density, so an "
           "alert fires before the limit is reached.",
           [(0, "R2 · Count MAE on ShanghaiTech: B 11.97, A 73.5 (evidence/mae.json)"),
            (0.45, "R2 · 5 and 10 min forecast per zone · forecast alert before the safe density is crossed"),
            (0.8, "R2 · DRILL: synthetic people added to Ghat B steps only, labelled on screen and in the API")]),
    "r3": ("The supervisor acknowledges the alert with an action note and dispatches a task. It reaches the field "
           "volunteer's phone in under a second, with vibration and a spoken cue. Unacknowledged alerts repeat every "
           "two minutes.",
           [(0, "R3 · Acknowledge each alert with an action note"),
            (0.4, "R3 · Dispatch: the task reaches the field phone in under 1 s (spec 10 s)"),
            (0.75, "R3 · Unacknowledged alerts repeat every 2 minutes")]),
    "r3b": ("The event report lists the peak count of every zone and the time of each alert. Faces are blurred on "
            "every frame, and there is no face recognition.",
            [(0, "R3 · Event report: peak count per zone and the time of each alert"),
             (0.55, "R3 · Faces blurred (YuNet detection only) · no face recognition anywhere")]),
    "r4": ("Security. Every request checks the role. An operator asking for the audit log gets four oh three, and "
           "repeated wrong sign-ins get four twenty nine.",
           [(0, "R4 · operator → GET /api/audit → 403 Forbidden (every route × role tested)"),
            (0.5, "R4 · Login flood → 429 Too Many Requests · passwords bcrypt, secrets only in .env")]),
    "r4b": ("The admin sees the audit log, with the acknowledgement we just made: user, time and action.",
            [(0, "R4 · admin → audit log: user, time and action of every critical action")]),
    "r5": ("For event and venue staff, every screen works in English, Telugu and Hindi. The control room switches to "
           "Telugu, the phone shows Hindi at three hundred sixty pixels with no sideways scrolling, and alerts use "
           "icons, colours, a buzzer and voice. The four step onboarding replays from Help.",
           [(0, "R5 · Language switch: English · తెలుగు · हिन्दी, no hard-coded English"),
            (0.4, "R5 · 360 px phone, no sideways scrolling · Lighthouse accessibility 100"),
            (0.7, "R5 · Icons, colours, buzzer + voice · 4-step onboarding (max 5), replayable from Help")]),
    "nfr": ("One command sets it all up: python scripts slash setup dot py, proven from a fresh clone. Over two "
            "hundred ninety automated tests pass, with seventy one percent coverage and a browser end to end test. "
            "Under load, alerts arrive in under a tenth of a second. Every check, with its evidence, is in "
            "EVIDENCE dot M D.",
            [(0, "NFR · One-command setup, alert < 5 s, tests with coverage, end-to-end test")]),
}


def say(text, wav):
    script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$s.SelectVoice('Microsoft Zira Desktop'); $s.Rate = 0; $s.SetOutputToWaveFile($env:WAV); "
              "$s.Speak($env:TXT); $s.Dispose()")
    subprocess.check_call(["powershell", "-NoProfile", "-Command", script], env=dict(os.environ, WAV=wav, TXT=text))
    with wave.open(wav) as w:
        return w.getnframes() / w.getframerate()


CAPTION = """window.__cap = t => { let d = document.getElementById('democap');
  if (!d) { d = document.createElement('div'); d.id = 'democap'; document.documentElement.appendChild(d);
    d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;padding:12px 22px;' +
      'background:rgba(6,10,18,.92);color:#fff;font:600 22px system-ui,Segoe UI,sans-serif;border-top:3px solid #22c55e'; }
  d.textContent = t; };
window.__panel = lines => { let d = document.getElementById('demopanel');
  if (!d) { d = document.createElement('div'); d.id = 'demopanel'; document.documentElement.appendChild(d);
    d.style.cssText = 'position:fixed;left:50%;top:40%;transform:translate(-50%,-50%);z-index:2147483646;' +
      'background:#0b1220;color:#e5e7eb;font:500 28px Consolas,monospace;padding:26px 34px;border-radius:14px;' +
      'box-shadow:0 10px 40px rgba(0,0,0,.6);border:2px solid #334155;white-space:pre'; }
  d.textContent = lines.join('\\n'); };"""


class Recorder:
    def __init__(self, browser, url, pw, clips):
        self.b, self.url, self.pw, self.clips, self.jars = browser, url, pw, clips, {}

    def page(self, name, user, size=None, lang="en"):
        size = size or {"width": W, "height": H}
        ctx = self.b.new_context(viewport=size, device_scale_factor=1, service_workers="block",
                                 record_video_dir=os.path.join(OUT, name), record_video_size=size)
        ctx.add_init_script(f"localStorage.setItem('aeris.lang', '{lang}'); localStorage.setItem('aeris.onb', '1');"
                            + CAPTION)
        if user:
            if user not in self.jars:
                self.jars[user] = login(self.url, user, self.pw).cookies.items()
            ctx.add_cookies([{"name": k, "value": v, "url": self.url} for k, v in self.jars[user]])
        pg = ctx.new_page()
        pg.t0 = time.time()
        return pg

    def play(self, part, pages, steps=()):
        """Hold the part as long as its narration, update captions on time and run steps (fraction, fn)."""
        clip = self.clips[part]
        dur, caps = clip["dur"] + 0.8, PARTS[part][1]
        start = time.time()
        clip["offsets"] = [start - pg.t0 for pg in pages]
        todo = sorted([(f, lambda c=c: pages[0].evaluate("t => window.__cap(t)", c)) for f, c in caps] + list(steps),
                      key=lambda x: x[0])
        for f, fn in todo:
            time.sleep(max(0.0, start + f * dur - time.time()))
            try:
                fn()
            except Exception as e:   # a missed step must not lose the take; it shows in the review
                print(f"{part}: step failed: {e}", flush=True)
        time.sleep(max(0.0, start + dur - time.time()))
        for pg in pages:
            pg.context.close()
        clip["videos"] = [pg.video.path() for pg in pages]


def ff(*args):
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", *args])


ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"]


def assemble(clips, intro):
    parts = []
    if intro:
        for i, (a, b) in enumerate(INTRO_CUTS):
            p = os.path.join(OUT, f"intro{i}.mp4")
            ff("-ss", str(a), "-to", str(b), "-i", intro, "-vf", f"scale={W}:{H},fps=30",
               "-af", f"afade=t=in:d=0.15,afade=t=out:st={b - a - 0.25}:d=0.25", *ENC, p)
            parts.append(p)
    for name in PARTS:
        c = clips[name]
        p = os.path.join(OUT, f"{name}.mp4")
        ins = []
        for v, off in zip(c["videos"], c["offsets"]):
            ins += ["-ss", f"{off:.2f}", "-i", v]
        n = len(c["videos"])
        if n == 1:
            vf = f"[0:v]scale={W}:{H},fps=30,tpad=stop_mode=clone:stop_duration=3[v]"
        else:   # control room on the left, phone on the right
            vf = (f"color=c=0x0b1220:s={W}x{H}:r=30[bg];[0:v]scale=1000:{H}[a];[1:v]scale=-2:{H - 60}[b];"
                  f"[bg][a]overlay=0:0[c];[c][b]overlay=1000+(280-w)/2:30:shortest=1,"
                  f"tpad=stop_mode=clone:stop_duration=3[v]")
        ff(*ins, "-i", c["wav"], "-filter_complex", f"{vf};[{n}:a]apad[a]", "-map", "[v]", "-map", "[a]",
           "-t", f"{c['dur'] + 0.8:.2f}", *ENC, p)
        parts.append(p)
    lst = os.path.join(OUT, "parts.txt")
    with open(lst, "w") as fh:
        fh.writelines(f"file '{p.replace(os.sep, '/')}'\n" for p in parts)
    ff("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", FINAL)


def nfr_card():
    ev = lambda f: json.load(open(os.path.join(ROOT, "evidence", f), encoding="utf-8"))
    tr, cov, sc, proof = ev("test_results.json"), ev("coverage.json"), ev("setup_check.json"), ev("proof.json")
    m = {c["id"]: c["measured"] for c in proof["checks"]}
    rows = [("$ python scripts/setup.py", f"fresh clone of {sc['commit'][:7]}: /login answers 200 "
             f"(also: python run.py, python run.py --docker)"),
            ("$ python -m pytest --cov", f"{tr['passed']} passed, {tr['failed']} failed, {tr['skipped']} skipped · "
             f"coverage {cov['totals']['percent_covered']:.1f}% of src/ + vision_worker (spec 60%)"),
            ("Alert within 5 s", "under load, alert p95 " + " / ".join(f"{float(x):.3f} s" for x in
                                  re.findall(r"alert p95 ([\d.]+) s", m["NFR.1b"])) + " at 3 / 10 / 20 feeds, 0 lost (spec 5 s)"),
            ("End-to-end test", "real browser: alert → ack → dispatch → 360 px phone (tests/test_e2e_browser.py)"),
            ("Proof", f"EVIDENCE.md · {proof['passed']}/{proof['total']} checks pass, in the official wording")]
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")
    body = "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td></tr>" for a, b in rows)
    return f"""<html><body style="margin:0;background:#0b1220;color:#e5e7eb;font-family:Segoe UI,system-ui">
<div style="padding:40px 52px"><div style="color:#22c55e;font:700 18px Consolas">NFR · PERFORMANCE, TESTS, ONE-COMMAND SETUP</div>
<h1 style="font-size:38px;margin:8px 0 22px">Measured, not claimed</h1>
<table style="border-collapse:collapse;font-size:20px;width:100%">{body}</table>
<p style="color:#94a3b8;font-size:16px;margin-top:20px">Read from evidence/*.json of this commit at recording time.</p></div>
<style>td{{padding:12px 14px;border-bottom:1px solid #1f2937;vertical-align:top}} td:first-child{{font-family:Consolas;color:#93c5fd;white-space:nowrap}}</style>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--intro", help="team video to cut the opening from")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    clips = {}
    for name, (text, _) in PARTS.items():
        wav = os.path.join(OUT, f"{name}.wav")
        clips[name] = {"wav": wav, "dur": say(text, wav)}
        print(f"{name}: {clips[name]['dur']:.1f} s narration", flush=True)
    print(f"total narration {sum(c['dur'] + 0.8 for c in clips.values()):.1f} s", flush=True)
    with local_server() as (url, pw, token), sync_playwright() as p:
        rec = Recorder(p.chromium.launch(), url, pw, clips)
        for u in ("supervisor1", "field1", "admin1", "operator1"):   # sign in before the 429 demo uses up the limit
            rec.jars[u] = login(url, u, pw).cookies.items()
        worker = subprocess.Popen([sys.executable, "vision_worker.py", "--drill", "feed-B:B1", "--drill-minutes", "2.5"],
                                  cwd=ROOT, env=dict(os.environ, AERIS_SERVER=url, WORKER_TOKEN=token),
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            api = requests.Session()
            api.cookies.update(dict(rec.jars["supervisor1"]))
            alerts = lambda: api.get(url + "/api/alerts?open=1").json()

            ops = rec.page("r1", "supervisor1")
            ops.goto(url + "/ops")
            ops.wait_for_function(LIVE, timeout=180_000)
            ops.evaluate(ZOOM)
            rec.play("r1", [ops])

            wait(lambda: [x for x in alerts() if x.get("kind") == "forecast"], "forecast alert")
            adm = rec.page("r2", "admin1")
            adm.goto(url + "/ops#proof")
            adm.wait_for_function("document.querySelector('#proof table')")
            adm.evaluate("[...document.querySelectorAll('#proof tr')].find(r => r.textContent.includes('R2.1'))"
                         "?.scrollIntoView({block: 'center'})")
            rec.play("r2", [adm], [(0.42, lambda: adm.evaluate("location.hash = '#feeds'; " + ZOOM))])

            wait(lambda: [x for x in alerts() if x["level"] in ("warning", "critical") and x.get("kind") != "forecast"],
                 "density alert")
            sup = rec.page("r3", "supervisor1", {"width": 1000, "height": H})
            sup.goto(url + "/ops")
            sup.wait_for_function(LIVE, timeout=60_000)
            field = rec.page("r3", "field1", PHONE)
            field.goto(url + "/field")
            field.locator("#sound").click()
            card = sup.locator("#alerts article").first

            def ack():
                card.locator("form.ack textarea").type("Holding pilgrims at gate 2, opening gate 4", delay=25)
                card.locator("form.ack button").click()

            def dispatch():
                card.locator("form.disp select").select_option("field1")
                card.locator("form.disp input").type("Open gate 4, guide pilgrims to Ghat A", delay=25)
                card.locator("form.disp button").click()
            rec.play("r3", [sup, field], [(0.05, ack), (0.38, dispatch)])

            rep = rec.page("r3b", "supervisor1")
            rep.goto(url + "/ops#report")
            rep.wait_for_function("document.querySelector('#peaks table')")
            rec.play("r3b", [rep], [(0.5, lambda: rep.evaluate("document.getElementById('timeline').scrollIntoView()"))])

            op = rec.page("r4", "operator1")
            op.goto(url + "/ops")

            def denied():
                s = op.evaluate("fetch('/api/audit').then(r => r.status)")
                op.evaluate("l => window.__panel(l)", ["signed in as operator1", "GET /api/audit", f"→ {s} Forbidden"])

            def flood():
                codes = op.evaluate("""async () => { const out = [];
                  for (let i = 0; i < 7; i++) out.push((await fetch('/login', {method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({username: 'intruder', password: 'wrong-' + i})})).status);
                  return out; }""")
                op.evaluate("l => window.__panel(l)", ["POST /login × 7, wrong password", "→ " + " ".join(map(str, codes))])
            rec.play("r4", [op], [(0.02, denied), (0.32, flood)])

            aud = rec.page("r4b", "admin1")
            aud.goto(url + "/ops#audit")
            aud.wait_for_function("document.querySelector('#audit table')")
            rec.play("r4b", [aud])

            te = rec.page("r5", "supervisor1", {"width": 1000, "height": H})
            te.goto(url + "/ops")
            te.wait_for_function(LIVE, timeout=60_000)
            hi = rec.page("r5", "field1", PHONE, lang="hi")
            hi.goto(url + "/field")
            rec.play("r5", [te, hi], [(0.08, lambda: te.locator("#lang").select_option("te")),
                                      (0.66, lambda: te.locator("#help").click()),
                                      (0.84, lambda: te.locator("#onb-next").click())])

            nfr = rec.page("nfr", None)
            nfr.set_content(nfr_card())
            rec.play("nfr", [nfr])
        finally:
            worker.terminate()
            worker.wait(15)
    with open(os.path.join(OUT, "clips.json"), "w") as fh:
        json.dump(clips, fh, indent=1, default=str)
    assemble(clips, a.intro)
    print("wrote", FINAL)


if __name__ == "__main__":
    main()
