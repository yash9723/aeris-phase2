// AERIS ops dashboard: live grid (R1), forecasts + flow (R2), alert workflow (R3), roles (R4), language/voice (R5).
import { t, apply, bindPicker, ready, speak, buzz, unlockSound, alarm, ICON, connect, api } from "/static/i18n/i18n.js";

const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const time = ts => ts ? new Date(ts * 1000).toLocaleTimeString() : "";
const levelOf = (d, safe) => d >= 1.4 * safe ? "critical" : d >= safe ? "warning" : d >= 0.7 * safe ? "watch" : "normal";

await ready;
const me = await api("/api/auth/check");
if (!me.authenticated) location.href = "/login?redirect=/ops";
const canAck = ["operator", "supervisor"].includes(me.role);
const isSup = me.role === "supervisor";
bindPicker($("#lang"));
document.querySelectorAll("[data-role]").forEach(a => { a.hidden = !a.dataset.role.split(" ").includes(me.role); });

const feeds = new Map(), alerts = new Map(), tasks = new Map();
let staff = [];

function renderWho(online) {
  $("#conn").classList.toggle("on", online);
  $("#who").textContent = `${me.display_name || me.username} · ${t("role." + me.role)}`;
}

// ------------------------------------------------------------------ R1 grid
function tile(f) {
  let el = document.getElementById("tile-" + f.feed_id);
  if (!el) {
    $("#tiles .empty")?.remove();
    el = document.createElement("article");
    el.className = "card tile";
    el.id = "tile-" + f.feed_id;
    el.innerHTML = `<div class="frame"><img alt="" width="960" height="540" decoding="async"><div class="off" hidden></div></div>
      <div class="pad"><div class="head"><h2></h2><span class="badge"></span></div>
      <p class="small muted meta" style="margin:4px 0 10px"></p><ul class="zones"></ul></div>`;
    $("#tiles").append(el);
    pumpFrame(el.querySelector("img"), f.feed_id);
  }
  return el;
}

function pumpFrame(img, id) {   // newest annotated frame, one at a time (no backlog), double-buffered: the next frame
  const twin = img.cloneNode();   // loads into a hidden twin that is shown only once it loaded, so a failed fetch keeps
  twin.hidden = true;             // the last good frame instead of blanking the tile while it retries
  img.after(twin);
  let shown = img, loading = img;
  const next = ms => setTimeout(() => { loading.src = `/api/feeds/${encodeURIComponent(id)}/frame.jpg?t=${Date.now()}`; }, ms);
  for (const el of [img, twin]) {
    el.onload = async () => {
      if (el !== shown) {           // decoded before it is shown: an undecoded image can paint as an empty tile
        await el.decode().catch(() => {});
        el.hidden = false; shown.hidden = true; [shown, loading] = [el, shown];
      } else loading = twin;        // the very first frame lands in the visible img
      next(90);
    };
    el.onerror = () => next(1500);
  }
  next(0);
}

function renderFeed(f) {
  const el = tile(f);
  el.dataset.level = f.level;
  el.querySelectorAll("img").forEach(i => { i.alt = `${f.name}: ${Math.round(f.count)} ${t("feed.people")}`; });
  el.querySelector("h2").textContent = f.name;
  const b = el.querySelector(".badge");
  b.className = "badge " + f.level;
  b.textContent = `${ICON[f.level]} ${t("level." + f.level)}`;
  const off = el.querySelector(".off");
  off.hidden = f.online !== false;
  off.textContent = t("feed.offline");
  el.querySelector(".meta").innerHTML =
    `<span class="big">${Math.round(f.count)}</span> ${esc(t("feed.people"))} · ${f.fps} ${esc(t("feed.fps"))}` +
    (f.blur ? ` · <span class="tag">${esc(t("feed.blurOn"))}</span>` : "") +
    (f.drill ? ` · <span class="tag drill">${esc(t("feed.drill"))}</span>` : "");
  el.querySelector(".zones").innerHTML = f.zones.map(z => {
    const lvl = levelOf(z.density, z.safe), pct = Math.min(100, z.density / (1.4 * z.safe) * 100);
    const fc = [["zone.in5", z.forecast_5m], ["zone.in10", z.forecast_10m]].filter(([, v]) => v != null)
      .map(([k, v]) => `<span class="${v >= z.safe ? "up" : ""}">${esc(t(k))}: ${v.toFixed(2)}</span>`).join(" · ");
    return `<li class="zone" data-level="${lvl}">
      <span><b>${esc(z.id)}</b> ${esc(z.name)}</span>
      <span>${ICON[lvl]} ${Math.round(z.count)} / ${z.capacity} <span class="sr-only">${esc(t("level." + lvl))}</span></span>
      <span class="bar" role="img" aria-label="${esc(t("zone.density"))} ${z.density.toFixed(2)} ${esc(t("zone.perm2"))}"><i style="width:${pct}%"></i><b style="left:${100 / 1.4}%"></b></span>
      <span class="fc">${esc(t("zone.density"))} ${z.density.toFixed(2)} ${esc(t("zone.perm2"))}${fc ? ` · ${esc(t("zone.forecast"))} ${fc}` : ""}</span>
    </li>`;
  }).join("");
}

// ------------------------------------------------------------------ R3 alerts
const zoneOf = a => feeds.get(a.camera_id)?.zones.find(z => z.id === a.zone);
const zoneName = a => zoneOf(a)?.name || a.zone;
const lvlKey = a => a.kind === "forecast" ? "forecast" : a.level;

function card(a) {
  let el = document.getElementById("al-" + a.id);
  if (el) return el;
  el = document.createElement("article");
  el.id = "al-" + a.id;
  el.innerHTML = `<div class="row"><span class="badge"></span><h3 class="zn"></h3></div>
    <p class="status small" style="margin:0"></p><div class="acked small"></div><div class="tasklog small"></div>
    ${canAck ? `<form class="ack"><label class="sr-only" for="n-${a.id}" data-i18n="alert.note"></label>
      <textarea id="n-${a.id}" rows="2" maxlength="500" data-i18n-ph="alert.notePlaceholder"></textarea>
      <p class="err" aria-live="polite"></p><button class="btn primary" data-i18n="alert.ack"></button></form>` : ""}
    ${isSup ? `<form class="disp"><label class="small muted" for="s-${a.id}" data-i18n="alert.assignee"></label>
      <select id="s-${a.id}" required></select>
      <label class="sr-only" for="x-${a.id}" data-i18n="alert.taskText"></label>
      <input id="x-${a.id}" maxlength="300" required data-i18n-ph="alert.taskPlaceholder">
      <p class="err" aria-live="polite"></p><button class="btn" data-i18n="alert.send"></button></form>
      <button class="btn res" type="button" data-i18n="alert.resolve"></button>` : ""}`;
  el.querySelector("form.ack")?.addEventListener("submit", async e => {
    e.preventDefault();
    const note = e.target.querySelector("textarea"), err = e.target.querySelector(".err");
    if (!note.value.trim()) { err.textContent = t("alert.noteRequired"); note.focus(); return; }
    try { await api(`/api/alerts/${a.id}/ack`, { method: "POST", body: JSON.stringify({ note: note.value.trim() }) }); note.value = ""; err.textContent = ""; }
    catch (x) { err.textContent = x.status === 403 ? t("alert.forbidden") : x.message; }
  });
  el.querySelector("form.disp")?.addEventListener("submit", async e => {
    e.preventDefault();
    const f = e.target, err = f.querySelector(".err");
    try {
      await api(`/api/alerts/${a.id}/dispatch`, { method: "POST", body: JSON.stringify({ assignee: f.querySelector("select").value, text: f.querySelector("input").value.trim() }) });
      f.querySelector("input").value = ""; err.textContent = "";
    } catch (x) { err.textContent = x.status === 403 ? t("alert.forbidden") : x.message; }
  });
  el.querySelector(".res")?.addEventListener("click", () => api(`/api/alerts/${a.id}/resolve`, { method: "POST" }).catch(() => {}));
  $("#alerts").prepend(el);
  apply(el);
  return el;
}

function renderAlert(a) {
  if (a.state === "resolved") { document.getElementById("al-" + a.id)?.remove(); alerts.delete(a.id); return renderEmpty(); }
  alerts.set(a.id, a);
  const el = card(a), k = lvlKey(a);
  el.className = "alert " + k + (el.classList.contains("flash") ? " flash" : "");
  const b = el.querySelector(".badge");
  b.className = "badge " + k;
  b.textContent = `${ICON[k]} ${t(a.kind === "forecast" ? "zone.forecast" : "level." + a.level)}`;
  el.querySelector(".zn").textContent = `${zoneName(a)} · ${feeds.get(a.camera_id)?.name || a.camera_id}`;
  el.querySelector(".status").innerHTML = [
    esc(t("alert.kind." + (a.kind === "forecast" ? "forecast" : "density"))),
    `${Number(a.value).toFixed(2)} ${esc(t("zone.perm2"))} (≤ ${a.safe})`,
    `<b>${esc(t("alert.state." + a.state))}</b>`,
    esc(time(a.raised_at)),
    a.state !== "acked" ? esc(t("alert.notified", { n: a.notify_count })) + " · " + esc(t("alert.repeats")) : "",
  ].filter(Boolean).join(" · ");
  el.querySelector(".acked").textContent = a.acked_by ? `✓ ${t("alert.state.acked")} ${t("alert.by", { user: a.acked_by })}: “${a.note}”` : "";
  const ackForm = el.querySelector("form.ack");
  if (ackForm) ackForm.hidden = a.state === "acked";
  renderTasks(a.id);
  fillStaff(el);
  renderEmpty();
}

function renderEmpty() {
  const box = $("#alerts"), empty = box.querySelector(".empty");
  if (!alerts.size && !empty) box.insertAdjacentHTML("beforeend", `<p class="empty">${esc(t("alert.none"))}</p>`);
  if (alerts.size && empty) empty.remove();
}

function renderTasks(alertId) {
  const el = document.getElementById("al-" + alertId);
  if (!el) return;
  el.querySelector(".tasklog").innerHTML = [...tasks.values()].filter(x => x.alert_id === alertId).map(x => {
    const secs = x.delivered_at ? (x.delivered_at - x.created_at).toFixed(1) : null;
    const line = x.done_at ? t("alert.taskDone", { user: x.assignee })
      : secs ? t("alert.taskDelivered", { user: x.assignee, secs }) : t("alert.taskSent", { user: x.assignee });
    return `<p style="margin:2px 0">→ ${esc(line)} — “${esc(x.text)}”</p>`;
  }).join("");
}

function fillStaff(root = document) {
  root.querySelectorAll("form.disp select").forEach(sel => {
    const v = sel.value;
    sel.innerHTML = staff.map(s => `<option value="${esc(s.username)}">${s.online ? "● " : "○ "}${esc(s.display_name || s.username)}</option>`).join("");
    if (v) sel.value = v;
  });
}

function announce(a) {
  const k = lvlKey(a), text = a.kind === "forecast"
    ? t("speech.forecast", { zone: zoneName(a) })
    : t("speech.alert", { level: t("level." + a.level), zone: zoneName(a), people: Math.round(zoneOf(a)?.count ?? 0) });
  $("#announce").textContent = text;
  alarm(() => { buzz(k === "forecast" ? "forecast" : a.level); speak(text); });
  const el = document.getElementById("al-" + a.id);
  if (el) { el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash"); }
}

// ------------------------------------------------------------------ live events
function onEvent(ev, d) {
  if (ev === "feed.update") { feeds.set(d.feed_id, d); renderFeed(d); return; }
  if (ev.startsWith("alert.")) {
    renderAlert(d);
    if (["alert.raised", "alert.escalated", "alert.renotify"].includes(ev)) announce(d);
    return;
  }
  if (ev.startsWith("task.")) { tasks.set(d.id, { ...tasks.get(d.id), ...d }); renderTasks(d.alert_id); loadStaff(); }
}

async function loadStaff() { if (isSup) { staff = await api("/api/field-staff"); fillStaff(); } }

// ------------------------------------------------------------------ other views
const views = { feeds: null, report: loadReport, audit: loadAudit, proof: loadProof };
function route() {
  let v = location.hash.slice(1) || "feeds";
  const link = document.querySelector(`nav.tabs a[href="#${v}"]`);
  if (!link || link.hidden) v = "feeds";
  for (const k of Object.keys(views)) $("#v-" + k).hidden = k !== v;
  document.querySelectorAll("nav.tabs a").forEach(a => {
    if (a.getAttribute("href") === "#" + v) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  views[v]?.();
}
window.addEventListener("hashchange", route);

const table = (cols, rows) => `<table><thead><tr>${cols.map(c => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead>
  <tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;

async function loadReport() {
  const r = await api("/api/report");
  $("#peaks").innerHTML = table([t("report.zone"), t("report.peak"), t("zone.density"), t("report.time")],
    r.zone_peaks.map(p => [esc(`${p.camera_id} · ${p.zone}`), Math.round(p.peak_count), p.peak_density.toFixed(2), esc(time(p.peak_at))]));
  $("#timeline").innerHTML = table([t("report.zone"), t("alert.title"), t("report.raised"), t("report.acked"), t("alert.note"), t("report.resolvedAt")],
    r.alerts.map(a => [esc(`${a.camera_id} · ${a.zone}`), esc(`${a.kind} / ${a.level}`), esc(time(a.raised_at)),
      esc(a.acked_at ? `${time(a.acked_at)} (${a.acked_by})` : ""), esc(a.note || ""), esc(time(a.resolved_at))]));
}

async function loadAudit() {
  const rows = await api("/api/audit?limit=300");
  $("#audit").innerHTML = table([t("audit.when"), t("audit.user"), t("audit.action"), t("audit.target"), "IP"],
    rows.map(r => [esc(new Date(r.at * 1000).toLocaleString()), esc(`${r.username || "-"} (${r.role || "-"})`), `<code>${esc(r.action)}</code>`, esc(r.target || ""), esc(r.ip || "")]));
}

async function loadProof() {
  const p = await api("/api/proof"), live = p.live || {};
  $("#proof-live").innerHTML = `<p style="margin:0">${(p.feeds || []).map(f => `${esc(f.feed_id)}: <b>${f.fps}</b> fps`).join(" · ")}
    ${live.samples ? ` · alert latency p50 <b>${live.alert_push_latency_p50_s}s</b>, max ${live.alert_push_latency_max_s}s (n=${live.samples})` : ""}</p>`;
  $("#proof").innerHTML = p.checks?.length ? table([t("proof.check"), t("proof.result"), t("proof.evidence")],
    p.checks.map(c => [`<b>${esc(c.id)}</b> ${esc(c.title)}`, `<span class="${c.passed ? "pass" : "fail"}">${c.passed ? "PASS" : "FAIL"}</span> ${esc(c.measured || "")}`, `<code>${esc(c.evidence || "")}</code>`]))
    : `<p class="empty">${esc(p.note || "")}</p>`;
}

// ------------------------------------------------------------------ onboarding (R5.4: 4 steps, replayable from Help)
const STEPS = ["🎥", "🔔", "✅", "🚑"];
let step = 0;
function showStep() {
  $("#onb-n").textContent = t("onb.step", { n: step + 1, total: STEPS.length });
  $("#onb-i").textContent = STEPS[step];
  $("#onb-t").textContent = t(`onb.${step + 1}.title`);
  $("#onb-b").textContent = t(`onb.${step + 1}.body`);
  document.querySelectorAll(".onb .steps i").forEach((i, n) => i.classList.toggle("on", n <= step));
  $("#onb-back").disabled = step === 0;
  $("#onb-next").textContent = t(step === STEPS.length - 1 ? "onb.finish" : "onb.next");
}
function closeOnb() { $("#onb").close(); localStorage.setItem("aeris.onb", "1"); try { unlockSound(); } catch {} }
$("#onb-next").onclick = () => step < STEPS.length - 1 ? (step++, showStep()) : closeOnb();
$("#onb-back").onclick = () => { if (step) { step--; showStep(); } };
$("#onb-skip").onclick = closeOnb;
$("#help").onclick = () => { step = 0; showStep(); $("#onb").showModal(); };
document.addEventListener("aeris:lang", () => {
  renderWho($("#conn").classList.contains("on"));
  if ($("#onb").open) showStep();
  feeds.forEach(renderFeed); alerts.forEach(renderAlert);
  $("#alerts .empty")?.remove(); renderEmpty();
});

// ------------------------------------------------------------------ boot
renderWho(false);
route();
(await api("/api/feeds")).forEach(f => { feeds.set(f.feed_id, f); renderFeed(f); });
(await api("/api/alerts?open=1")).reverse().forEach(renderAlert);
renderEmpty();
await loadStaff();
async function resync() {   // alerts raised or resolved while the socket was down (Wi-Fi blip, server restart)
  const open = await api("/api/alerts?open=1").catch(() => null);
  if (!open) return;
  const ids = new Set(open.map(a => a.id));
  [...alerts.values()].filter(a => !ids.has(a.id)).forEach(a => renderAlert({ ...a, state: "resolved" }));
  open.reverse().forEach(renderAlert);
  renderEmpty();
}
connect(onEvent, ok => { renderWho(ok); if (ok) resync(); });
if (!localStorage.getItem("aeris.onb")) { showStep(); $("#onb").showModal(); }
