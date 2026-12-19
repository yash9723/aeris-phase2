// Language bridge for the classic pages (login, viewer, admin). Their inline scripts are not modules,
// so they call window.aerisT(key, englishDefault, vars). English stays in the HTML as the default.
import { t, apply, bindPicker, lang } from "/static/i18n/i18n.js";

const fill = (s, v = {}) => s.replace(/\{(\w+)\}/g, (_, k) => v[k] ?? "");
window.aerisT = (key, en, vars) => { const s = t(key, vars); return s === key ? fill(en, vars) : s; };
window.aerisLang = () => lang;

const pending = new Set();
// Polls re-render with innerHTML; re-translate whatever was just added so text does not fall back to English.
new MutationObserver(muts => {
  for (const m of muts) for (const n of m.addedNodes) if (n.nodeType === 1) pending.add(n.parentElement || document); // parent: apply() skips the root node itself
  if (pending.size) requestAnimationFrame(() => { const l = [...pending]; pending.clear(); l.forEach(n => (n === document || n.isConnected) && apply(n)); });
}).observe(document.documentElement, { childList: true, subtree: true });

document.addEventListener("DOMContentLoaded", () => {
  const picker = document.getElementById("lang-picker");
  if (picker) bindPicker(picker);
});
