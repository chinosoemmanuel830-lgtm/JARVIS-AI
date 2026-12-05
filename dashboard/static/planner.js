"use strict";
// Task planner panel. Uses $ and api() from app.js.
const MARKS = { done: "✓", failed: "✗", skipped: "–", pending: "·", running: "…", waiting: "?" };

function renderPlanner(s) {
  const p = s.plan, card = $("planCard");
  if (!p) { card.hidden = true; return; }
  card.hidden = false;
  $("planGoalText").textContent = p.goal;
  $("planStatus").textContent = p.status === "draft" ? "WAITING FOR YOUR APPROVAL" : p.status.toUpperCase();
  const ol = $("planSteps");
  const key = JSON.stringify(p.steps.map((x) => [x.n, x.status, x.message]));
  if (ol.dataset.key !== key) {
    ol.dataset.key = key; ol.textContent = "";
    for (const st of p.steps) {
      const li = document.createElement("li"); li.className = "pstep " + st.status;
      const head = document.createElement("span"); head.className = "pmark"; head.textContent = MARKS[st.status] || "·";
      const lvl = document.createElement("span"); lvl.className = "badge lvl" + st.level; lvl.textContent = "L" + st.level;
      const name = document.createElement("b"); name.textContent = " " + st.tool;
      const why = document.createElement("div"); why.className = "note"; why.textContent = st.message || st.why;
      li.append(head, lvl, name, why); ol.appendChild(li);
    }
  }
  $("planNotices").textContent = p.notices.length ? "Not included: " + p.notices.join("; ") : "";
}

$("btnPlan").onclick = async () => {
  const goal = $("planGoal").value.trim();
  if (!goal) return;
  $("planGoal").value = "";
  $("planNote").textContent = "Working out a plan…";
  await api("/api/chat", { text: "make a plan to " + goal });
  $("planNote").textContent = "Approve the plan in the Approval box, or say “yes”.";
};
$("btnPlanStop").onclick = () => api("/api/chat", { text: "stop the plan" });
