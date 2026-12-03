// Read-only Swarm monitor. Everything shown comes from the bridge's GET endpoints; nothing here can change Swarm.
let sel = null, last = "", follow = true, view = "log", filter = "", project = localStorage.getItem("swarm-project") || "";
let perPage = +localStorage.getItem("swarm-per-page") || 5, pageNo = 0;   // Recent list pagination, 5 rows by default
const opened = new Set();                              // tool rows the user opened stay open across refreshes
const QUIET_WARN = 5 * 60e3, QUIET_HANG = 15 * 60e3;   // the dispatcher calls 15 minutes of silence a hang
const $ = id => document.getElementById(id);
const el = (t, c, x) => { const n = document.createElement(t); if (c) n.className = c; if (x != null) n.textContent = x; return n; };
const kids = (n, ...c) => { n.append(...c.filter(Boolean)); return n; };
const cut = x => { x = typeof x === "string" ? x : JSON.stringify(x, null, 1) || ""; return x.length > 8000 ? x.slice(0, 8000) + "\n[cut]" : x; };
const j = async u => { const r = await fetch(u), d = await r.json(); if (!r.ok) throw Error(d.error); return d; };
const ago = ms => { if (ms == null || isNaN(ms)) return "–"; const s = Math.max(0, Math.round(ms / 1000));
  return s < 60 ? s + " s" : s < 3600 ? Math.floor(s / 60) + " min " + (s % 60) + " s" : Math.floor(s / 3600) + " h " + Math.floor(s % 3600 / 60) + " min"; };
const stamp = x => { const m = /^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z$/.exec(x || ""); return m ? Date.UTC(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : null; };
const clock = t => t ? new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
const day = t => t ? new Date(t).toLocaleDateString([], { day: "numeric", month: "short" }) : "";
const jobOf = s => { const m = /^(.*) \[([a-z0-9][a-z0-9-]*)\]$/.exec(s.title || ""); return m ? m[2] : s.title || s.id; };
const taskOf = s => { const m = /^(.*) \[([a-z0-9][a-z0-9-]*)\]$/.exec(s.title || ""); return m ? m[1] : s.title || s.id; };
const projOf = (st, s) => (st.runs[s.id] || {}).project || st.jobProjects[jobOf(s)] || "unsorted";
function tile(k, value, sub, tone) { $("v-" + k).textContent = value; $("s-" + k).textContent = sub || ""; $("d-" + k).className = "dot " + (tone || ""); }

// One word for a finished dispatch, worst first. It describes the run, not the quality of the work.
function verdict(r) {
  if (!r) return null;
  if (r.hang) return ["HANG", "err"];
  if (r.error) return ["UNREADABLE", "err"];
  if (r.agent_fell_back) return ["WRONG PROFILE", "err"];
  if (r.refused) return r.calls_after_refusal ? ["REFUSAL IGNORED", "err"] : ["REFUSED", "warn"];
  if (r.claimed_refusal && !(r.denied_permissions || []).length) return ["FALSE REFUSAL", "err"];
  // Scope checks (OUTSIDE / OTHER-JOB file changes) are the controller's: read in changes.txt and the dispatch output, not shown here (user request 2026-12-02).
  if (!r.report_fields_in_order) return ["NO REPORT", "warn"];
  return [r.status || "?", r.status === "DONE" ? "ok" : "warn"];
}

function lastActivity(messages) {
  let t = 0;
  for (const m of messages) { const mt = m.info.time || {}; t = Math.max(t, mt.created || 0, mt.completed || 0);
    for (const p of m.parts) { const pt = (p.state && p.state.time) || p.time || {}; t = Math.max(t, pt.start || 0, pt.end || 0); } }
  return t;
}

const short = x => String(x || "").replace(/^.*?\/swarm-job\//, "");   // paths read from the workspace, not the disk root
function toolTitle(p) {
  const s = p.state || {}, i = s.input || {};
  if (s.title) return short(s.title);
  if (i.command) return i.command;
  if (i.filePath) return short(i.filePath);
  if (i.name) return i.name;
  return "";
}

function toolRow(p) {
  const s = p.state || {}, t = s.time || {}, refused = s.status === "error" && /did not run/.test(s.error || "");
  const tone = refused || s.status === "error" ? "err" : s.status === "completed" ? "ok" : "run";
  const d = el("details", "tool" + (tone === "err" ? " err" : "")); d.open = opened.has(p.id);
  d.ontoggle = () => { d.open ? opened.add(p.id) : opened.delete(p.id); };
  const sum = kids(el("summary"), el("span", "dot " + tone), el("span", "tname", p.tool), el("span", "ttitle", toolTitle(p)),
    refused ? el("span", "badge err", "REFUSED by Swarm") : s.status === "error" ? el("span", "badge err", "error") : s.status !== "completed" ? el("span", "badge run", s.status || "pending") : null,
    el("span", "ttime", (t.start ? clock(t.start) : "") + (t.end && t.start ? " · " + ago(t.end - t.start) : "")));
  d.append(sum);
  if (s.input) d.append(el("pre", "in", cut(s.input)));
  if (s.output || s.error) d.append(el("pre", "", cut(s.output || s.error)));
  return d;
}

function textBlock(m, p) {
  if (p.synthetic || !(p.text || "").trim()) return null;
  const text = p.text.trim(), who = m.info.role === "user" ? "Brief from the controller" : p.type === "reasoning" ? "Thinking" : "Swarm";
  if (p.type === "reasoning" || (m.info.role === "user" && text.length > 400)) {
    const f = el("details", "fold"); f.open = opened.has(p.id); f.ontoggle = () => { f.open ? opened.add(p.id) : opened.delete(p.id); };
    return kids(f, el("summary", "", who + " · " + text.split("\n")[0].slice(0, 90) + (text.length > 90 ? "…" : "")), el("pre", "", cut(text)));
  }
  const report = m.info.role === "assistant" && /^STATUS:\s*(DONE|BLOCKED|PARTIAL)/.exec(text);
  const tone = report ? (report[1] === "DONE" ? "" : report[1] === "BLOCKED" ? " err" : " warn") : "";
  return kids(el("div", "card msg" + (report ? " report" + tone : "")),
    kids(el("div", "who"), el("span", "", report ? "Final report" : who), m.info.time ? el("span", "", clock(m.info.time.created)) : null,
      report ? el("span", "badge" + (tone ? tone : " ok"), report[1]) : null),
    el("div", "body", cut(text)));
}

function stat(k, v, tone) { return kids(el("div", "stat" + (tone ? " " + tone : "")), el("b", "", k), el("span", "", v)); }

function panel(s, run, busy, messages, gateCount, proj) {
  const v = verdict(run), act = lastActivity(messages), now = Date.now(), t0 = s.time.created;
  const tools = {}; let tok = 0;
  for (const m of messages) { const k = m.info.tokens; if (k) tok += (k.input || 0) + (k.output || 0);
    for (const p of m.parts) if (p.type === "tool") { const st = p.state && p.state.status === "error" && /did not run/.test(p.state.error || "") ? "refused" : (p.state && p.state.status) || "pending"; tools[st] = (tools[st] || 0) + 1; } }
  const agents = [...new Set(messages.map(m => m.info.agent).filter(Boolean))];
  const box = el("div");
  box.append(kids(el("div", "jobhead"),
    kids(el("div"), el("h2", "", taskOf(s)), kids(el("div", "sub", "job " + jobOf(s) + " · " + day(t0) + " " + clock(t0) + " · " + (agents.join(", ") || "profile unknown") + " · " + s.id), el("span", "proj", proj))),
    busy ? el("span", "badge run", "RUNNING") : v ? el("span", "badge " + v[1], v[0]) : el("span", "badge", "no dispatch record")));
  const g = el("div", "stats");
  if (busy) { const q = act ? now - act : null; g.append(stat("Quiet for", ago(q), q > QUIET_HANG ? "err" : q > QUIET_WARN ? "warn" : "")); }
  g.append(stat(busy ? "Running for" : "Took", ago((busy ? now : (act || s.time.updated)) - t0)));
  g.append(stat("Tool calls", Object.values(tools).reduce((a, b) => a + b, 0) + (tools.refused ? " · " + tools.refused + " refused" : "") + (tools.error ? " · " + tools.error + " errors" : ""), tools.refused || tools.error ? "warn" : ""));
  g.append(stat("Tokens", tok.toLocaleString()));
  if (run) {
    g.append(stat("Report", run.report_fields_in_order ? (run.text_before_status ? "in order, text before" : "in order") : "missing", run.report_fields_in_order ? "" : "warn"));
    g.append(stat("Files changed", Object.entries(run.changes || {}).filter(([k]) => k === "ALLOWED").map(([, n]) => n + " allowed").join(", ") || "none"));
    if (run.refused) g.append(stat("After refusal", run.calls_after_refusal ? run.calls_after_refusal + " more calls" : "stopped, as taught", run.calls_after_refusal ? "err" : ""));
  }
  box.append(g);
  const tabs = el("div", "tabs");
  for (const [k, label, n] of [["log", "Activity", null], ["gate", "Swarm gate", gateCount]]) {
    const b = kids(el("button", view === k ? "on" : "", label), n != null ? el("span", "count", "(" + n + ")") : null);
    b.onclick = () => { view = k; last = ""; tick(); }; tabs.append(b);
  }
  box.append(tabs);
  return box;
}

function gateTable(rows) {
  const shown = rows.filter(r => r.type !== "outcome");
  if (!shown.length) return [el("div", "card empty", "Swarm has no gate record for this session.")];
  const t = el("table"); t.append(kids(el("tr"), ...["Time", "What", "Call", "Swarm's answer"].map(x => el("th", "", x))));
  for (const r of shown) {
    if (r.type === "marker") {
      const bad = r.marker === "external_change";
      t.append(kids(el("tr", bad ? "bad" : ""), el("td", "t", clock(r.at)), el("td", "", r.marker.replace(/_/g, " ")), el("td", "", (r.files || []).join(", ")),
        el("td", "", bad ? "A Swarm state file changed outside this server: consent is OFF for every call until you confirm it" : r.decidedBy || "")));
    } else {
      const ok = r.decision === "allow", no = r.decision === "reject" || r.decision === "defer";
      t.append(kids(el("tr", no ? "bad" : ""), el("td", "t", clock(r.at)), el("td", "", r.permission || r.type), kids(el("td"), el("code", "", (r.patterns || []).join(" | ") || "")),
        kids(el("td"), el("span", "badge " + (ok ? "ok" : no ? "err" : "warn"), ok ? "allowed" : no ? "refused" : r.decision || "?"),
          el("span", "", " class " + (r.class || "?") + (r.category ? " · " + r.category.replace(/_/g, " ") : "") + (r.via === "main_agent" ? " · by your consent" : r.decidedBy ? " · " + r.decidedBy : "")))));
    }
  }
  return [kids(el("div", "card"), t)];
}

async function tick() {
  try {
    const st = await j("/api/state");
    $("conn").textContent = "connected"; $("conn-dot").className = "dot ok";
    const a = st.autonomy || {}, ext = a.externalChange || [];
    if (a.error) tile("auto", "Unknown", a.error.slice(0, 80), "warn");
    else if (a.on && ext.length) tile("auto", "Consent switched off", "outside change to " + ext.join(", "), "err");
    else tile("auto", a.on ? (a.bypass ? "On, consent given" : "On, no consent") : "Off", a.on && a.bypass ? "jobs may run" : "jobs will not start", a.on && a.bypass ? "ok" : "warn");
    const why = a.error ? null : ext.length ? "Swarm saw " + ext.join(", ") + " change outside the job server (usually the Swarm desktop app), so every call is refused."
      : !a.on ? "Autonomous mode is off for the job workspace." : !a.bypass ? "Autonomous mode is on, but without your consent." : null;
    const asig = why ? why + st.readyCommand : "";
    if ($("alert").dataset.sig !== asig) {
      $("alert").dataset.sig = asig; $("alert").style.display = why ? "block" : "none";
      const copy = el("button", "copy", "Copy");
      copy.onclick = async () => { try { await navigator.clipboard.writeText(st.readyCommand); copy.textContent = "Copied"; } catch { copy.textContent = "Select and copy"; } setTimeout(() => { copy.textContent = "Copy"; }, 2000); };
      $("alert").replaceChildren(...(why ? [el("div", "", "Jobs cannot start. " + why),
        el("small", "", "Fix it in one step: paste this into a Terminal tab, then type yes when Swarm asks. Only you can give this consent, so the monitor has no button for it."),
        kids(el("div", "cmd"), el("code", "", st.readyCommand), copy)] : []));
    }
    const n = st.permissions.length + st.questions.length;
    tile("wait", n ? n + " item" + (n > 1 ? "s" : "") : "Nothing", n ? "open Swarm to answer" : "no question or approval open", n ? "warn" : "ok");
    const counts = {}; for (const s of st.sessions) { const p = projOf(st, s); counts[p] = (counts[p] || 0) + 1; }
    if (project && !counts[project]) counts[project] = 0;
    const want = [["", "All projects · " + st.sessions.length], ...Object.keys(counts).sort().map(p => [p, p + " · " + counts[p]])];
    const sig = JSON.stringify(want);
    if ($("proj").dataset.sig !== sig) { $("proj").dataset.sig = sig; $("proj").replaceChildren(...want.map(([v, t]) => { const o = el("option", "", t); o.value = v; return o; })); }
    $("proj").value = project;
    const inProj = s => !project || projOf(st, s) === project;
    const busyIds = Object.entries(st.status).filter(([, v]) => v && v.type && v.type !== "idle").map(([k]) => k);
    const busyHere = st.sessions.filter(s => busyIds.includes(s.id) && inProj(s));
    tile("busy", busyHere.length ? String(busyHere.length) : "None", busyHere.length ? busyHere.map(taskOf).join(", ") : (project ? "idle in " + project : "idle"), busyHere.length ? "run" : "");
    const done = Object.values(st.runs).filter(r => r.end && (!project || r.project === project)).sort((x, y) => (y.end || "").localeCompare(x.end || ""))[0];
    if (done) { const v = verdict(done); tile("last", done.job_id + " · " + v[0], clock(stamp(done.end)) + " · took " + ago(stamp(done.end) - stamp(done.start)), v[1]); } else tile("last", "None yet", "", "");

    st.sessions.sort((x, y) => y.time.updated - x.time.updated); if (!sel || !st.sessions.some(x => x.id === sel && inProj(x))) { const first = st.sessions.find(inProj); sel = first ? first.id : null; }
    const shown = st.sessions.filter(inProj).filter(s => !filter || (s.title || "").toLowerCase().includes(filter));
    const groups = [["Running", shown.filter(s => busyIds.includes(s.id))], ["Recent", shown.filter(s => !busyIds.includes(s.id))]];
    const nav = [];
    for (const [name, all] of groups) {
      if (!all.length) continue; nav.push(el("div", "group", name + " · " + all.length));
      let list = all;
      if (name === "Recent") { const pages = Math.max(1, Math.ceil(all.length / perPage)); pageNo = Math.min(pageNo, pages - 1); list = all.slice(pageNo * perPage, (pageNo + 1) * perPage); }
      for (const s of list) {
        const run = st.runs[s.id], v = verdict(run), busy = busyIds.includes(s.id), tone = busy ? "run" : v ? v[1] : "";
        const b = el("button", "job " + tone + (s.id === sel ? " on" : ""));
        b.append(kids(el("div", "name"), el("span", "", (s.parentID ? "↳ " : "") + taskOf(s)), busy ? el("span", "badge run", "running") : v ? el("span", "badge " + v[1], v[0]) : null),
          kids(el("div", "meta", (taskOf(s) !== jobOf(s) ? jobOf(s) + " · " : "") + day(s.time.created) + " " + clock(s.time.created) + (run && run.start && run.end ? " · " + ago(stamp(run.end) - stamp(run.start)) : "")), project ? null : el("span", "proj", projOf(st, s))));
        b.onclick = () => { sel = s.id; last = ""; tick(); };
        nav.push(b);
      }
    }
    const recentAll = groups[1][1];
    if (recentAll.length) {
      const pages = Math.max(1, Math.ceil(recentAll.length / perPage));
      const prev = el("button", "pg", "‹"), next = el("button", "pg", "›"), size = el("select", "pgsize");
      for (const n of [5, 10, 20]) { const o = el("option", "", n + " / page"); o.value = n; size.append(o); } size.value = perPage;
      prev.disabled = pageNo === 0; next.disabled = pageNo >= pages - 1;
      prev.onclick = () => { pageNo--; tick(); }; next.onclick = () => { pageNo++; tick(); };
      size.onchange = e => { perPage = +e.target.value; localStorage.setItem("swarm-per-page", perPage); pageNo = 0; tick(); };
      nav.push(kids(el("div", "pager"), prev, el("span", "pginfo", "Page " + (pageNo + 1) + " of " + pages), next, size));
    }
    if (!nav.length) nav.push(el("div", "empty", st.sessions.length ? "No job matches this project and filter." : "No jobs yet in this folder."));
    $("nav").replaceChildren(...nav);

    const s = st.sessions.find(x => x.id === sel);
    if (s) {
      const busy = busyIds.includes(sel);
      const [d, g] = await Promise.all([j("/api/session/" + sel), j("/api/gate/" + sel)]);
      $("panel").replaceChildren(panel(s, st.runs[sel], busy, d.messages, g.gate.filter(r => r.type !== "outcome").length, projOf(st, s)));
      const k = view + JSON.stringify(view === "gate" ? g : d);
      if (k !== last) { last = k; follow = innerHeight + scrollY >= document.body.scrollHeight - 80;
        $("todo").replaceChildren(...(view === "log" ? d.todo.map(t => el("div", "", (t.status === "completed" ? "☑ " : t.status === "in_progress" ? "▶ " : "☐ ") + t.content)) : []));
        if (view === "gate") $("log").replaceChildren(...gateTable(g.gate));
        else { const out = [];
          for (const m of d.messages) { if (m.info.error) out.push(el("div", "card msg note err", cut(m.info.error)));
            for (const p of m.parts) { const n = p.type === "tool" ? toolRow(p) : (p.type === "text" || p.type === "reasoning") ? textBlock(m, p) : null; if (n) out.push(n); } }
          $("log").replaceChildren(...(out.length ? out : [el("div", "card empty", "Nothing yet.")])); }
        if (follow && view === "log" && busy) scrollTo(0, document.body.scrollHeight); }
    } else if (last !== "none") {
      last = "none"; $("panel").replaceChildren(el("div", "empty", project ? "No job in " + project + " yet." : "Choose a job on the left."));
      $("todo").replaceChildren(); $("log").replaceChildren();
    }
    $("time").textContent = "updated " + clock(Date.now());
  } catch (e) { $("conn").textContent = "Swarm unreachable: " + e.message; $("conn-dot").className = "dot err"; }
}

// Missions page: read-only progress from controller-written snapshots (/api/missions).
const ST = ["done", "running", "needs-review", "blocked", "pending", "dropped"];
const page = () => location.hash === "#missions" ? "missions" : "jobs";
function showPage() { const p = page(); $("jobsView").hidden = p !== "jobs"; $("missionsView").hidden = p !== "missions";
  $("pg-jobs").className = p === "jobs" ? "on" : ""; $("pg-missions").className = p === "missions" ? "on" : ""; }
addEventListener("hashchange", () => { showPage(); last = ""; tick(); });
function missionCard(m) {
  const rows = m.rows || [], c = {}; for (const r of rows) c[r.status] = (c[r.status] || 0) + 1;
  const total = rows.length, done = c.done || 0;
  const head = kids(el("div", "mhead"), el("h2", "", m.title || m.id), el("span", "badge " + (m.status === "done" ? "ok" : m.status === "running" ? "run" : ""), m.status || "?"),
    el("span", "upd", (m.project ? m.project + " · " : "") + "updated " + (m.updatedAt || "?")));
  const bar = el("div", "bar"); for (const k of ST) if (c[k] && k !== "pending" && k !== "dropped") { const i = el("i", k); i.style.width = (100 * c[k] / total) + "%"; i.title = k + ": " + c[k]; bar.append(i); }
  const counts = kids(el("div", "mcounts"), el("b", "", m.filteredFrom != null ? total + " of " + m.filteredFrom + " rows match the filter" : done + " of " + total + " done (" + Math.round(100 * done / Math.max(1, total)) + "%)"),
    ...ST.filter(k => c[k]).map(k => el("span", "badge " + (k === "done" ? "ok" : k === "running" ? "run" : k === "pending" || k === "dropped" ? "" : "err"), k + " " + c[k])));
  const byWave = {}; for (const r of rows) (byWave[r.wave || 0] = byWave[r.wave || 0] || []).push(r);
  const waves = kids(el("div", "waves"), ...Object.keys(byWave).sort((x, y) => x - y).map(w => kids(el("div", "wave"), el("b", "", "Wave " + w),
    ...byWave[w].map(r => { const n = kids(el("div", "row " + r.status), el("span", "rid", r.id), el("span", "rt", r.title), el("span", "rj", (r.jobs || []).length ? (r.jobs.length + " job" + (r.jobs.length > 1 ? "s" : "")) : ""));
      n.title = [r.id + " · " + r.status + (r.agent ? " · " + r.agent + "/" + r.tier : ""), r.title, (r.jobs || []).join("\n"), r.note || ""].filter(Boolean).join("\n"); return n; }))));
  const open = (m.findings || []).filter(f => f.status !== "closed" && f.status !== "resolved");
  const find = open.length ? kids(el("div", "mfind"), el("b", "", "Open findings · " + open.length), ...open.map(f => el("div", "", f.id + " (" + f.severity + ") " + f.title))) : null;
  return kids(el("div", "card"), head, bar, counts, waves, find, m.note ? el("p", "note", m.note) : null);
}
let mProject = localStorage.getItem("swarm-m-project") || "", mId = localStorage.getItem("swarm-m-id") || "", mFilter = "";
function missionBar(all) {
  const projects = [...new Set(all.map(m => m.project || "unsorted"))].sort();
  if (mProject && !projects.includes(mProject)) mProject = "";
  const inP = all.filter(m => !mProject || (m.project || "unsorted") === mProject);
  if (mId && !inP.some(m => m.id === mId)) mId = "";
  const ps = el("select", "", null), ms = el("select", "", null), q = el("input", "", null);
  for (const [v, t] of [["", "All projects · " + all.length], ...projects.map(p => [p, p + " · " + all.filter(m => (m.project || "unsorted") === p).length])]) { const o = el("option", "", t); o.value = v; ps.append(o); }
  for (const [v, t] of [["", "All missions · " + inP.length], ...inP.map(m => [m.id, (m.title || m.id) + " (" + m.status + ")"])]) { const o = el("option", "", t); o.value = v; ms.append(o); }
  ps.value = mProject; ms.value = mId; q.placeholder = "Filter rows (id, title, status, job)"; q.value = mFilter;
  ps.onchange = e => { mProject = e.target.value; mId = ""; localStorage.setItem("swarm-m-project", mProject); localStorage.setItem("swarm-m-id", ""); $("missionsView").dataset.sig = ""; missionsTick(); };
  ms.onchange = e => { mId = e.target.value; localStorage.setItem("swarm-m-id", mId); $("missionsView").dataset.sig = ""; missionsTick(); };
  q.oninput = e => { mFilter = e.target.value.trim().toLowerCase(); $("missionsView").dataset.sig = ""; missionsTick(); };
  return { bar: kids(el("div", "card mbar"), ps, ms, q), shown: inP.filter(m => !mId || m.id === mId) };
}
function filtered(m) { if (!mFilter) return m; const hit = r => [r.id, r.title, r.status, ...(r.jobs || [])].join(" ").toLowerCase().includes(mFilter);
  return Object.assign({}, m, { rows: (m.rows || []).filter(hit), filteredFrom: (m.rows || []).length }); }
async function missionsTick() {
  try { const d = await j("/api/missions"); $("conn").textContent = "connected"; $("conn-dot").className = "dot ok";
    const sig = JSON.stringify(d) + mProject + mId + mFilter; if ($("missionsView").dataset.sig !== sig) { $("missionsView").dataset.sig = sig;
      const focus = document.activeElement && document.activeElement.closest && document.activeElement.closest(".mbar") ? document.activeElement.tagName : null;
      const { bar, shown } = missionBar(d.missions);
      $("missionsView").replaceChildren(bar, ...(shown.length ? shown.map(m => missionCard(filtered(m))) : [el("div", "card empty", d.missions.length ? "No mission matches this project and mission." : "No mission snapshot yet. The controller writes one per mission to missions/ in the kit home (mission_snapshot.py).")]));
      if (focus === "INPUT") { const i = $("missionsView").querySelector(".mbar input"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }
    $("time").textContent = "updated " + clock(Date.now());
  } catch (e) { $("conn").textContent = "monitor unreachable: " + e.message; $("conn-dot").className = "dot err"; }
}
showPage();
$("q").oninput = e => { filter = e.target.value.trim().toLowerCase(); pageNo = 0; tick(); };
$("proj").onchange = e => { project = e.target.value; localStorage.setItem("swarm-project", project); sel = null; last = ""; pageNo = 0; tick(); };
(async () => { for (;;) { await (page() === "missions" ? missionsTick() : tick()); await new Promise(r => setTimeout(r, 2000)); } })();
