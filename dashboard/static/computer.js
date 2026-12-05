"use strict";
// Computer panel: live meters, approved lists, and the approval box. Uses $ and api() from app.js.
let lastPendingId = null;

function renderComputer(s) {
  const box = $("pendingBox");
  if (s.pending) {
    box.hidden = false;
    box.dataset.id = s.pending.id;
    $("pendingText").textContent = s.pending.description;
    $("pendingTimer").textContent = s.pending.seconds_left;
    lastPendingId = s.pending.id;
  } else {
    box.hidden = true;
    lastPendingId = null;
  }
  if (document.activeElement !== $("chkComputer")) $("chkComputer").checked = s.computer_enabled;
}

function setMeter(barId, valId, percent, label) {
  const bar = $(barId);
  if (percent === undefined || percent === null) { $(valId).textContent = "—"; bar.style.width = "0"; return; }
  bar.style.width = Math.max(0, Math.min(100, percent)) + "%";
  bar.className = percent > 85 ? "hot" : "";
  $(valId).textContent = label || Math.round(percent) + "%";
}

async function loadSystem() {
  try {
    const r = await api("/api/computer/system");
    setMeter("barCpu", "valCpu", r.cpu_percent);
    setMeter("barRam", "valRam", r.ram_percent);
    setMeter("barDisk", "valDisk", r.disk_percent, r.disk_free_gb !== undefined ? r.disk_free_gb + " GB free" : null);
    $("battLine").textContent = !r.psutil ? "Install psutil for CPU and RAM readings." :
      r.battery_percent == null ? "" : `Battery: ${r.battery_percent}% (${r.plugged ? "charging" : "on battery"})`;
  } catch (e) { /* the main loop shows backend problems */ }
}

async function loadPermissions() {
  const r = await api("/api/computer/permissions");
  const apps = $("appButtons"), folders = $("folderList");
  apps.textContent = ""; folders.textContent = "";
  if (r.error) { folders.textContent = r.error; return; }
  if (!r.apps.length) { const n = document.createElement("span"); n.className = "note"; n.textContent = "No apps approved yet."; apps.appendChild(n); }
  for (const name of r.apps) {
    const b = document.createElement("button"); b.className = "ghost"; b.textContent = name.toUpperCase();
    b.onclick = () => api("/api/chat", { text: "open " + name });
    apps.appendChild(b);
  }
  for (const f of r.folders) { const li = document.createElement("li"); li.textContent = f; folders.appendChild(li); }
  if (!r.folders.length) folders.textContent = "No folders approved yet.";
}

$("btnApprove").onclick = () => api("/api/computer/confirm", { id: Number($("pendingBox").dataset.id), approve: true });
$("btnDeny").onclick = () => api("/api/computer/confirm", { id: Number($("pendingBox").dataset.id), approve: false });
$("chkComputer").onchange = () => api("/api/computer/enabled", { enabled: $("chkComputer").checked });
$("btnPermRefresh").onclick = loadPermissions;

loadPermissions(); loadSystem(); setInterval(loadSystem, 3000);
