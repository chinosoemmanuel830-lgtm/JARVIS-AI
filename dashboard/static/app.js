"use strict";
const $ = (id) => document.getElementById(id);
const msgEls = new Map();
let busy = false, lastNoteKey = "", settingsLoaded = false;

async function api(path, body) {
  const opts = body === undefined ? {} :
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  return r.json().catch(() => ({ ok: false }));
}

function setChip(el, text, cls) { el.textContent = text; el.className = "chip " + (cls || ""); }

function renderMessages(list) {
  const chat = $("chat");
  const nearBottom = chat.scrollHeight - chat.scrollTop - chat.clientHeight < 60;
  const ids = new Set(list.map((m) => m.id));
  for (const [id, el] of msgEls) if (!ids.has(id)) { el.remove(); msgEls.delete(id); }
  for (const m of list) {
    let el = msgEls.get(m.id);
    if (!el) {
      el = document.createElement("div");
      const who = document.createElement("span"); who.className = "who";
      const body = document.createElement("span"); body.className = "body";
      el.append(who, body); chat.appendChild(el); msgEls.set(m.id, el);
    }
    el.className = "msg " + m.role + (m.done ? "" : " streaming");
    el.children[0].textContent =
      (m.role === "user" ? "YOU" : "JARVIS") + " · " + m.time + (m.source === "voice" ? " · voice" : "");
    if (el.children[1].textContent !== m.text) el.children[1].textContent = m.text;
  }
  if (nearBottom) chat.scrollTop = chat.scrollHeight;
}

function renderNotes(list) {
  const key = list.length ? list[list.length - 1].id + ":" + list.length : "";
  if (key === lastNoteKey) return;
  lastNoteKey = key;
  const ul = $("notes"); ul.textContent = "";
  for (const n of list.slice().reverse()) {
    const li = document.createElement("li"); li.className = n.level;
    const t = document.createElement("time"); t.textContent = n.time;
    li.append(t, document.createTextNode(n.text)); ul.appendChild(li);
  }
}

function render(s) {
  setChip($("chipBrain"), s.brain_online ? "BRAIN ONLINE" : "BRAIN OFFLINE", s.brain_online ? "ok" : "bad");
  setChip($("chipModel"), s.brain_online ? `${s.mode.toUpperCase()} · ${s.model}` : "NO MODEL", s.brain_online ? "live" : "bad");
  const vp = s.voice_phase;
  setChip($("chipVoice"), vp === "off" ? "VOICE OFF" : "VOICE " + vp.toUpperCase(), vp === "off" ? "" : "ok");
  $("reactor").className = "reactor status-" + s.status;
  $("statusLabel").textContent = s.status.toUpperCase();
  $("heard").textContent = s.heard ? "Heard: “" + s.heard + "”" : "\u00a0";
  $("remembered").textContent = s.remembered; $("memCount").textContent = s.memory_count;
  $("voiceNote").textContent = vp === "off" ? "Voice is off." :
    vp === "loading" ? "Loading speech model…" : vp === "calibrating" ? "Calibrating — stay quiet…" :
    `Say “${s.wake_phrase}” to talk.`;
  $("btnVoiceStart").disabled = vp !== "off";
  if (!settingsLoaded) {
    settingsLoaded = true;
    $("chkSpeak").checked = !s.muted; $("chkInterrupt").checked = s.interrupt;
    $("rate").value = s.rate; $("volume").value = s.volume;
    if (s.model) { $("modeSelect").value = s.mode; $("modelInput").value = s.model; }
    updateOutputs(); loadModels();
  }
  renderMessages(s.messages); renderNotes(s.notifications);
  if (typeof renderComputer === "function") renderComputer(s);
  if (typeof renderCamera === "function") renderCamera(s);
  if (typeof renderPlanner === "function") renderPlanner(s);
}

function updateOutputs() { $("rateOut").textContent = $("rate").value; $("volOut").textContent = Math.round($("volume").value * 100) + "%"; }

async function refresh() {
  try { render(await api("/api/state")); }
  catch (e) { setChip($("chipBrain"), "BACKEND OFFLINE", "bad"); }
}

async function loadModels() {
  const m = await api("/api/models");
  const dl = $("modelList"); dl.textContent = "";
  for (const name of m.local || []) { const o = document.createElement("option"); o.value = name; dl.appendChild(o); }
  $("modelNote").textContent = m.local_error ? m.local_error :
    `Installed locally: ${(m.local || []).length}. Cloud key ${m.cloud_key ? "found" : "missing"} in .env.`;
}

async function sendText() {
  const input = $("textInput"), text = input.value.trim();
  if (!text || busy) return;
  busy = true; $("btnSend").disabled = true; input.value = "";
  try { await api("/api/chat", { text }); } finally { busy = false; $("btnSend").disabled = false; input.focus(); }
}

$("btnSend").onclick = sendText;
$("textInput").onkeydown = (e) => { if (e.key === "Enter") sendText(); };
$("btnVoiceStart").onclick = () => api("/api/voice/start", {});
$("btnVoiceStop").onclick = () => api("/api/voice/stop", {});
$("btnStop").onclick = () => api("/api/stop", {});
$("btnReset").onclick = () => { if (confirm("Clear this conversation?")) api("/api/reset", {}); };
$("btnModel").onclick = async () => {
  const r = await api("/api/model", { mode: $("modeSelect").value, model: $("modelInput").value });
  $("modelNote").textContent = r.ok ? "Model changed." : (r.error || "Could not change model.");
};
$("modeSelect").onchange = loadModels;
$("chkSpeak").onchange = () => api("/api/settings", { muted: !$("chkSpeak").checked });
$("chkInterrupt").onchange = () => api("/api/settings", { interrupt: $("chkInterrupt").checked });
$("rate").oninput = () => { updateOutputs(); api("/api/settings", { rate: Number($("rate").value) }); };
$("volume").oninput = () => { updateOutputs(); api("/api/settings", { volume: Number($("volume").value) }); };

refresh(); setInterval(refresh, 500);
