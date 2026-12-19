// AERIS field app (R3.2): a task reaches the phone over the WebSocket, buzzes, vibrates, is read aloud
// in the chosen language, and sends a delivery receipt so the control room sees the delivery time.
import { t, apply, bindPicker, ready, speak, buzz, unlockSound, alarm, connect, api } from "/static/i18n/i18n.js";

const $ = s => document.querySelector(s);
await ready;
const me = await api("/api/auth/check");
if (!me.authenticated) location.href = "/login?redirect=/field";
bindPicker($("#lang"));
const tasks = new Map();

const hello = () => { $("#hello").textContent = `${me.display_name || me.username} · ${t("role." + me.role)}`; };
const state = on => { $("#conn").classList.toggle("on", on); $("#state").textContent = t(on ? "field.connected" : "field.disconnected"); };

$("#sound").onclick = () => { unlockSound(); buzz("task"); $("#sound").hidden = true; };

function render(task) {
  let el = document.getElementById("t-" + task.id);
  if (!el) {
    el = document.createElement("article");
    el.id = "t-" + task.id;
    el.className = "card pad task";
    el.innerHTML = `<p class="small muted lbl"></p><p class="text"></p><p class="small muted where"></p>
      <button class="btn primary huge done" type="button"></button>`;
    el.querySelector(".done").onclick = async () => {
      const r = await api(`/api/tasks/${task.id}/done`, { method: "POST" });
      tasks.set(r.id, { ...tasks.get(r.id), ...r }); render(tasks.get(r.id));
    };
    $("#tasks").prepend(el);
  }
  el.classList.toggle("done", !!task.done_at);
  el.querySelector(".lbl").textContent = task.done_at ? `✓ ${t("field.completed")}` : `■ ${t("field.newTask")} · ${new Date(task.created_at * 1000).toLocaleTimeString()}`;
  el.querySelector(".text").textContent = task.text;
  el.querySelector(".where").textContent = [task.zone && `${t("field.zone")}: ${task.zone}`, task.feed_name].filter(Boolean).join(" · ");
  const b = el.querySelector(".done");
  b.textContent = t(task.done_at ? "field.completed" : "field.done");
  b.disabled = !!task.done_at;
  $("#empty").hidden = tasks.size > 0;
}

async function onEvent(ev, d) {
  if (ev !== "task.assigned") return;
  const isNew = !tasks.has(d.id);
  tasks.set(d.id, { ...tasks.get(d.id), ...d });
  render(tasks.get(d.id));
  if (isNew && !d.done_at) {
    alarm(() => { buzz("task"); speak(t("speech.task", { zone: d.zone || "", text: d.text })); });
    if (!d.delivered_at) {
      const r = await api(`/api/tasks/${d.id}/delivered`, { method: "POST" }).catch(() => null);
      if (r) tasks.set(r.id, { ...tasks.get(r.id), ...r });
    }
  }
}

document.addEventListener("aeris:lang", () => { hello(); state($("#conn").classList.contains("on")); tasks.forEach(render); apply(); });
hello();
state(false);
connect(onEvent, state);

// installable PWA
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/field/sw.js", { scope: "/field" }).catch(() => {});
let installPrompt;
addEventListener("beforeinstallprompt", e => { e.preventDefault(); installPrompt = e; $("#install").hidden = false; });
$("#install").onclick = async () => { $("#install").hidden = true; if (installPrompt) await installPrompt.prompt(); };
