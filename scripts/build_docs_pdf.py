"""HWA26-FGDS_docs.pdf for the submission: the README (with its architecture diagram), the proof table, the load test
and screenshots of the running portal, printed by Chromium. Every number comes from evidence/, never typed by hand.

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
    "07_control_room_3_live_feeds": "R1: the control room counts 3 drone feeds at once on the GPU (about 17 fps each): density map, zone polygons, people per m² and capacity per zone, faces blurred.",
    "08_forecast_alert_before_limit": "R2: Ghat steps (B1) is forecast to pass its safe density of 3.5 people/m², so a forecast alert is raised before the limit is crossed.",
    "09_alert_acknowledged_and_dispatched": "R3: the density alert is acknowledged with a note and a task is sent to a field volunteer. Zone B1 counts more people than the Ghat B tile because a labelled drill (DRILL tag) adds synthetic people to that zone only.",
    "10_field_phone_task_received": "R3: the task arrives on the volunteer's phone (360 px) with voice and vibration.",
    "11_field_phone_in_hindi": "R5: the field app in Hindi.",
    "12_event_report_peaks_and_alert_times": "R3: event report with the peak count per zone and every alert's raise, acknowledge and resolve times (CSV and PDF download).",
    "02_dashboard_60_drone_stations": "The drone portal lists all 60 drone stations (Rjy and Pushkaralu); each waits for its drone's live stream.",
    "06_dashboard_in_telugu": "R5: the same portal in Telugu, chosen from the Language menu (English, Telugu, Hindi on every page).",
    "04_admin_drone_analytics_60_stations": "Admin drone analytics: 60 PS Stations, flying hours today and this week.",
    "05_admin_station_table_ends_at_60": "Drone-wise analytics, scrolled to the end: one row per station, DRONE 60 last.",
    "03_admin_feed_manager": "Admin feed manager for the same 60 stations.",
    "01_login": "Sign-in page; every route checks the role on the server.",
    "13_operator_gets_403_on_audit_log": "R4: an operator asking for the audit log gets 403.",
}


def shots_section():
    figs = []
    for name, cap in SHOTS.items():
        f = ROOT / "screenshots" / f"{name}.png"
        if f.exists():
            figs.append(f"<figure class={'phone' if 'phone' in name else 'desk'}><img src='{f.as_uri()}'>"
                        f"<figcaption>{html.escape(cap)}</figcaption></figure>")
    return "<h1 class=pb>Screenshots from a real run</h1>" + "".join(figs)


def main():
    nm = ROOT / "node_modules"
    internal = ("Reviewed by owner", "**Be ready to explain")   # team checklist lines in the module explainers
    docs = [(ROOT / "README.md").read_text(encoding="utf-8")]
    docs += ["# How each requirement is met\n\nOne module per requirement group, each owned and presented by one team member.\n\n" +
             "\n\n".join("\n".join(("#" + l) if l.startswith("# ") else l for l in f.read_text(encoding="utf-8").splitlines()
                                    if not l.startswith(internal))
                         for f in sorted((ROOT / "docs" / "modules").glob("M*.md")))]
    docs += [(ROOT / "EVIDENCE.md").read_text(encoding="utf-8")]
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
<section class=cover><h1>AERIS Phase 2</h1><p>Crowd-safety control room for 60 drone stations: live density, forecasts, alerts to field phones, in English, Telugu and Hindi</p>
 <p>HackWithAditya Level 2 · Team <b>Git Push Kar na Bhai</b> · HWA26-FGDS · Hall 2.2, seat 60</p>
 <p>Code: github.com/yash9723/aeris-phase2 (tag <code>phase2-final</code>)</p></section>
{"".join(f"<main class=pb id=doc{i}></main>" for i in range(len(docs)))}
{shots_section()}
<script src="{(nm / 'marked/lib/marked.umd.js').as_uri()}"></script>
<script src="{(nm / 'mermaid/dist/mermaid.min.js').as_uri()}"></script>
<script>
 const docs = {json.dumps(docs)};
 const r = new marked.Renderer(), code = r.code.bind(r);
 r.code = t => t.lang === "mermaid"   // top-to-bottom: the README's left-to-right diagram is unreadable on A4
   ? `<pre class="mermaid">${{t.text.replace("flowchart LR", "flowchart TB")}}</pre>` : code(t);
 docs.forEach((md, i) => {{ document.getElementById("doc" + i).innerHTML = marked.parse(md, {{ renderer: r }}); }});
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
