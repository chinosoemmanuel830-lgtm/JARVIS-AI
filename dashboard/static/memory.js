"use strict";
// Memory manager dialog. Uses $ and api() from app.js.
const memDlg = $("memDialog");

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function showTab(name) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".tabpane").forEach((p) => (p.hidden = p.id !== "tab-" + name));
  if (name === "memories") loadMemories();
  if (name === "sessions") loadSessions();
  if (name === "privacy") loadPrivacy();
}

async function loadMemories() {
  const r = await api("/api/memory");
  const sel = $("memCat");
  if (!sel.options.length) for (const c of r.categories) sel.add(new Option(c, c));
  const ul = $("memList"); ul.textContent = "";
  if (!r.memories.length) ul.appendChild(el("li", "", "No saved notes yet."));
  for (const m of r.memories) {
    const li = el("li");
    const left = el("div", "txt");
    left.append(el("span", "badge", m.category), document.createTextNode(" " + m.text),
                el("small", "note", "updated " + m.updated_at));
    const edit = el("button", "ghost", "EDIT");
    edit.onclick = async () => {
      const text = prompt("Edit this note:", m.text);
      if (text === null) return;
      const res = await api("/api/memory/update", { id: m.id, text, category: m.category });
      $("memMsg").textContent = res.ok ? "Updated." : res.error;
      loadMemories();
    };
    const del = el("button", "ghost danger", "DELETE");
    del.onclick = async () => {
      if (!confirm("Delete this note?")) return;
      await api("/api/memory/delete", { id: m.id });
      loadMemories();
    };
    li.append(left, edit, del); ul.appendChild(li);
  }
}

async function addMemory() {
  const text = $("memText").value.trim();
  if (!text) return;
  const r = await api("/api/memory", { text, category: $("memCat").value });
  $("memMsg").textContent = r.ok ? "Saved." : r.error || "Could not save.";
  if (r.ok) $("memText").value = "";
  loadMemories();
}

async function doSearch() {
  const q = $("searchText").value.trim();
  const out = $("searchOut"); out.textContent = "";
  if (!q) return;
  const r = await api("/api/memory/search?q=" + encodeURIComponent(q));
  const g1 = el("div", "result-group"); g1.appendChild(el("h3", "", "Saved notes (" + r.memories.length + ")"));
  for (const m of r.memories) g1.appendChild(el("p", "", m.text));
  const g2 = el("div", "result-group"); g2.appendChild(el("h3", "", "Past chat messages (" + r.messages.length + ")"));
  for (const m of r.messages) g2.appendChild(el("p", "", `${m.ts} · ${m.role === "user" ? "You" : "JARVIS"}: ${m.content}`));
  out.append(g1, g2);
}

async function loadSessions() {
  const r = await api("/api/history/sessions");
  const ul = $("sessionList"); ul.textContent = "";
  if (!r.sessions.length) ul.appendChild(el("li", "", "No saved conversations."));
  for (const s of r.sessions) {
    const li = el("li", "sessionlist-btn");
    const b = el("div", "txt", (s.preview || "(no text)") );
    b.appendChild(el("small", "note", `${s.started} · ${s.count} messages`));
    li.appendChild(b);
    li.tabIndex = 0;
    const open = async () => {
      const v = $("sessionView"); v.textContent = "";
      const d = await api("/api/history/session?id=" + encodeURIComponent(s.session_id));
      for (const m of d.messages) {
        const box = el("div", "msg " + (m.role === "user" ? "user" : "assistant"));
        box.append(el("span", "who", `${m.role === "user" ? "YOU" : "JARVIS"} · ${m.ts}`), el("span", "", m.content));
        v.appendChild(box);
      }
    };
    li.onclick = open; li.onkeydown = (e) => { if (e.key === "Enter") open(); };
    ul.appendChild(li);
  }
}

async function loadPrivacy() {
  const r = await api("/api/memory");
  $("setHistory").checked = r.settings.save_history;
  $("setCommands").checked = r.settings.allow_commands;
}

$("btnMemOpen").onclick = () => { memDlg.showModal(); showTab("memories"); };
$("btnMemClose").onclick = () => memDlg.close();
document.querySelectorAll(".tab").forEach((t) => (t.onclick = () => showTab(t.dataset.tab)));
$("btnMemAdd").onclick = addMemory;
$("memText").onkeydown = (e) => { if (e.key === "Enter") addMemory(); };
$("btnSearch").onclick = doSearch;
$("searchText").onkeydown = (e) => { if (e.key === "Enter") doSearch(); };
$("setHistory").onchange = () => api("/api/memory/settings", { save_history: $("setHistory").checked });
$("setCommands").onchange = () => api("/api/memory/settings", { allow_commands: $("setCommands").checked });
$("btnClearHistory").onclick = async () => {
  if (confirm("Permanently delete ALL saved conversations?")) await api("/api/history/clear", {});
};
$("btnDeleteAll").onclick = async () => {
  if (confirm("Permanently delete ALL saved notes?")) { await api("/api/memory/delete_all", {}); loadMemories(); }
};
