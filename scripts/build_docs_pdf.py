"""HWA26-FGDS_docs.pdf for the submission: the README (with its architecture diagram), the proof table, the load test
and the live-run screenshots, printed by Chromium. Every number comes from evidence/, never typed by hand.

    npm install                        # marked + mermaid (package.json), once
    python scripts/build_docs_pdf.py   # -> dist/HWA26-FGDS_docs.pdf
"""
import html
import json
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evidence"
SHOTS = {  # file -> caption (the demo order)
    "03_grid_3_live_feeds_desktop": "R1: three live feeds at once, density heat map, zones with live count and capacity, faces blurred.",
    "04_forecast_alert_before_limit": "R2: forecast alert on Ghat steps while its density is still below the 3.5/m² limit.",
    "05_density_alert_raised": "R3: the limit is crossed; the alert repeats every 2 min until acknowledged.",
    "06_acknowledged_with_note_and_dispatched": "R3: acknowledged with a note, task sent to a field volunteer, delivery time shown.",
    "07_field_phone_task_received": "R3/R5: the task on the field phone (360 px), with sound, voice and vibration.",
    "08_ops_phone_te": "R5: control room on a 360 px phone in Telugu.",
    "09_field_phone_hi": "R5: field app in Hindi.",
    "10_event_report_peaks_and_alert_times": "R3: event report, peak per zone and the time of every alert.",
    "11_admin_audit_log": "R4: append-only audit log, admin only.",
    "13_operator_gets_403_on_audit_log": "R4: an operator asking for the audit log gets 403.",
    "02_onboarding_step1": "R5: 4-step onboarding, replayable from Help.",
    "12_admin_proof_page": "The admin /proof page: every requirement with its measured result.",
}


def proof_section():
    p = json.loads((EV / "proof.json").read_text(encoding="utf-8"))
    rows = "".join(f"<tr><td><b>{c['id']}</b> {html.escape(c['title'])}</td><td class={'ok' if c['passed'] else 'bad'}>"
                   f"{'PASS' if c['passed'] else 'FAIL'}</td><td>{html.escape(c['measured'])}</td>"
                   f"<td><code>{html.escape(c['evidence'])}</code></td></tr>" for c in p["checks"])
    return (f"<h1 class=pb>Evidence: every requirement, measured</h1><p>Generated {p['generated_at']} by "
            f"<code>scripts/build_proof.py</code>: <b>{p['passed']}/{p['total']} checks pass</b>. Rows marked SIMULATED "
            f"use a labelled simulation.</p><table><tr><th>Check</th><th></th><th>Measured</th><th>Evidence</th></tr>{rows}</table>")


def load_section():
    lt = json.loads((EV / "load_test.json").read_text(encoding="utf-8"))
    rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{s['ingest_hz_per_feed']} Hz</td><td>{s['bound_by'] or 'full rate'}</td>"
        f"<td>{s['cpu_percent_avg']['server']} %</td><td>{s['alert_s']['p50']} / {s['alert_s']['p95']} s</td>"
        f"<td>{s['alert_s']['lost']}</td><td>{s['tile_fps_per_screen_tile']}</td></tr>"
        for name, s in lt["stages"].items())
    return ("<h2>Load test (one server worker, same laptop)</h2><table><tr><th>Stage</th><th>Ingest per feed (16 Hz sent)</th>"
            "<th>Limited by</th><th>Server CPU</th><th>Alert p50 / p95</th><th>Alerts lost</th><th>Tile fps</th></tr>"
            f"{rows}</table><p>Alerts, timed by a separate unloaded probe, stay far under 5 s in every stage, even when ingest "
            "falls short of 16 Hz. 'Limited by' says which side capped ingest: <i>server</i> when an idle client queues as "
            "long as the loaded ones, <i>client</i> when a load process is pegged, otherwise <i>inconclusive</i>. "
            "<code>eval/load_test.py</code> → <code>evidence/load_test.json</code>.</p>")


def shots_section():
    figs = []
    for name, cap in SHOTS.items():
        f = ROOT / "screenshots" / f"{name}.png"
        if f.exists():
            figs.append(f"<figure class={'phone' if 'phone' in name else 'desk'}><img src='{f.as_uri()}'>"
                        f"<figcaption>{html.escape(cap)}</figcaption></figure>")
    return "<h1 class=pb>Screenshots from a live GPU run</h1>" + "".join(figs)


def main():
    nm = ROOT / "node_modules"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    page_html = f"""<!doctype html><meta charset=utf-8><title>AERIS Phase 2 · HWA26-FGDS</title>
<style>
 body {{ font: 10.5pt/1.45 system-ui, "Segoe UI", "Nirmala UI", sans-serif; color: #111; margin: 0; }}
 h1 {{ font-size: 18pt; margin: 0 0 8px; }} h2 {{ font-size: 13.5pt; margin: 18px 0 6px; }}
 .pb {{ break-before: page; }}
 table {{ border-collapse: collapse; width: 100%; font-size: 8.8pt; margin: 6px 0 10px; }}
 th, td {{ border: 1px solid #ccc; padding: 4px 6px; text-align: left; vertical-align: top; }} th {{ background: #f1f3f5; }}
 tr {{ break-inside: avoid; }} .ok {{ color: #137333; font-weight: 700; }} .bad {{ color: #b3261e; font-weight: 700; }}
 code {{ font-size: 8.6pt; background: #f3f4f6; padding: 0 3px; border-radius: 3px; overflow-wrap: anywhere; }}
 pre {{ background: #f3f4f6; padding: 8px; font-size: 8.4pt; white-space: pre-wrap; }}
 pre.mermaid {{ background: none; text-align: center; }} pre.mermaid svg {{ max-width: 100% !important; max-height: 190mm; }}
 figure {{ margin: 0 0 14px; break-inside: avoid; }} figure img {{ border: 1px solid #ccc; max-width: 100%; }}
 figure.desk img {{ width: 100%; }} figure.phone {{ display: inline-block; width: 31%; margin-right: 2%; vertical-align: top; }}
 figcaption {{ font-size: 9pt; color: #444; margin-top: 3px; }}
 .cover {{ height: 250mm; display: flex; flex-direction: column; justify-content: center; }}
 .cover h1 {{ font-size: 34pt; }} .cover p {{ font-size: 13pt; margin: 4px 0; }}
</style>
<section class=cover><h1>AERIS Phase 2</h1><p>Crowd-safety control room: live density, forecasts, alerts to field phones</p>
 <p>HackWithAditya Level 2 · Team <b>Git Push Kar na Bhai</b> · HWA26-FGDS · Hall 2.2, seat 60</p>
 <p>Code: github.com/yash9723/aeris-phase2 (tag <code>phase2-final</code>)</p></section>
<main class=pb id=readme></main>
{proof_section()}{load_section()}{shots_section()}
<script src="{(nm / 'marked/lib/marked.umd.js').as_uri()}"></script>
<script src="{(nm / 'mermaid/dist/mermaid.min.js').as_uri()}"></script>
<script>
 const md = {json.dumps(readme)};
 const r = new marked.Renderer(), code = r.code.bind(r);
 r.code = t => t.lang === "mermaid"   // top-to-bottom: the README's left-to-right diagram is unreadable on A4
   ? `<pre class="mermaid">${{t.text.replace("flowchart LR", "flowchart TB")}}</pre>` : code(t);
 document.getElementById("readme").innerHTML = marked.parse(md, {{ renderer: r }});
 mermaid.initialize({{ startOnLoad: false, theme: "neutral" }});
 mermaid.run().then(() => {{ document.body.dataset.ready = 1; }});
</script>"""
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        src = Path(tmp) / "docs.html"
        src.write_text(page_html, encoding="utf-8")
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(src.as_uri())
        pg.wait_for_selector("body[data-ready]", timeout=30_000)
        out = ROOT / "dist" / "HWA26-FGDS_docs.pdf"
        out.parent.mkdir(exist_ok=True)
        pg.pdf(path=str(out), format="A4", print_background=True,
               margin={"top": "14mm", "bottom": "14mm", "left": "13mm", "right": "13mm"})
        b.close()
    print(out, f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
