"use strict";
// Camera panel. Uses $ and api() from app.js. The live picture is only requested while the camera is on.
let camStreaming = false;

function renderCamera(s) {
  const c = s.camera, on = c.on;
  const chip = $("chipCam");
  chip.textContent = on ? "● CAMERA ON" : "CAMERA OFF";
  chip.className = "chip " + (on ? "rec" : "");
  $("camDot").className = "cam-dot" + (on ? " on" : "");
  $("btnCam").textContent = on ? "TURN OFF" : "TURN ON";
  const img = $("camImg");
  if (on && !camStreaming) {
    camStreaming = true;
    img.src = "/api/camera/stream?t=" + Date.now();
    img.hidden = false; $("camOff").hidden = true;
  } else if (!on && camStreaming) {
    camStreaming = false;
    img.removeAttribute("src"); img.hidden = true; $("camOff").hidden = false;
  }
  if (on) {
    const m = Math.floor(c.auto_off_in / 60), sec = String(c.auto_off_in % 60).padStart(2, "0");
    $("camInfo").textContent = `Movement ${c.motion}% · ` +
      (c.face_detection ? (c.person_present ? `Face seen (${c.faces})` : "No face") : "Face check unavailable") +
      ` · auto-off in ${m}:${sec}`;
  } else {
    $("camInfo").textContent = c.error || "";
  }
  if (document.activeElement !== $("chkCamCloud")) $("chkCamCloud").checked = s.camera_cloud;
  document.querySelectorAll("#camActions button").forEach((b) => (b.disabled = !on && b.dataset.say !== "what do you see" ? true : false));
}

$("btnCam").onclick = async () => {
  const turningOn = $("btnCam").textContent === "TURN ON";
  const r = await api("/api/camera/toggle", { on: turningOn });
  if (!r.ok && r.message) $("camInfo").textContent = r.message;
};
$("chkCamCloud").onchange = () => api("/api/camera/settings", { cloud: $("chkCamCloud").checked });
document.querySelectorAll("#camActions button").forEach((b) => (b.onclick = () => api("/api/chat", { text: b.dataset.say })));
$("camImg").onerror = () => { camStreaming = false; };
