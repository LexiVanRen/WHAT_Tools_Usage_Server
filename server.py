#!/usr/bin/env python3
"""
WHAT Tools usage tracker.

Pure Python standard library - no pip installs needed (no Flask etc).
Run with:  python3 server.py
Then open: http://localhost:8000/WHAT_tools_overview/

Endpoints
---------
GET/POST /api/WHAT_tools_action/{username}_{app_name}
    Records one "usage event" for that user + app, timestamped now.
    username is forced to lowercase, app_name is forced to Capitalised.
    Example: /api/WHAT_tools_action/john_slack  ->  saved as john / Slack

GET /api/WHAT_tools_data
    Returns the raw JSON store (used by the dashboard page itself).

GET /WHAT_tools_overview/
    A nice HTML dashboard: per-user/per-app totals + a daily usage ledger.
"""

import json
import os
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HOST = "0.0.0.0"
PORT = 8000
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "usage_data.json")

_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# Storage helpers
# --------------------------------------------------------------------------- #
def load_data():
    if not os.path.exists(DATA_FILE):
        return {"events": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"events": []}


def save_data(data):
    tmp_path = DATA_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp_path, DATA_FILE)


def record_event(username: str, app_name: str):
    username = username.strip().lower()
    app_name = app_name.strip().capitalize()
    now = datetime.now()
    event = {
        "username": username,
        "app_name": app_name,
        "timestamp": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
    }
    with _lock:
        data = load_data()
        data["events"].append(event)
        save_data(data)
    return event


# --------------------------------------------------------------------------- #
# HTML dashboard (self-contained: CSS + vanilla JS, fetches /api/WHAT_tools_data)
# --------------------------------------------------------------------------- #
OVERVIEW_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>WHAT Tools &mdash; Usage Ledger</title>
<style>
  :root{
    --bg: #10141a;
    --panel: #161c24;
    --panel-2: #1c232d;
    --line: #262f3b;
    --text: #e7edf3;
    --text-dim: #8695a7;
    --teal: #5eead4;
    --amber: #f5a623;
    --rose: #f5719c;
    --violet: #a78bfa;
    --blue: #60a5fa;
    --mono: ui-monospace, SFMono-Regular, "Space Mono", Menlo, Consolas, monospace;
    --sans: "Space Grotesk", "Inter", system-ui, -apple-system, sans-serif;
  }
  *{box-sizing:border-box;}
  body{
    margin:0;
    background:
      radial-gradient(1200px 600px at 85% -10%, rgba(94,234,212,0.06), transparent),
      var(--bg);
    color:var(--text);
    font-family:var(--sans);
    padding:40px 24px 80px;
  }
  .wrap{max-width:1180px;margin:0 auto;}

  header.top{
    display:flex;
    justify-content:space-between;
    align-items:flex-end;
    gap:20px;
    border-bottom:1px solid var(--line);
    padding-bottom:22px;
    margin-bottom:30px;
    flex-wrap:wrap;
  }
  .eyebrow{
    font-family:var(--mono);
    font-size:12px;
    letter-spacing:.14em;
    color:var(--teal);
    text-transform:uppercase;
    margin:0 0 8px;
  }
  h1{
    font-size:34px;
    margin:0;
    font-weight:700;
    letter-spacing:-0.01em;
  }
  .sub{color:var(--text-dim); font-size:14px; margin-top:6px; max-width:520px;}
  .clock{
    font-family:var(--mono);
    font-size:13px;
    color:var(--text-dim);
    text-align:right;
  }
  .clock span{color:var(--text);}

  .stat-row{
    display:grid;
    grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
    gap:14px;
    margin-bottom:34px;
  }
  .stat{
    background:var(--panel);
    border:1px solid var(--line);
    border-radius:10px;
    padding:16px 18px;
  }
  .stat .num{font-family:var(--mono); font-size:28px; font-weight:600;}
  .stat .lbl{color:var(--text-dim); font-size:12px; text-transform:uppercase; letter-spacing:.08em; margin-top:4px;}
  .stat.teal .num{color:var(--teal);}
  .stat.amber .num{color:var(--amber);}
  .stat.rose .num{color:var(--rose);}
  .stat.violet .num{color:var(--violet);}

  section{margin-bottom:40px;}
  .section-head{
    display:flex;
    align-items:baseline;
    gap:10px;
    margin-bottom:14px;
  }
  .section-head .idx{font-family:var(--mono); color:var(--teal); font-size:13px;}
  .section-head h2{font-size:17px; margin:0; font-weight:600;}
  .section-head .hint{color:var(--text-dim); font-size:12px; margin-left:auto; font-family:var(--mono);}

  .panel{
    background:var(--panel);
    border:1px solid var(--line);
    border-radius:12px;
    padding:20px;
    overflow-x:auto;
  }

  table{border-collapse:collapse; width:100%; font-size:13px;}
  th,td{padding:9px 12px; text-align:left; border-bottom:1px solid var(--line); white-space:nowrap;}
  th{
    font-family:var(--mono);
    font-size:11px;
    text-transform:uppercase;
    letter-spacing:.06em;
    color:var(--text-dim);
    font-weight:500;
  }
  td.num-cell{font-family:var(--mono); text-align:center;}
  tr:last-child td{border-bottom:none;}
  tr:hover td{background:var(--panel-2);}
  .app-pill{
    display:inline-block;
    padding:2px 9px;
    border-radius:999px;
    font-size:11px;
    font-family:var(--mono);
    border:1px solid var(--line);
  }

  /* daily ledger - punch-card style day columns */
  .ledger{
    display:flex;
    gap:10px;
    overflow-x:auto;
    padding-bottom:6px;
  }
  .day-col{
    min-width:92px;
    display:flex;
    flex-direction:column;
    align-items:stretch;
  }
  .day-col .day-label{
    font-family:var(--mono);
    font-size:11px;
    color:var(--text-dim);
    text-align:center;
    margin-bottom:8px;
  }
  .day-col .day-total{
    font-family:var(--mono);
    font-size:11px;
    text-align:center;
    color:var(--text);
    margin-top:6px;
  }
  .stack{
    display:flex;
    flex-direction:column-reverse;
    gap:2px;
    height:180px;
    justify-content:flex-start;
    border-bottom:1px dashed var(--line);
  }
  .seg{
    border-radius:3px;
    min-height:4px;
    position:relative;
    cursor:pointer;
  }
  .chart-tooltip{
    position:fixed;
    display:none;
    background:#000;
    color:#fff;
    font-family:var(--mono);
    font-size:11px;
    padding:5px 9px;
    border-radius:5px;
    white-space:nowrap;
    pointer-events:none;
    z-index:9999;
    box-shadow:0 4px 14px rgba(0,0,0,0.4);
  }

  .legend{display:flex; flex-wrap:wrap; gap:14px; margin-top:16px;}
  .legend .item{display:flex; align-items:center; gap:6px; font-family:var(--mono); font-size:11px; color:var(--text-dim);}
  .legend .dot{width:9px; height:9px; border-radius:3px; display:inline-block;}

  .feed{max-height:340px; overflow-y:auto;}
  .feed table{font-family:var(--mono);}

  .empty{
    color:var(--text-dim);
    font-family:var(--mono);
    font-size:13px;
    padding:30px 0;
    text-align:center;
  }

  footer{
    margin-top:50px;
    border-top:1px solid var(--line);
    padding-top:16px;
    color:var(--text-dim);
    font-size:11px;
    font-family:var(--mono);
    display:flex;
    justify-content:space-between;
    flex-wrap:wrap;
    gap:8px;
  }
  code.inline{
    background:var(--panel-2);
    border:1px solid var(--line);
    padding:1px 6px;
    border-radius:4px;
    font-family:var(--mono);
  }

  /* user filter bar */
  .filter-bar{
    display:flex;
    align-items:center;
    gap:12px;
    background:var(--panel);
    border:1px solid var(--line);
    border-radius:10px;
    padding:14px 18px;
    margin-bottom:30px;
    flex-wrap:wrap;
  }
  .filter-bar label{
    font-family:var(--mono);
    font-size:11px;
    text-transform:uppercase;
    letter-spacing:.08em;
    color:var(--text-dim);
  }
  .filter-bar select{
    background:var(--panel-2);
    color:var(--text);
    border:1px solid var(--line);
    border-radius:7px;
    padding:7px 12px;
    font-family:var(--mono);
    font-size:13px;
    min-width:180px;
    cursor:pointer;
  }
  .filter-bar select:focus-visible{outline:2px solid var(--teal); outline-offset:2px;}
  .filter-bar .clear-btn{
    background:transparent;
    border:1px solid var(--line);
    color:var(--text-dim);
    font-family:var(--mono);
    font-size:12px;
    padding:6px 12px;
    border-radius:7px;
    cursor:pointer;
  }
  .filter-bar .clear-btn:hover{color:var(--rose); border-color:var(--rose);}
  .filter-bar .clear-btn:focus-visible{outline:2px solid var(--teal); outline-offset:2px;}
  .filter-bar .active-tag{
    font-family:var(--mono);
    font-size:12px;
    color:var(--teal);
    background:rgba(94,234,212,0.1);
    border:1px solid rgba(94,234,212,0.35);
    padding:4px 10px;
    border-radius:999px;
  }

  /* user focus panel */
  #focus-section{display:none;}
  .focus-grid{
    display:grid;
    grid-template-columns:1fr 1.4fr;
    gap:20px;
  }
  @media (max-width:720px){ .focus-grid{grid-template-columns:1fr;} }
  .focus-side .num{font-family:var(--mono); font-size:30px; font-weight:600; color:var(--teal);}
  .focus-side .lbl{color:var(--text-dim); font-size:12px; text-transform:uppercase; letter-spacing:.08em; margin:2px 0 16px;}
  .focus-side .meta-row{
    display:flex;
    justify-content:space-between;
    font-family:var(--mono);
    font-size:12px;
    color:var(--text-dim);
    padding:6px 0;
    border-bottom:1px solid var(--line);
  }
  .focus-side .meta-row span:last-child{color:var(--text);}
  .app-bar-row{display:flex; align-items:center; gap:10px; margin-bottom:10px;}
  .app-bar-row .app-name{
    width:110px;
    font-family:var(--mono);
    font-size:12px;
    flex-shrink:0;
    text-align:right;
  }
  .app-bar-track{
    flex:1;
    background:var(--panel-2);
    border-radius:5px;
    height:16px;
    overflow:hidden;
    border:1px solid var(--line);
  }
  .app-bar-fill{height:100%; border-radius:5px 0 0 5px;}
  .app-bar-count{
    font-family:var(--mono);
    font-size:12px;
    color:var(--text-dim);
    width:28px;
  }
</style>
</head>
<body>
<div class="wrap">

  <header class="top">
    <div>
      <p class="eyebrow">// internal telemetry</p>
      <h1>WHAT Tools Ledger</h1>
      <p class="sub">Who used which tool, how often, and when &mdash; refreshed automatically every 15s.</p>
    </div>
    <div class="clock">
      last refresh<br><span id="last-refresh">&mdash;</span>
    </div>
  </header>

  <div class="filter-bar">
    <label for="user-filter">Filter by user</label>
    <select id="user-filter">
      <option value="">All users</option>
    </select>
    <label for="time-filter">Time range</label>
    <select id="time-filter">
      <option value="last14" selected>Last 14 days</option>
      <option value="last7">Last 7 days</option>
      <option value="last30">Last 30 days</option>
      <option value="all">All time</option>
      <optgroup label="By month" id="month-group"></optgroup>
    </select>
    <button class="clear-btn" id="clear-filter" type="button">Clear</button>
    <span class="active-tag" id="active-tag" style="display:none;"></span>
  </div>

  <div class="chart-tooltip" id="chart-tooltip"></div>

  <div class="stat-row" id="stat-row"></div>

  <section id="focus-section">
    <div class="section-head">
      <span class="idx">00</span>
      <h2 id="focus-title">User focus</h2>
      <span class="hint">this user only</span>
    </div>
    <div class="panel focus-grid">
      <div class="focus-side" id="focus-side"></div>
      <div class="focus-apps" id="focus-apps"></div>
    </div>
  </section>

  <section>
    <div class="section-head">
      <span class="idx">01</span>
      <h2>Daily ledger</h2>
      <span class="hint">stacked by app &middot; hover a block for detail</span>
    </div>
    <div class="panel">
      <div class="ledger" id="ledger"></div>
      <div class="legend" id="legend"></div>
    </div>
  </section>

  <section>
    <div class="section-head">
      <span class="idx">02</span>
      <h2>User &times; App totals</h2>
      <span class="hint">lifetime usage counts</span>
    </div>
    <div class="panel">
      <div id="matrix"></div>
    </div>
  </section>

  <section>
    <div class="section-head">
      <span class="idx">03</span>
      <h2>Recent activity</h2>
      <span class="hint">most recent first</span>
    </div>
    <div class="panel feed">
      <div id="feed"></div>
    </div>
  </section>

  <footer>
    <div>record an event: <code class="inline">/api/WHAT_tools_action/{username}_{app_name}</code></div>
    <div id="total-events-foot"></div>
  </footer>
</div>

<script>
const PALETTE = ["#5eead4","#f5a623","#f5719c","#a78bfa","#60a5fa","#84cc16","#fb923c","#38bdf8","#e879f9","#facc15"];

function colorFor(name, knownApps){
  const idx = knownApps.indexOf(name);
  return PALETTE[idx % PALETTE.length];
}

function fmtDay(iso){
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString(undefined,{month:"short", day:"numeric"});
}

function bindSegTooltips(){
  const tooltip = document.getElementById("chart-tooltip");
  const position = (e) => {
    const pad = 16;
    let x = e.clientX + pad;
    let y = e.clientY - 12;
    // keep it on-screen near the right/bottom edges
    const maxX = window.innerWidth - tooltip.offsetWidth - 10;
    if (x > maxX) x = e.clientX - tooltip.offsetWidth - pad;
    tooltip.style.left = x + "px";
    tooltip.style.top = y + "px";
  };
  document.querySelectorAll("#ledger .seg").forEach(seg => {
    seg.addEventListener("mouseenter", (e) => {
      tooltip.textContent = seg.getAttribute("data-tip");
      tooltip.style.display = "block";
      position(e);
    });
    seg.addEventListener("mousemove", position);
    seg.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
}

let allEvents = [];
let currentFilter = "";
let currentTimeFilter = "last14";

function localYmd(date){
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function addDays(date, days){
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
}

function humanDay(ymd){
  const d = new Date(ymd + "T00:00:00");
  return d.toLocaleDateString(undefined, {month:"short", day:"numeric"});
}

function getTimeWindow(value){
  if (!value || value === "all") return null;
  if (value.startsWith("month:")){
    const ym = value.slice(6);
    return {type:"month", start: ym + "-01", end: null, label: monthLabel(ym)};
  }
  const daysMap = {last7:7, last14:14, last30:30};
  const span = daysMap[value];
  if (!span) return null;
  const end = new Date();
  end.setHours(12,0,0,0);
  const start = addDays(end, -(span - 1));
  return {type:"days", start: localYmd(start), end: localYmd(end), label: timeFilterLabel(value)};
}

async function loadData(){
  const res = await fetch("/api/WHAT_tools_data");
  const data = await res.json();
  allEvents = data.events || [];
  populateUserFilter(allEvents);
  populateMonthOptions(allEvents);
  applyFilterAndRender();
  document.getElementById("last-refresh").textContent = new Date().toLocaleTimeString();
}

function populateUserFilter(events){
  const select = document.getElementById("user-filter");
  const users = Array.from(new Set(events.map(e => e.username))).sort();
  const existing = new Set(Array.from(select.options).map(o => o.value));
  users.forEach(u => {
    if (!existing.has(u)){
      const opt = document.createElement("option");
      opt.value = u;
      opt.textContent = u;
      select.appendChild(opt);
    }
  });
  // drop options for users that no longer exist (rare, but keep it honest)
  Array.from(select.options).forEach(o => {
    if (o.value && !users.includes(o.value)) o.remove();
  });
  select.value = currentFilter;
}

function monthLabel(ym){
  const d = new Date(ym + "-01T00:00:00");
  return d.toLocaleDateString(undefined, {month:"long", year:"numeric"});
}

function populateMonthOptions(events){
  const group = document.getElementById("month-group");
  const months = Array.from(new Set(events.map(e => e.date.slice(0,7)))).sort().reverse();
  const existing = new Set(Array.from(group.children).map(o => o.value));
  months.forEach(ym => {
    const value = "month:" + ym;
    if (!existing.has(value)){
      const opt = document.createElement("option");
      opt.value = value;
      opt.textContent = monthLabel(ym);
      group.appendChild(opt);
    }
  });
  const validValues = new Set(months.map(ym => "month:" + ym));
  Array.from(group.children).forEach(o => {
    if (!validValues.has(o.value)) o.remove();
  });
  document.getElementById("time-filter").value = currentTimeFilter;
}

function filterByTime(events, value){
  if (!value || value === "all") return events;
  if (value.startsWith("month:")){
    const ym = value.slice(6);
    return events.filter(e => e.date.slice(0,7) === ym);
  }
  const window = getTimeWindow(value);
  if (!window) return events;
  return events.filter(e => e.date >= window.start && e.date <= window.end);
}

function timeFilterLabel(value){
  const select = document.getElementById("time-filter");
  const opt = Array.from(select.options).find(o => o.value === value);
  return opt ? opt.textContent : value;
}

function applyFilterAndRender(){
  const timeScoped = filterByTime(allEvents, currentTimeFilter);
  const fullyFiltered = currentFilter
    ? timeScoped.filter(e => e.username === currentFilter)
    : timeScoped;

  render(fullyFiltered, allEvents);
  renderFocus(currentFilter, timeScoped);

  const tag = document.getElementById("active-tag");
  const parts = [];
  if (currentFilter) parts.push(currentFilter);
  if (currentTimeFilter !== "last14"){
    const window = getTimeWindow(currentTimeFilter);
    if (window && window.type === "days"){
      parts.push(`${timeFilterLabel(currentTimeFilter).toLowerCase()} (${humanDay(window.start)} - ${humanDay(window.end)})`);
    } else if (window && window.type === "month"){
      parts.push(window.label.toLowerCase());
    } else {
      parts.push(timeFilterLabel(currentTimeFilter).toLowerCase());
    }
  }
  if (parts.length){
    tag.style.display = "inline-block";
    tag.textContent = `showing: ${parts.join(" \u00b7 ")}`;
  } else {
    tag.style.display = "none";
  }
}

document.getElementById("user-filter").addEventListener("change", (e) => {
  currentFilter = e.target.value;
  applyFilterAndRender();
});
document.getElementById("time-filter").addEventListener("change", (e) => {
  currentTimeFilter = e.target.value;
  applyFilterAndRender();
});
document.getElementById("clear-filter").addEventListener("click", () => {
  currentFilter = "";
  currentTimeFilter = "last14";
  document.getElementById("user-filter").value = "";
  document.getElementById("time-filter").value = "last14";
  applyFilterAndRender();
});

function renderFocus(username, events){
  const section = document.getElementById("focus-section");
  if (!username){
    section.style.display = "none";
    return;
  }
  section.style.display = "block";
  const userEvents = events.filter(e => e.username === username);
  const appList = Array.from(new Set(events.map(e => e.app_name))).sort();

  document.getElementById("focus-title").textContent = `User focus \u2014 ${username}`;

  const perApp = {};
  userEvents.forEach(e => { perApp[e.app_name] = (perApp[e.app_name] || 0) + 1; });
  const sortedApps = Object.entries(perApp).sort((a,b) => b[1] - a[1]);
  const favorite = sortedApps.length ? sortedApps[0][0] : "\u2014";
  const daysActive = new Set(userEvents.map(e => e.date)).size;
  const sorted = userEvents.slice().sort((a,b) => a.timestamp.localeCompare(b.timestamp));
  const firstSeen = sorted.length ? sorted[0].timestamp.replace("T"," ") : "\u2014";
  const lastSeen = sorted.length ? sorted[sorted.length-1].timestamp.replace("T"," ") : "\u2014";

  document.getElementById("focus-side").innerHTML = `
    <div class="num">${userEvents.length}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>Favorite app</span><span>${favorite}</span></div>
    <div class="meta-row"><span>Active days</span><span>${daysActive}</span></div>
    <div class="meta-row"><span>First seen</span><span>${firstSeen}</span></div>
    <div class="meta-row"><span>Last seen</span><span>${lastSeen}</span></div>
  `;

  const maxCount = sortedApps.length ? sortedApps[0][1] : 1;
  document.getElementById("focus-apps").innerHTML = sortedApps.map(([app, count]) => {
    const pct = Math.max(6, Math.round((count / maxCount) * 100));
    return `<div class="app-bar-row">
      <div class="app-name">${app}</div>
      <div class="app-bar-track"><div class="app-bar-fill" style="width:${pct}%;background:${colorFor(app, appList)}"></div></div>
      <div class="app-bar-count">${count}</div>
    </div>`;
  }).join("") || `<div class="empty">No events for this user yet.</div>`;
}

function render(events, allEventsForColor){
  allEventsForColor = allEventsForColor || events;
  const globalAppList = Array.from(new Set(allEventsForColor.map(e => e.app_name))).sort();
  // ---- aggregate ----
  const users = new Set(), apps = new Set(), days = new Set();
  const userAppCount = {};       // user -> app -> count
  const dayAppCount = {};        // day -> app -> count
  const dayUserAppCount = {};    // day -> app -> {user: count} (for tooltip)
  const today = localYmd(new Date());
  let todayCount = 0;

  events.forEach(e => {
    users.add(e.username);
    apps.add(e.app_name);
    days.add(e.date);
    userAppCount[e.username] = userAppCount[e.username] || {};
    userAppCount[e.username][e.app_name] = (userAppCount[e.username][e.app_name] || 0) + 1;

    dayAppCount[e.date] = dayAppCount[e.date] || {};
    dayAppCount[e.date][e.app_name] = (dayAppCount[e.date][e.app_name] || 0) + 1;

    dayUserAppCount[e.date] = dayUserAppCount[e.date] || {};
    dayUserAppCount[e.date][e.app_name] = dayUserAppCount[e.date][e.app_name] || {};
    dayUserAppCount[e.date][e.app_name][e.username] = (dayUserAppCount[e.date][e.app_name][e.username] || 0) + 1;

    if (e.date === today) todayCount++;
  });

  const appList = Array.from(apps).sort();
  const userList = Array.from(users).sort();
  const dayList = Array.from(days).sort();

  // ---- stat cards ----
  const statRow = document.getElementById("stat-row");
  const stats = [
    {label:"Total events", value:events.length, cls:"teal"},
    {label:"Unique users", value:users.size, cls:"amber"},
    {label:"Unique apps", value:apps.size, cls:"rose"},
    {label:"Today", value:todayCount, cls:"violet"},
  ];
  statRow.innerHTML = stats.map(s => `
    <div class="stat ${s.cls}">
      <div class="num">${s.value}</div>
      <div class="lbl">${s.label}</div>
    </div>`).join("");
  document.getElementById("total-events-foot").textContent = `${events.length} events on file`;

  // ---- daily ledger (stacked columns; range is controlled by the time filter) ----
  const ledgerEl = document.getElementById("ledger");
  const MAX_COLUMNS = 60; // safety cap so "All time" never renders an unusable wall of columns
  const recentDays = dayList.length > MAX_COLUMNS ? dayList.slice(-MAX_COLUMNS) : dayList;
  if (recentDays.length === 0){
    ledgerEl.innerHTML = `<div class="empty">No events in this range. Try a wider time filter, or hit /api/WHAT_tools_action/&#123;username&#125;_&#123;app_name&#125; to log one.</div>`;
  } else {
    const maxTotal = Math.max(...recentDays.map(d => Object.values(dayAppCount[d]).reduce((a,b)=>a+b,0)), 1);
    ledgerEl.innerHTML = recentDays.map(d => {
      const appsForDay = dayAppCount[d];
      const total = Object.values(appsForDay).reduce((a,b)=>a+b,0);
      const segs = Object.keys(appsForDay).sort().map(app => {
        const count = appsForDay[app];
        const heightPx = Math.max(4, Math.round((count / maxTotal) * 180));
        const perUser = dayUserAppCount[d][app];
        const tip = `${app}: ${count} (${Object.entries(perUser).map(([u,c])=>u+" x"+c).join(", ")})`;
        return `<div class="seg" style="height:${heightPx}px;background:${colorFor(app, globalAppList)}" data-tip="${tip.replace(/"/g,'&quot;')}"></div>`;
      }).join("");
      return `<div class="day-col">
        <div class="stack">${segs}</div>
        <div class="day-total">${total}</div>
        <div class="day-label">${fmtDay(d)}</div>
      </div>`;
    }).join("");
    bindSegTooltips();
  }
  document.getElementById("legend").innerHTML = appList.map(a =>
    `<span class="item"><span class="dot" style="background:${colorFor(a, globalAppList)}"></span>${a}</span>`
  ).join("");

  // ---- user x app matrix ----
  const matrixEl = document.getElementById("matrix");
  if (userList.length === 0){
    matrixEl.innerHTML = `<div class="empty">Nothing logged yet.</div>`;
  } else {
    let rows = userList.map(u => {
      const cells = appList.map(a => {
        const c = (userAppCount[u] && userAppCount[u][a]) || 0;
        return `<td class="num-cell">${c ? c : "&middot;"}</td>`;
      }).join("");
      const rowTotal = Object.values(userAppCount[u] || {}).reduce((a,b)=>a+b,0);
      return `<tr><td>${u}</td>${cells}<td class="num-cell"><strong>${rowTotal}</strong></td></tr>`;
    }).join("");
    const head = appList.map(a => `<th><span class="app-pill" style="border-color:${colorFor(a, globalAppList)};color:${colorFor(a, globalAppList)}">${a}</span></th>`).join("");
    matrixEl.innerHTML = `<table>
      <thead><tr><th>User</th>${head}<th>Total</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
  }

  // ---- recent feed ----
  const feedEl = document.getElementById("feed");
  const recent = events.slice().sort((a,b) => b.timestamp.localeCompare(a.timestamp)).slice(0,50);
  if (recent.length === 0){
    feedEl.innerHTML = `<div class="empty">No activity yet.</div>`;
  } else {
    feedEl.innerHTML = `<table>
      <thead><tr><th>Timestamp</th><th>User</th><th>App</th></tr></thead>
      <tbody>
        ${recent.map(e => `<tr>
          <td>${e.timestamp.replace("T"," ")}</td>
          <td>${e.username}</td>
          <td><span class="app-pill" style="border-color:${colorFor(e.app_name, globalAppList)};color:${colorFor(e.app_name, globalAppList)}">${e.app_name}</span></td>
        </tr>`).join("")}
      </tbody>
    </table>`;
  }
}

loadData();
setInterval(loadData, 15000);
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# HTTP handler
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    server_version = "WhatToolsServer/1.0"

    def log_message(self, fmt, *args):
        # quieter, timestamped console logging
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} - {fmt % args}")

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html, status=200):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_action(self, path):
        # path looks like /api/WHAT_tools_action/john_slack
        prefix = "/api/WHAT_tools_action/"
        raw = path[len(prefix):].strip("/")
        if not raw or "_" not in raw:
            self._send_json(
                {"error": "expected /api/WHAT_tools_action/{username}_{app_name}"},
                status=400,
            )
            return
        username, app_name = raw.split("_", 1)
        if not username or not app_name:
            self._send_json(
                {"error": "both username and app_name are required"}, status=400
            )
            return
        event = record_event(username, app_name)
        self._send_json({"status": "ok", "event": event})

    def _route(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", ""):
            self.send_response(302)
            self.send_header("Location", "/WHAT_tools_overview/")
            self.end_headers()
            return

        if path == "/WHAT_tools_overview/" or path == "/WHAT_tools_overview":
            self._send_html(OVERVIEW_HTML)
            return

        if path == "/api/WHAT_tools_data":
            with _lock:
                data = load_data()
            self._send_json(data)
            return

        if path.startswith("/api/WHAT_tools_action/"):
            self._handle_action(path)
            return

        self._send_json({"error": "not found", "path": path}, status=404)

    def do_GET(self):
        self._route()

    def do_POST(self):
        # same routing - lets you POST to the action endpoint too
        self._route()


def main():
    with ThreadingHTTPServer((HOST, PORT), Handler) as httpd:
        print(f"WHAT Tools server running at http://localhost:{PORT}/WHAT_tools_overview/")
        print(f"Log actions at:                http://localhost:{PORT}/api/WHAT_tools_action/{{username}}_{{app_name}}")
        print(f"Data file:                     {DATA_FILE}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down.")


if __name__ == "__main__":
    main()
