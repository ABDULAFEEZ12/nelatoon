// Nelavista Studio dashboard: plain JS, polls the REST API while a job is active.
const $ = (id) => document.getElementById(id);
const BUSY = ["queued", "planning", "building", "render_queued", "rendering"];
let currentId = null;
let pollTimer = null;
let lastVideoStamp = null;

async function api(path, opts = {}) {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json();
}

// ---------- theme
try { const t = localStorage.getItem("nv-theme"); if (t) document.documentElement.dataset.theme = t; } catch {}
$("theme").onclick = () => {
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  const cur = document.documentElement.dataset.theme || (dark ? "dark" : "light");
  const next = cur === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("nv-theme", next); } catch {}
};

// ---------- health
async function loadHealth() {
  try {
    const h = await api("/health");
    const r = h.render;
    $("health").textContent = `AI: ${h.ai_provider} · Render: ${r.provider} ${r.ok ? "✓ " + (r.blender || "") : "✗ Blender not reachable"} · ${h.engine}`;
    $("health").style.color = r.ok ? "" : "var(--error)";
  } catch (e) { $("health").textContent = "backend unreachable"; }
}

// ---------- jobs list
async function loadJobs() {
  const jobs = await api("/jobs");
  $("jobs").innerHTML = "";
  for (const j of jobs) {
    const li = document.createElement("li");
    li.className = j.id === currentId ? "active" : "";
    li.innerHTML = `<div></div><small></small>`;
    li.firstChild.textContent = j.project_name;
    li.lastChild.textContent = `${j.status} · ${j.id}`;
    li.onclick = () => selectJob(j.id);
    $("jobs").appendChild(li);
  }
}

// ---------- create
async function create(mode) {
  const body = {
    project_name: $("project").value, prompt: $("prompt").value, mode,
    aspect_ratio: $("aspect").value,
    duration_s: $("duration").value ? Number($("duration").value) : null,
  };
  try {
    const job = await api("/jobs", { method: "POST", body });
    lastVideoStamp = null;
    await selectJob(job.id);
  } catch (e) { alert(e.message); }
}
$("generate").onclick = () => create("ai");
$("smoke").onclick = () => create("smoke");

async function action(path, body) {
  try { await api(`/jobs/${currentId}${path}`, { method: "POST", body }); refresh(); }
  catch (e) { alert(e.message); }
}
$("renderPreview").onclick = () => action("/render", { quality: "preview" });
$("renderFinal").onclick = () => action("/render", { quality: "final" });
$("retry").onclick = () => action("/retry", { regenerate_plan: false });
$("replan").onclick = () => action("/retry", { regenerate_plan: true });

// ---------- view
async function selectJob(id) {
  currentId = id;
  lastVideoStamp = null;
  await refresh();
}

function render(job) {
  $("statusCard").hidden = false;
  $("jobTitle").textContent = `${job.project_name} — ${job.id}`;
  $("status").textContent = job.status;
  $("bar").style.width = `${Math.round((job.progress || 0) * 100)}%`;
  $("message").textContent = job.message || "";
  $("error").hidden = !job.error;
  $("error").textContent = job.error || "";

  const busy = BUSY.includes(job.status);
  const built = job.files.includes("scene_graph.json") && job.previews.length > 0;
  $("renderPreview").disabled = busy || !built;
  $("renderFinal").disabled = busy || !built;
  $("retry").hidden = job.status !== "failed";
  $("replan").hidden = busy || job.mode !== "ai";

  const stamp = job.previews.join(",") + job.updated_at;
  const grid = $("previews");
  if (grid.dataset.stamp !== stamp) {
    grid.dataset.stamp = stamp;
    grid.innerHTML = "";
    const shots = job.plan ? job.plan.shots : [];
    job.previews.forEach((name, i) => {
      const fig = document.createElement("figure");
      const img = document.createElement("img");
      img.src = `/api/jobs/${job.id}/files/${name}?t=${encodeURIComponent(job.updated_at)}`;
      const cap = document.createElement("figcaption");
      const s = shots[i];
      cap.textContent = s ? `${i + 1}. ${s.camera.shot_type} — ${s.description}` : name;
      fig.append(img, cap);
      grid.appendChild(fig);
    });
    if (!job.previews.length) grid.innerHTML = `<div class="muted">No preview yet.</div>`;
  }

  if (job.has_video && job.status === "done" && lastVideoStamp !== job.updated_at) {
    lastVideoStamp = job.updated_at;
    $("video").src = `/api/jobs/${job.id}/files/video.mp4?t=${encodeURIComponent(job.updated_at)}`;
    $("video").hidden = false; $("noVideo").hidden = true;
  } else if (!job.has_video) {
    $("video").hidden = true; $("video").removeAttribute("src"); $("noVideo").hidden = false;
  }

  $("plan").textContent = job.plan ? JSON.stringify(job.plan, null, 2) : "(no plan yet)";
  $("log").textContent = job.log_tail.join("\n");
  return busy;
}

async function refresh() {
  clearTimeout(pollTimer);
  if (!currentId) return;
  try {
    const job = await api(`/jobs/${currentId}`);
    const busy = render(job);
    loadJobs();
    if (busy) pollTimer = setTimeout(refresh, 1200);
  } catch (e) {
    $("message").textContent = "Lost contact with backend: " + e.message;
    pollTimer = setTimeout(refresh, 3000);
  }
}

loadHealth();
loadJobs().then(async () => {
  const first = document.querySelector("#jobs li");
  if (first) first.click();
});
