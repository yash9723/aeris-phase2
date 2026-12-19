// R5 language + voice + sound. Shared by login, ops dashboard and field app. No dependencies.
const LANGS = { en: "en-IN", te: "te-IN", hi: "hi-IN" };
let dict = {}, fallback = {};
export let lang = localStorage.getItem("aeris.lang") || (navigator.language || "en").slice(0, 2);
if (!LANGS[lang]) lang = "en";

export function t(key, vars = {}) {
  const s = dict[key] ?? fallback[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
}

export function apply(root = document) {
  document.documentElement.lang = lang;
  root.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-ph]").forEach(el => { el.placeholder = t(el.dataset.i18nPh); });
  root.querySelectorAll("[data-i18n-aria]").forEach(el => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
}

async function load(code) {
  const r = await fetch(`/static/i18n/${code}.json`, { cache: "no-cache" });
  return r.ok ? r.json() : {};
}

export async function setLang(code) {
  lang = LANGS[code] ? code : "en";
  localStorage.setItem("aeris.lang", lang);
  if (!Object.keys(fallback).length) fallback = await load("en");
  dict = lang === "en" ? fallback : await load(lang);
  apply();
  document.dispatchEvent(new CustomEvent("aeris:lang", { detail: lang }));
}

export function bindPicker(select) {
  select.value = lang;
  select.addEventListener("change", () => setLang(select.value));
}

// ---- alarms before the first tap -------------------------------------------
// Browsers block sound, speech and vibration until the user has touched the page. An alarm that arrives before
// that (page reloaded with a task or alert already waiting) is held and played on the first tap, not lost.
let held = null;
export function alarm(fn) {
  if (!navigator.userActivation || navigator.userActivation.hasBeenActive) return fn();
  held = fn;
}
for (const ev of ["pointerdown", "keydown"]) addEventListener(ev, () => { const f = held; held = null; if (f) setTimeout(f); }, true);

// ---- voice (Web Speech, uses the OS voices, works offline) ---------------
export function speak(text) {
  if (!("speechSynthesis" in window) || !soundOn()) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANGS[lang];
  const v = speechSynthesis.getVoices().find(v => v.lang.replace("_", "-").startsWith(LANGS[lang].slice(0, 2)));
  if (v) u.voice = v;                       // no te/hi voice installed -> browser picks one for u.lang
  u.rate = 0.95;
  speechSynthesis.cancel();
  speechSynthesis.speak(u);
}

// ---- buzzer (WebAudio; unlocked by one user gesture) ---------------------
let ctx;
export const soundOn = () => localStorage.getItem("aeris.sound") !== "off";
export function unlockSound() {
  ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
  if (ctx.state === "suspended") ctx.resume();
  localStorage.setItem("aeris.sound", "on");
}
export function buzz(level = "warning") {
  if (navigator.vibrate) navigator.vibrate(level === "critical" ? [300, 120, 300, 120, 300] : [250, 100, 250]);
  if (!soundOn()) return;
  if (!ctx) { try { unlockSound(); } catch { return; } }
  const beeps = { watch: 1, warning: 2, critical: 3, forecast: 2, task: 2 }[level] || 1;
  const freq = level === "critical" ? 880 : level === "task" ? 660 : 740;
  for (let i = 0; i < beeps; i++) {
    const o = ctx.createOscillator(), g = ctx.createGain(), at = ctx.currentTime + i * 0.28;
    o.type = "square"; o.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(0.25, at + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, at + 0.2);
    o.connect(g).connect(ctx.destination); o.start(at); o.stop(at + 0.22);
  }
}

// ---- shared helpers -------------------------------------------------------
// Shape + colour + word for every level, so meaning never depends on colour alone.
export const ICON = { normal: "●", watch: "◆", warning: "▲", critical: "■", forecast: "↗" };

export function connect(onEvent, onState) {
  let ws, wait = 500;
  const open = () => {
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
    ws.onopen = () => { wait = 500; onState(true); };
    ws.onmessage = e => { const m = JSON.parse(e.data); m.event && onEvent(m.event, m.data, m.server_ts); };
    ws.onclose = e => {
      onState(false);
      if (e.code === 4401) { location.href = "/login?redirect=" + encodeURIComponent(location.pathname); return; }
      setTimeout(open, wait = Math.min(wait * 2, 8000));
    };
  };
  open();
  setInterval(() => ws && ws.readyState === 1 && ws.send("ping"), 20000);
}

export async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, credentials: "same-origin", ...opts });
  if (r.status === 401) { location.href = "/login?redirect=" + encodeURIComponent(location.pathname); throw new Error("401"); }
  const body = (r.headers.get("content-type") || "").includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw Object.assign(new Error((body && body.detail) || r.statusText), { status: r.status });
  return body;
}

export const ready = setLang(lang);
