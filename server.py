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
import random
import threading
from datetime import datetime, timedelta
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

    start = datetime(2026, 1, 1)   # pick your allowed start date
    end = datetime(2026, 12, 31, 23, 59, 59)

    random_dt = start + timedelta(
        seconds=random.randint(0, int((end - start).total_seconds()))
    )

    event = {
        "username": username,
        "app_name": app_name,
        "timestamp": random_dt.isoformat(timespec="seconds"),
        "date": random_dt.strftime("%Y-%m-%d"),
    }

    with _lock:
        data = load_data()
        data["events"].append(event)
        save_data(data)

    return event

def record_event_old(username: str, app_name: str):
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
  #app-focus-section{display:none;}
  .app-focus-grid{
    display:flex;
    flex-direction:column;
    gap:20px;
  }
  .app-focus-side .num{font-family:var(--mono); font-size:30px; font-weight:600; color:var(--amber);}
  .app-focus-side .lbl{color:var(--text-dim); font-size:12px; text-transform:uppercase; letter-spacing:.08em; margin:2px 0 16px;}
  .app-focus-side .meta-row{
    display:flex;
    justify-content:space-between;
    font-family:var(--mono);
    font-size:12px;
    color:var(--text-dim);
    padding:6px 0;
    border-bottom:1px solid var(--line);
  }
  .app-focus-side .meta-row span:last-child{color:var(--text);}
  .app-bucket-row{
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:12px;
    margin-top:10px;
    padding-top:10px;
    border-top:1px solid var(--line);
    font-family:var(--mono);
    font-size:12px;
    color:var(--text-dim);
  }
  .app-bucket-row select{
    background:var(--panel-2);
    color:var(--text);
    border:1px solid var(--line);
    border-radius:7px;
    padding:7px 10px;
    font-family:var(--mono);
    font-size:12px;
    cursor:pointer;
  }
  .app-bucket-row select:focus-visible{outline:2px solid var(--teal); outline-offset:2px;}
  .app-time-chart{
    width:100%;
    overflow:hidden;
  }
  .app-time-chart svg{
    width:100%;
    height:320px;
    display:block;
  }
  .line-axis, .line-grid{
    stroke:var(--line);
    stroke-width:1;
    shape-rendering:crispEdges;
  }
  .line-grid{
    opacity:.7;
  }
  .line-label{
    font-family:var(--mono);
    font-size:12px;
    fill:var(--text);
    paint-order:stroke;
    stroke:rgba(16,20,26,.35);
    stroke-width:3px;
    stroke-linejoin:round;
  }
  .line-path{
    fill:none;
    stroke-width:3;
    stroke-linecap:round;
    stroke-linejoin:round;
  }
  .line-point{
    stroke:#10141a;
    stroke-width:2;
    cursor:pointer;
  }
  .line-point:hover{
    stroke:#fff;
  }
  .line-fill{
    fill:none;
    stroke-width:2.5;
    stroke-linecap:round;
    stroke-linejoin:round;
    opacity:.95;
  }
  .line-badge{
    display:inline-flex;
    align-items:center;
    gap:6px;
    font-family:var(--mono);
    font-size:11px;
    color:var(--text-dim);
  }
  .line-badge.toggleable{
    cursor:pointer;
    user-select:none;
  }
  .line-badge.is-hidden{
    opacity:.35;
    text-decoration:line-through;
  }
  .line-badge .dot{
    width:9px;
    height:9px;
    border-radius:3px;
    display:inline-block;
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
    <label for="app-filter">Filter by app</label>
    <select id="app-filter">
      <option value="">All apps</option>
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

  <section id="app-focus-section">
    <div class="section-head">
      <span class="idx">00</span>
      <h2 id="app-focus-title">Application focus</h2>
      <span class="hint">usage over time by user</span>
    </div>
    <div class="panel app-focus-grid">
      <div class="app-focus-side" id="app-focus-side"></div>
      <div>
        <div class="app-time-chart" id="app-time-chart"></div>
        <div class="legend" id="app-user-legend"></div>
      </div>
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
let currentAppFilter = "";
let currentTimeFilter = "last14";
let currentAppBucket = "day";
let currentAppHiddenApps = new Set();

function localYmd(date){
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function daysBetween(startYmd, endYmd){
  const days = [];
  const start = new Date(startYmd + "T00:00:00");
  const end = new Date(endYmd + "T00:00:00");
  for (let cursor = new Date(start); cursor <= end; cursor.setDate(cursor.getDate() + 1)){
    days.push(localYmd(cursor));
  }
  return days;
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
  populateAppFilter(allEvents);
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

function populateAppFilter(events){
  const select = document.getElementById("app-filter");
  const apps = Array.from(new Set(events.map(e => e.app_name))).sort();
  const existing = new Set(Array.from(select.options).map(o => o.value));
  apps.forEach(a => {
    if (!existing.has(a)){
      const opt = document.createElement("option");
      opt.value = a;
      opt.textContent = a;
      select.appendChild(opt);
    }
  });
  Array.from(select.options).forEach(o => {
    if (o.value && !apps.includes(o.value)) o.remove();
  });
  select.value = currentAppFilter;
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
  const appScoped = currentAppFilter
    ? timeScoped.filter(e => e.app_name === currentAppFilter)
    : timeScoped;
  const fullyFiltered = currentFilter
    ? appScoped.filter(e => e.username === currentFilter)
    : appScoped;

  render(fullyFiltered, allEvents);
  renderFocus(currentFilter, fullyFiltered);
  renderAppUsageBucketChart(currentAppFilter, fullyFiltered);

  const tag = document.getElementById("active-tag");
  const parts = [];
  if (currentFilter) parts.push(currentFilter);
  if (currentAppFilter) parts.push(currentAppFilter);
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
document.getElementById("app-filter").addEventListener("change", (e) => {
  currentAppFilter = e.target.value;
  currentAppHiddenApps = new Set();
  applyFilterAndRender();
});
document.getElementById("time-filter").addEventListener("change", (e) => {
  currentTimeFilter = e.target.value;
  applyFilterAndRender();
});
document.getElementById("clear-filter").addEventListener("click", () => {
  currentFilter = "";
  currentAppFilter = "";
  currentTimeFilter = "last14";
  currentAppBucket = "day";
  currentAppHiddenApps = new Set();
  document.getElementById("user-filter").value = "";
  document.getElementById("app-filter").value = "";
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

function renderAppFocus(appName, events){
  const section = document.getElementById("app-focus-section");
  if (!appName){
    section.style.display = "none";
    return;
  }
  section.style.display = "block";

  const users = Array.from(new Set(events.map(e => e.username))).sort();
  const dayList = Array.from(new Set(events.map(e => e.date))).sort();
  const appEvents = events.filter(e => e.app_name === appName);
  const userCounts = {};
  const dayUserCount = {};
  appEvents.forEach(e => {
    userCounts[e.username] = (userCounts[e.username] || 0) + 1;
    dayUserCount[e.date] = dayUserCount[e.date] || {};
    dayUserCount[e.date][e.username] = (dayUserCount[e.date][e.username] || 0) + 1;
  });

  const orderedUsers = Object.entries(userCounts).sort((a,b) => b[1] - a[1]).map(([u]) => u);
  const userList = orderedUsers.length ? orderedUsers : users;
  const globalUserList = userList.length ? userList : users;
  const window = getTimeWindow(currentTimeFilter);
  const days = window && window.start && window.end
    ? daysBetween(window.start, window.end)
    : (dayList.length > 60 ? dayList.slice(-60) : dayList);
  const maxTotal = Math.max(...days.map(d => Object.values(dayUserCount[d] || {}).reduce((a,b)=>a+b,0)), 1);
  const total = appEvents.length;
  const uniqueUsers = Object.keys(userCounts).length;
  const topUser = orderedUsers.length ? `${orderedUsers[0]} (${userCounts[orderedUsers[0]]})` : "—";
  const peakDay = days.slice().sort((a,b) => {
    const aTotal = Object.values(dayUserCount[a] || {}).reduce((x,y)=>x+y,0);
    const bTotal = Object.values(dayUserCount[b] || {}).reduce((x,y)=>x+y,0);
    return bTotal - aTotal;
  })[0];
  const peakDayTotal = peakDay ? Object.values(dayUserCount[peakDay] || {}).reduce((a,b)=>a+b,0) : 0;

  document.getElementById("app-focus-title").textContent = `Application focus — ${appName}`;
  document.getElementById("app-focus-side").innerHTML = `
    <div class="num">${total}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>Unique users</span><span>${uniqueUsers}</span></div>
    <div class="meta-row"><span>Top user</span><span>${topUser}</span></div>
    <div class="meta-row"><span>Peak day</span><span>${peakDay ? fmtDay(peakDay) : "—"}</span></div>
    <div class="meta-row"><span>Peak day total</span><span>${peakDayTotal}</span></div>
  `;

  const palette = ["#5eead4","#f5a623","#f5719c","#a78bfa","#60a5fa","#84cc16","#fb923c","#38bdf8","#e879f9","#facc15"];
  const userColor = (name) => palette[globalUserList.indexOf(name) % palette.length];
  const chartEl = document.getElementById("app-time-chart");
  if (days.length === 0){
    chartEl.innerHTML = `<div class="empty">No events for this app in the selected time range.</div>`;
    document.getElementById("app-user-legend").innerHTML = "";
    return;
  }

  chartEl.innerHTML = days.map(d => {
    const usersForDay = dayUserCount[d] || {};
    const totalForDay = Object.values(usersForDay).reduce((a,b)=>a+b,0);
    const segs = Object.keys(usersForDay).sort((a,b) => usersForDay[b] - usersForDay[a]).map(u => {
      const count = usersForDay[u];
      const heightPx = Math.max(4, Math.round((count / maxTotal) * 180));
      const tip = `${appName}: ${count} (${u})`;
      return `<div class="app-seg" style="height:${heightPx}px;background:${userColor(u)}" data-tip="${tip.replace(/"/g,'&quot;')}"></div>`;
    }).join("");
    return `<div class="app-day-col">
      <div class="app-stack">${segs}</div>
      <div class="day-total">${totalForDay}</div>
      <div class="day-label">${fmtDay(d)}</div>
    </div>`;
  }).join("");

  const legendUsers = Object.entries(userCounts).sort((a,b) => b[1] - a[1]);
  document.getElementById("app-user-legend").innerHTML = legendUsers.map(([u, count]) =>
    `<span class="item"><span class="dot" style="background:${userColor(u)}"></span>${u} (${count})</span>`
  ).join("");

  const tooltip = document.getElementById("chart-tooltip");
  document.querySelectorAll("#app-time-chart .app-seg").forEach(seg => {
    seg.addEventListener("mouseenter", (e) => {
      tooltip.textContent = seg.getAttribute("data-tip");
      tooltip.style.display = "block";
      const pad = 16;
      let x = e.clientX + pad;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - pad;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    });
    seg.addEventListener("mousemove", (e) => {
      const pad = 16;
      let x = e.clientX + pad;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - pad;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    });
    seg.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
}

function renderAppFocusView(appName, events){
  const section = document.getElementById("app-focus-section");
  if (!appName){
    section.style.display = "none";
    return;
  }
  section.style.display = "block";

  const users = Array.from(new Set(events.map(e => e.username))).sort();
  const dayList = Array.from(new Set(events.map(e => e.date))).sort();
  const appEvents = events.filter(e => e.app_name === appName);
  const userCounts = {};
  const dayUserCount = {};
  appEvents.forEach(e => {
    userCounts[e.username] = (userCounts[e.username] || 0) + 1;
    dayUserCount[e.date] = dayUserCount[e.date] || {};
    dayUserCount[e.date][e.username] = (dayUserCount[e.date][e.username] || 0) + 1;
  });

  const orderedUsers = Object.entries(userCounts).sort((a,b) => b[1] - a[1]).map(([u]) => u);
  const globalUserList = orderedUsers.length ? orderedUsers : users;
  const timeWindow = getTimeWindow(currentTimeFilter);
  const days = timeWindow && timeWindow.start && timeWindow.end
    ? daysBetween(timeWindow.start, timeWindow.end)
    : (dayList.length > 60 ? dayList.slice(-60) : dayList);
  const maxTotal = Math.max(...days.map(d => Object.values(dayUserCount[d] || {}).reduce((a,b)=>a+b,0)), 1);
  const total = appEvents.length;
  const uniqueUsers = Object.keys(userCounts).length;
  const topUser = orderedUsers.length ? `${orderedUsers[0]} (${userCounts[orderedUsers[0]]})` : "—";
  const peakDay = days.slice().sort((a,b) => {
    const aTotal = Object.values(dayUserCount[a] || {}).reduce((x,y)=>x+y,0);
    const bTotal = Object.values(dayUserCount[b] || {}).reduce((x,y)=>x+y,0);
    return bTotal - aTotal;
  })[0];
  const peakDayTotal = peakDay ? Object.values(dayUserCount[peakDay] || {}).reduce((a,b)=>a+b,0) : 0;

  document.getElementById("app-focus-title").textContent = `Application focus — ${appName}`;
  document.getElementById("app-focus-side").innerHTML = `
    <div class="num">${total}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>Unique users</span><span>${uniqueUsers}</span></div>
    <div class="meta-row"><span>Top user</span><span>${topUser}</span></div>
    <div class="meta-row"><span>Peak day</span><span>${peakDay ? fmtDay(peakDay) : "—"}</span></div>
    <div class="meta-row"><span>Peak day total</span><span>${peakDayTotal}</span></div>
  `;

  const palette = ["#5eead4","#f5a623","#f5719c","#a78bfa","#60a5fa","#84cc16","#fb923c","#38bdf8","#e879f9","#facc15"];
  const userColor = (name) => {
    const idx = globalUserList.indexOf(name);
    return palette[(idx >= 0 ? idx : 0) % palette.length];
  };
  const chartEl = document.getElementById("app-time-chart");
  if (days.length === 0){
    chartEl.innerHTML = `<div class="empty">No events for this app in the selected time range.</div>`;
    document.getElementById("app-user-legend").innerHTML = "";
    return;
  }

  chartEl.innerHTML = days.map(d => {
    const usersForDay = dayUserCount[d] || {};
    const totalForDay = Object.values(usersForDay).reduce((a,b)=>a+b,0);
    const segs = Object.keys(usersForDay).sort((a,b) => usersForDay[b] - usersForDay[a]).map(u => {
      const count = usersForDay[u];
      const heightPx = Math.max(4, Math.round((count / maxTotal) * 180));
      const tip = `${appName}: ${count} (${u})`;
      return `<div class="app-seg" style="height:${heightPx}px;background:${userColor(u)}" data-tip="${tip.replace(/"/g,'&quot;')}"></div>`;
    }).join("");
    return `<div class="app-day-col">
      <div class="app-stack">${segs}</div>
      <div class="day-total">${totalForDay}</div>
      <div class="day-label">${fmtDay(d)}</div>
    </div>`;
  }).join("");

  const legendUsers = Object.entries(userCounts).sort((a,b) => b[1] - a[1]);
  document.getElementById("app-user-legend").innerHTML = legendUsers.map(([u, count]) =>
    `<span class="item"><span class="dot" style="background:${userColor(u)}"></span>${u} (${count})</span>`
  ).join("");

  const tooltip = document.getElementById("chart-tooltip");
  document.querySelectorAll("#app-time-chart .app-seg").forEach(seg => {
    const position = (e) => {
      const pad = 16;
      let x = e.clientX + pad;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - pad;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    };
    seg.addEventListener("mouseenter", (e) => {
      tooltip.textContent = seg.getAttribute("data-tip");
      tooltip.style.display = "block";
      position(e);
    });
    seg.addEventListener("mousemove", position);
    seg.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
}

function renderAppFocusLineChart(appName, events){
  const section = document.getElementById("app-focus-section");
  if (!appName){
    section.style.display = "none";
    return;
  }
  section.style.display = "block";

  const users = Array.from(new Set(events.map(e => e.username))).sort();
  const dayList = Array.from(new Set(events.map(e => e.date))).sort();
  const appEvents = events.filter(e => e.app_name === appName);
  const userCounts = {};
  const dayUserCount = {};
  appEvents.forEach(e => {
    userCounts[e.username] = (userCounts[e.username] || 0) + 1;
    dayUserCount[e.date] = dayUserCount[e.date] || {};
    dayUserCount[e.date][e.username] = (dayUserCount[e.date][e.username] || 0) + 1;
  });

  const orderedUsers = Object.entries(userCounts).sort((a,b) => b[1] - a[1]).map(([u]) => u);
  const userList = orderedUsers.length ? orderedUsers : users;
  const timeWindow = getTimeWindow(currentTimeFilter);
  const days = timeWindow && timeWindow.start && timeWindow.end
    ? daysBetween(timeWindow.start, timeWindow.end)
    : (dayList.length > 60 ? dayList.slice(-60) : dayList);

  const total = appEvents.length;
  const uniqueUsers = Object.keys(userCounts).length;
  const topUser = orderedUsers.length ? `${orderedUsers[0]} (${userCounts[orderedUsers[0]]})` : "—";
  const peakDay = days.slice().sort((a,b) => {
    const aTotal = Object.values(dayUserCount[a] || {}).reduce((x,y)=>x+y,0);
    const bTotal = Object.values(dayUserCount[b] || {}).reduce((x,y)=>x+y,0);
    return bTotal - aTotal;
  })[0];
  const peakDayTotal = peakDay ? Object.values(dayUserCount[peakDay] || {}).reduce((a,b)=>a+b,0) : 0;

  document.getElementById("app-focus-title").textContent = `Application focus — ${appName}`;
  document.getElementById("app-focus-side").innerHTML = `
    <div class="num">${total}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>Unique users</span><span>${uniqueUsers}</span></div>
    <div class="meta-row"><span>Top user</span><span>${topUser}</span></div>
    <div class="meta-row"><span>Peak day</span><span>${peakDay ? fmtDay(peakDay) : "—"}</span></div>
    <div class="meta-row"><span>Peak day total</span><span>${peakDayTotal}</span></div>
  `;

  const palette = ["#5eead4","#f5a623","#f5719c","#a78bfa","#60a5fa","#84cc16","#fb923c","#38bdf8","#e879f9","#facc15"];
  const userColor = (name) => {
    const idx = userList.indexOf(name);
    return palette[(idx >= 0 ? idx : 0) % palette.length];
  };
  const chartEl = document.getElementById("app-time-chart");
  const legendEl = document.getElementById("app-user-legend");

  if (days.length === 0){
    chartEl.innerHTML = `<div class="empty">No events for this app in the selected time range.</div>`;
    legendEl.innerHTML = "";
    return;
  }

  const width = 960;
  const height = 300;
  const pad = {top: 16, right: 28, bottom: 42, left: 52};
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxY = Math.max(1, ...days.map(day => Object.values(dayUserCount[day] || {}).reduce((a,b)=>a+b,0)));
  const xStep = days.length === 1 ? 0 : plotW / (days.length - 1);
  const xFor = (idx) => pad.left + (days.length === 1 ? plotW / 2 : idx * xStep);
  const yFor = (value) => pad.top + plotH - (value / maxY) * plotH;

  const escapeXml = (value) => String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  const svgParts = [];
  for (let i = 0; i <= 4; i++){
    const y = pad.top + (plotH / 4) * i;
    const tickValue = Math.round(maxY - (maxY / 4) * i);
    svgParts.push(`<line class="line-grid" x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}"></line>`);
    svgParts.push(`<text class="line-label" x="${pad.left - 10}" y="${y + 4}" text-anchor="end">${tickValue}</text>`);
  }
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${height - pad.bottom}" x2="${width - pad.right}" y2="${height - pad.bottom}"></line>`);
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${height - pad.bottom}"></line>`);

  userList.forEach(user => {
    const points = days.map((day, idx) => {
      const count = (dayUserCount[day] && dayUserCount[day][user]) || 0;
      return {x: xFor(idx), y: yFor(count), count, day};
    });
    const path = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
    const color = userColor(user);
    svgParts.push(`<path class="line-path" d="${path}" stroke="${color}"></path>`);
    points.forEach(p => {
      svgParts.push(`<circle class="line-point" cx="${p.x}" cy="${p.y}" r="4.5" fill="${color}" data-tip="${escapeXml(`${user}: ${p.count} on ${p.day}`)}"></circle>`);
    });
  });

  const labelIndexes = new Set([0, Math.floor((days.length - 1) / 2), days.length - 1]);
  days.forEach((day, idx) => {
    if (!labelIndexes.has(idx)) return;
    svgParts.push(`<text class="line-label" x="${xFor(idx)}" y="${height - pad.bottom + 20}" text-anchor="middle">${fmtDay(day)}</text>`);
  });

  chartEl.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Usage over time by user">
    ${svgParts.join("")}
  </svg>`;

  legendEl.innerHTML = userList.map(user =>
    `<span class="item line-badge"><span class="dot" style="background:${userColor(user)}"></span>${user} (${userCounts[user] || 0})</span>`
  ).join("");

  const tooltip = document.getElementById("chart-tooltip");
  chartEl.querySelectorAll(".line-point").forEach(point => {
    const position = (e) => {
      const padPx = 16;
      let x = e.clientX + padPx;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - padPx;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    };
    point.addEventListener("mouseenter", (e) => {
      tooltip.textContent = point.getAttribute("data-tip");
      tooltip.style.display = "block";
      position(e);
    });
    point.addEventListener("mousemove", position);
    point.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
}

function renderAppFocusLineChartV2(appName, events){
  const section = document.getElementById("app-focus-section");
  if (!appName){
    section.style.display = "none";
    return;
  }
  section.style.display = "block";

  const users = Array.from(new Set(events.map(e => e.username))).sort();
  const days = Array.from(new Set(events.map(e => e.date))).sort();
  const appEvents = events.filter(e => e.app_name === appName);
  const userCounts = {};
  const dayUserCount = {};
  appEvents.forEach(e => {
    userCounts[e.username] = (userCounts[e.username] || 0) + 1;
    dayUserCount[e.date] = dayUserCount[e.date] || {};
    dayUserCount[e.date][e.username] = (dayUserCount[e.date][e.username] || 0) + 1;
  });

  const orderedUsers = Object.entries(userCounts).sort((a, b) => b[1] - a[1]).map(([u]) => u);
  const userList = orderedUsers.length ? orderedUsers : users;
  const timeWindow = getTimeWindow(currentTimeFilter);
  const daySeries = timeWindow && timeWindow.start && timeWindow.end
    ? daysBetween(timeWindow.start, timeWindow.end)
    : (days.length > 60 ? days.slice(-60) : days);

  const total = appEvents.length;
  const uniqueUsers = Object.keys(userCounts).length;
  const topUser = orderedUsers.length ? `${orderedUsers[0]} (${userCounts[orderedUsers[0]]})` : "—";
  const peakDay = daySeries.slice().sort((a, b) => {
    const aTotal = Object.values(dayUserCount[a] || {}).reduce((x, y) => x + y, 0);
    const bTotal = Object.values(dayUserCount[b] || {}).reduce((x, y) => x + y, 0);
    return bTotal - aTotal;
  })[0];
  const peakDayTotal = peakDay ? Object.values(dayUserCount[peakDay] || {}).reduce((a, b) => a + b, 0) : 0;

  document.getElementById("app-focus-title").textContent = `Application focus — ${appName}`;
  document.getElementById("app-focus-side").innerHTML = `
    <div class="num">${total}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>Unique users</span><span>${uniqueUsers}</span></div>
    <div class="meta-row"><span>Top user</span><span>${topUser}</span></div>
    <div class="meta-row"><span>Peak day</span><span>${peakDay ? fmtDay(peakDay) : "—"}</span></div>
    <div class="meta-row"><span>Peak day total</span><span>${peakDayTotal}</span></div>
  `;

  const chartEl = document.getElementById("app-time-chart");
  const legendEl = document.getElementById("app-user-legend");
  if (daySeries.length === 0){
    chartEl.innerHTML = `<div class="empty">No events for this app in the selected time range.</div>`;
    legendEl.innerHTML = "";
    return;
  }

  const palette = ["#5eead4","#f5a623","#f5719c","#a78bfa","#60a5fa","#84cc16","#fb923c","#38bdf8","#e879f9","#facc15"];
  const userColor = (name) => {
    const idx = userList.indexOf(name);
    return palette[(idx >= 0 ? idx : 0) % palette.length];
  };

  const width = 1120;
  const height = 340;
  const pad = {top: 18, right: 28, bottom: 54, left: 56};
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxY = Math.max(1, ...daySeries.map(day => Object.values(dayUserCount[day] || {}).reduce((a, b) => a + b, 0)));
  const xStep = daySeries.length === 1 ? 0 : plotW / (daySeries.length - 1);
  const xFor = (idx) => pad.left + (daySeries.length === 1 ? plotW / 2 : idx * xStep);
  const yFor = (value) => pad.top + plotH - (value / maxY) * plotH;
  const escapeXml = (value) => String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  const svgParts = [];
  for (let i = 0; i <= 4; i++){
    const y = pad.top + (plotH / 4) * i;
    const tickValue = Math.round(maxY - (maxY / 4) * i);
    svgParts.push(`<line class="line-grid" x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}"></line>`);
    svgParts.push(`<text class="line-label" x="${pad.left - 10}" y="${y + 4}" text-anchor="end">${tickValue}</text>`);
  }
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${height - pad.bottom}" x2="${width - pad.right}" y2="${height - pad.bottom}"></line>`);
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${height - pad.bottom}"></line>`);

  userList.forEach(user => {
    const points = daySeries.map((day, idx) => {
      const count = (dayUserCount[day] && dayUserCount[day][user]) || 0;
      return {x: xFor(idx), y: yFor(count), count, day};
    });
    const path = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
    const color = userColor(user);
    svgParts.push(`<path class="line-path" d="${path}" stroke="${color}"></path>`);
    points.forEach(p => {
      svgParts.push(`<circle class="line-point" cx="${p.x}" cy="${p.y}" r="4.5" fill="${color}" data-tip="${escapeXml(`${user}: ${p.count} on ${p.day}`)}"></circle>`);
    });
  });

  const desiredLabels = Math.min(12, daySeries.length);
  const labelIndexes = new Set();
  if (daySeries.length <= desiredLabels){
    for (let i = 0; i < daySeries.length; i++) labelIndexes.add(i);
  } else {
    for (let i = 0; i < desiredLabels; i++){
      labelIndexes.add(Math.round((i * (daySeries.length - 1)) / (desiredLabels - 1)));
    }
  }
  daySeries.forEach((day, idx) => {
    if (!labelIndexes.has(idx)) return;
    svgParts.push(`<text class="line-label" x="${xFor(idx)}" y="${height - pad.bottom + 24}" text-anchor="middle">${fmtDay(day)}</text>`);
  });

  chartEl.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Usage over time by user">
    ${svgParts.join("")}
  </svg>`;

  legendEl.innerHTML = userList.map(user =>
    `<span class="item line-badge"><span class="dot" style="background:${userColor(user)}"></span>${user} (${userCounts[user] || 0})</span>`
  ).join("");

  const tooltip = document.getElementById("chart-tooltip");
  chartEl.querySelectorAll(".line-point").forEach(point => {
    const position = (e) => {
      const padPx = 16;
      let x = e.clientX + padPx;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - padPx;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    };
    point.addEventListener("mouseenter", (e) => {
      tooltip.textContent = point.getAttribute("data-tip");
      tooltip.style.display = "block";
      position(e);
    });
    point.addEventListener("mousemove", position);
    point.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
}

function renderAppUsageBucketChart(appName, events){
  const section = document.getElementById("app-focus-section");
  if (!appName){
    section.style.display = "none";
    return;
  }
  section.style.display = "block";

  const chartEl = document.getElementById("app-time-chart");
  const legendEl = document.getElementById("app-user-legend");
  const bucketSelect = document.getElementById("app-bucket-filter");
  const bucket = bucketSelect ? bucketSelect.value : currentAppBucket;

  if (events.length === 0){
    document.getElementById("app-focus-title").textContent = `Application focus — ${appName}`;
    document.getElementById("app-focus-side").innerHTML = `
      <div class="num">0</div>
      <div class="lbl">Total events</div>
      <div class="meta-row"><span>Unique users</span><span>0</span></div>
      <div class="meta-row"><span>Top user</span><span>—</span></div>
      <div class="meta-row"><span>Peak bucket</span><span>—</span></div>
      <div class="meta-row"><span>Peak bucket total</span><span>0</span></div>
    `;
    chartEl.innerHTML = `<div class="empty">No events for this app in the selected time range.</div>`;
    legendEl.innerHTML = "";
    return;
  }

  const toLocalDate = (ymd) => new Date(ymd + "T00:00:00");
  const ymd = (date) => localYmd(date);
  const bucketStart = (dateStr) => {
    const d = toLocalDate(dateStr);
    if (bucket === "day") return ymd(d);
    if (bucket === "week"){
      const dow = (d.getDay() + 6) % 7;
      d.setDate(d.getDate() - dow);
      return ymd(d);
    }
    if (bucket === "month") return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
    if (bucket === "year") return `${d.getFullYear()}-01-01`;
    return ymd(d);
  };
  const nextBucket = (bucketYmd) => {
    const d = toLocalDate(bucketYmd);
    if (bucket === "day") d.setDate(d.getDate() + 1);
    else if (bucket === "week") d.setDate(d.getDate() + 7);
    else if (bucket === "month") d.setMonth(d.getMonth() + 1, 1);
    else if (bucket === "year") d.setFullYear(d.getFullYear() + 1, 0, 1);
    return ymd(d);
  };
  const bucketLabel = (bucketYmd) => {
    const d = toLocalDate(bucketYmd);
    if (bucket === "day") return fmtDay(bucketYmd);
    if (bucket === "week") return fmtDay(bucketYmd);
    if (bucket === "month") return d.toLocaleDateString(undefined, {month:"short", year:"numeric"});
    if (bucket === "year") return String(d.getFullYear());
    return fmtDay(bucketYmd);
  };
  const bucketKeySort = (a, b) => a.localeCompare(b);

  const totalsByBucket = {};
  const usersByBucket = {};
  events.forEach(e => {
    const key = bucketStart(e.date);
    totalsByBucket[key] = (totalsByBucket[key] || 0) + 1;
    usersByBucket[key] = usersByBucket[key] || {};
    usersByBucket[key][e.username] = (usersByBucket[key][e.username] || 0) + 1;
  });

  const allUsers = Array.from(new Set(events.map(e => e.username))).sort();
  const total = events.length;
  const uniqueUsers = allUsers.length;
  const topUser = allUsers.map(u => [u, events.filter(e => e.username === u).length]).sort((a,b) => b[1] - a[1])[0];
  const bucketKeys = Object.keys(totalsByBucket).sort(bucketKeySort);
  const firstBucket = bucketKeys[0];
  const lastBucket = bucketKeys[bucketKeys.length - 1];
  const peakBucket = bucketKeys.slice().sort((a, b) => (totalsByBucket[b] || 0) - (totalsByBucket[a] || 0))[0];

  document.getElementById("app-focus-title").textContent = `Application focus — ${appName}`;
  document.getElementById("app-focus-side").innerHTML = `
    <div class="num">${total}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>Unique users</span><span>${uniqueUsers}</span></div>
    <div class="meta-row"><span>Top user</span><span>${topUser ? `${topUser[0]} (${topUser[1]})` : "—"}</span></div>
    <div class="meta-row"><span>Peak bucket</span><span>${peakBucket ? bucketLabel(peakBucket) : "—"}</span></div>
    <div class="meta-row"><span>Peak bucket total</span><span>${peakBucket ? totalsByBucket[peakBucket] : 0}</span></div>
    <div class="app-bucket-row">
      <span>Bucket</span>
      <select id="app-bucket-filter-clone">
        <option value="day" ${bucket === "day" ? "selected" : ""}>1 day</option>
        <option value="week" ${bucket === "week" ? "selected" : ""}>1 week</option>
        <option value="month" ${bucket === "month" ? "selected" : ""}>1 month</option>
        <option value="year" ${bucket === "year" ? "selected" : ""}>1 year</option>
      </select>
    </div>
  `;
  const bucketClone = document.getElementById("app-bucket-filter-clone");
  if (bucketClone){
    bucketClone.addEventListener("change", (e) => {
      currentAppBucket = e.target.value;
      const main = document.getElementById("app-bucket-filter");
      if (main) main.value = currentAppBucket;
      applyFilterAndRender();
    });
  }

  if (!firstBucket || !lastBucket){
    chartEl.innerHTML = `<div class="empty">No events for this app in the selected time range.</div>`;
    legendEl.innerHTML = "";
    return;
  }

  const expandedBuckets = [];
  for (let cursor = firstBucket; cursor <= lastBucket; cursor = nextBucket(cursor)){
    expandedBuckets.push(cursor);
    if (expandedBuckets.length > 2000) break;
  }

  const lineColor = "#5eead4";
  const width = 1120;
  const height = 340;
  const pad = {top: 18, right: 28, bottom: 54, left: 56};
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxY = Math.max(1, ...expandedBuckets.map(key => totalsByBucket[key] || 0));
  const xStep = expandedBuckets.length === 1 ? 0 : plotW / (expandedBuckets.length - 1);
  const xFor = (idx) => pad.left + (expandedBuckets.length === 1 ? plotW / 2 : idx * xStep);
  const yFor = (value) => pad.top + plotH - (value / maxY) * plotH;
  const escapeXml = (value) => String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  const svgParts = [];
  for (let i = 0; i <= 4; i++){
    const y = pad.top + (plotH / 4) * i;
    const tickValue = Math.round(maxY - (maxY / 4) * i);
    svgParts.push(`<line class="line-grid" x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}"></line>`);
    svgParts.push(`<text class="line-label" x="${pad.left - 10}" y="${y + 4}" text-anchor="end">${tickValue}</text>`);
  }
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${height - pad.bottom}" x2="${width - pad.right}" y2="${height - pad.bottom}"></line>`);
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${height - pad.bottom}"></line>`);

  const points = expandedBuckets.map((bucketYmd, idx) => ({
    x: xFor(idx),
    y: yFor(totalsByBucket[bucketYmd] || 0),
    count: totalsByBucket[bucketYmd] || 0,
    day: bucketYmd,
  }));
  const path = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
  svgParts.push(`<path class="line-path" d="${path}" stroke="${lineColor}"></path>`);
  points.forEach(p => {
    svgParts.push(`<circle class="line-point" cx="${p.x}" cy="${p.y}" r="4.5" fill="${lineColor}" data-tip="${escapeXml(`${appName}: ${p.count} in ${bucketLabel(p.day)}`)}"></circle>`);
  });

  const desiredLabels = Math.min(12, expandedBuckets.length);
  const labelIndexes = new Set();
  if (expandedBuckets.length <= desiredLabels){
    for (let i = 0; i < expandedBuckets.length; i++) labelIndexes.add(i);
  } else {
    for (let i = 0; i < desiredLabels; i++){
      labelIndexes.add(Math.round((i * (expandedBuckets.length - 1)) / (desiredLabels - 1)));
    }
  }
  expandedBuckets.forEach((bucketYmd, idx) => {
    if (!labelIndexes.has(idx)) return;
    svgParts.push(`<text class="line-label" x="${xFor(idx)}" y="${height - pad.bottom + 24}" text-anchor="middle">${escapeXml(bucketLabel(bucketYmd))}</text>`);
  });

  chartEl.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Usage over time by bucket">
    ${svgParts.join("")}
  </svg>`;
  legendEl.innerHTML = `<span class="item line-badge"><span class="dot" style="background:${lineColor}"></span>Total usage</span>`;

  const tooltip = document.getElementById("chart-tooltip");
  chartEl.querySelectorAll(".line-point").forEach(point => {
    const position = (e) => {
      const padPx = 16;
      let x = e.clientX + padPx;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - padPx;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    };
    point.addEventListener("mouseenter", (e) => {
      tooltip.textContent = point.getAttribute("data-tip");
      tooltip.style.display = "block";
      position(e);
    });
    point.addEventListener("mousemove", position);
    point.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
}

function renderAppUsageBucketChart(appName, events){
  const section = document.getElementById("app-focus-section");
  section.style.display = "block";

  const chartEl = document.getElementById("app-time-chart");
  const legendEl = document.getElementById("app-user-legend");
  const bucketSelect = document.getElementById("app-bucket-filter-clone");
  const bucket = bucketSelect ? bucketSelect.value : currentAppBucket;
  const mode = appName ? "single" : "all";

  if (bucketSelect){
    bucketSelect.onchange = (e) => {
      currentAppBucket = e.target.value;
      applyFilterAndRender();
    };
  }

  if (events.length === 0){
    document.getElementById("app-focus-title").textContent = mode === "single"
      ? `Application focus — ${appName}`
      : "Application focus — All apps";
    document.getElementById("app-focus-side").innerHTML = `
      <div class="num">0</div>
      <div class="lbl">Total events</div>
      <div class="meta-row"><span>${mode === "single" ? "Unique users" : "Unique apps"}</span><span>0</span></div>
      <div class="meta-row"><span>${mode === "single" ? "Top user" : "Top app"}</span><span>—</span></div>
      <div class="meta-row"><span>Peak bucket</span><span>—</span></div>
      <div class="meta-row"><span>Peak bucket total</span><span>0</span></div>
      <div class="app-bucket-row">
        <span>Bucket</span>
        <select id="app-bucket-filter-clone">
          <option value="day" ${bucket === "day" ? "selected" : ""}>1 day</option>
          <option value="week" ${bucket === "week" ? "selected" : ""}>1 week</option>
          <option value="month" ${bucket === "month" ? "selected" : ""}>1 month</option>
          <option value="year" ${bucket === "year" ? "selected" : ""}>1 year</option>
        </select>
      </div>
    `;
    chartEl.innerHTML = `<div class="empty">No events in the selected time range.</div>`;
    legendEl.innerHTML = "";
    return;
  }

  const toLocalDate = (ymd) => new Date(ymd + "T00:00:00");
  const ymd = (date) => localYmd(date);
  const bucketStart = (dateStr) => {
    const d = toLocalDate(dateStr);
    if (bucket === "day") return ymd(d);
    if (bucket === "week"){
      const dow = (d.getDay() + 6) % 7;
      d.setDate(d.getDate() - dow);
      return ymd(d);
    }
    if (bucket === "month") return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
    if (bucket === "year") return `${d.getFullYear()}-01-01`;
    return ymd(d);
  };
  const nextBucket = (bucketYmd) => {
    const d = toLocalDate(bucketYmd);
    if (bucket === "day") d.setDate(d.getDate() + 1);
    else if (bucket === "week") d.setDate(d.getDate() + 7);
    else if (bucket === "month") d.setMonth(d.getMonth() + 1, 1);
    else if (bucket === "year") d.setFullYear(d.getFullYear() + 1, 0, 1);
    return ymd(d);
  };
  const bucketLabel = (bucketYmd) => {
    const d = toLocalDate(bucketYmd);
    if (bucket === "day") return fmtDay(bucketYmd);
    if (bucket === "week") return `${fmtDay(bucketYmd)}`;
    if (bucket === "month") return d.toLocaleDateString(undefined, {month:"short", year:"numeric"});
    if (bucket === "year") return String(d.getFullYear());
    return fmtDay(bucketYmd);
  };

  const bucketKeysSet = new Set();
  const allApps = Array.from(new Set(events.map(e => e.app_name))).sort();
  const totalsByBucket = {};
  const seriesByApp = {};
  const countsByApp = {};

  events.forEach(e => {
    const key = bucketStart(e.date);
    bucketKeysSet.add(key);
    totalsByBucket[key] = (totalsByBucket[key] || 0) + 1;
    countsByApp[e.app_name] = (countsByApp[e.app_name] || 0) + 1;
    if (mode === "all"){
      seriesByApp[e.app_name] = seriesByApp[e.app_name] || {};
      seriesByApp[e.app_name][key] = (seriesByApp[e.app_name][key] || 0) + 1;
    }
  });
  if (mode === "single"){
    seriesByApp[appName] = totalsByBucket;
  }

  const bucketKeys = Array.from(bucketKeysSet).sort((a, b) => a.localeCompare(b));
  const firstBucket = bucketKeys[0];
  const lastBucket = bucketKeys[bucketKeys.length - 1];
  const expandedBuckets = [];
  for (let cursor = firstBucket; cursor <= lastBucket; cursor = nextBucket(cursor)){
    expandedBuckets.push(cursor);
    if (expandedBuckets.length > 2000) break;
  }

  const total = events.length;
  const bucketTotals = expandedBuckets.map(key => totalsByBucket[key] || 0);
  const peakBucket = expandedBuckets.slice().sort((a, b) => (totalsByBucket[b] || 0) - (totalsByBucket[a] || 0))[0];
  const peakBucketTotal = peakBucket ? (totalsByBucket[peakBucket] || 0) : 0;
  const topUser = mode === "single"
    ? Object.entries(events.reduce((acc, e) => {
        acc[e.username] = (acc[e.username] || 0) + 1;
        return acc;
      }, {})).sort((a, b) => b[1] - a[1])[0]
    : null;
  const topApp = mode === "all"
    ? Object.entries(countsByApp).sort((a, b) => b[1] - a[1])[0]
    : null;

  document.getElementById("app-focus-title").textContent = mode === "single"
    ? `Application focus — ${appName}`
    : "Application focus — All apps";
  document.getElementById("app-focus-side").innerHTML = `
    <div class="num">${total}</div>
    <div class="lbl">Total events</div>
    <div class="meta-row"><span>${mode === "single" ? "Unique users" : "Unique apps"}</span><span>${mode === "single" ? new Set(events.map(e => e.username)).size : allApps.length}</span></div>
    <div class="meta-row"><span>${mode === "single" ? "Top user" : "Top app"}</span><span>${mode === "single" ? (topUser ? `${topUser[0]} (${topUser[1]})` : "—") : (topApp ? `${topApp[0]} (${topApp[1]})` : "—")}</span></div>
    <div class="meta-row"><span>Peak bucket</span><span>${peakBucket ? bucketLabel(peakBucket) : "—"}</span></div>
    <div class="meta-row"><span>Peak bucket total</span><span>${peakBucketTotal}</span></div>
    <div class="app-bucket-row">
      <span>Bucket</span>
      <select id="app-bucket-filter-clone">
        <option value="day" ${bucket === "day" ? "selected" : ""}>1 day</option>
        <option value="week" ${bucket === "week" ? "selected" : ""}>1 week</option>
        <option value="month" ${bucket === "month" ? "selected" : ""}>1 month</option>
        <option value="year" ${bucket === "year" ? "selected" : ""}>1 year</option>
      </select>
    </div>
  `;

  const bucketClone = document.getElementById("app-bucket-filter-clone");
  if (bucketClone){
    bucketClone.onchange = (e) => {
      currentAppBucket = e.target.value;
      applyFilterAndRender();
    };
  }

  const width = 1120;
  const height = 340;
  const pad = {top: 18, right: 28, bottom: 54, left: 56};
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxY = Math.max(1, ...expandedBuckets.map(key => totalsByBucket[key] || 0), ...(mode === "all" ? allApps.flatMap(app => expandedBuckets.map(key => (seriesByApp[app] && seriesByApp[app][key]) || 0)) : []));
  const xStep = expandedBuckets.length === 1 ? 0 : plotW / (expandedBuckets.length - 1);
  const xFor = (idx) => pad.left + (expandedBuckets.length === 1 ? plotW / 2 : idx * xStep);
  const yFor = (value) => pad.top + plotH - (value / maxY) * plotH;
  const escapeXml = (value) => String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  const svgParts = [];
  for (let i = 0; i <= 4; i++){
    const y = pad.top + (plotH / 4) * i;
    const tickValue = Math.round(maxY - (maxY / 4) * i);
    svgParts.push(`<line class="line-grid" x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}"></line>`);
    svgParts.push(`<text class="line-label" x="${pad.left - 10}" y="${y + 4}" text-anchor="end">${tickValue}</text>`);
  }
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${height - pad.bottom}" x2="${width - pad.right}" y2="${height - pad.bottom}"></line>`);
  svgParts.push(`<line class="line-axis" x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${height - pad.bottom}"></line>`);

  const visibleApps = mode === "all"
    ? allApps.filter(app => !currentAppHiddenApps.has(app))
    : [appName];
  const paletteApps = mode === "all" ? allApps : [appName];
  if (visibleApps.length === 0){
    chartEl.innerHTML = `<div class="empty">All app lines are hidden. Click the legend items to bring one back.</div>`;
    legendEl.innerHTML = allApps.map(app => {
      const color = colorFor(app, allApps);
      return `<span class="item line-badge toggleable is-hidden" data-app="${app}"><span class="dot" style="background:${color}"></span>${app} (${countsByApp[app] || 0})</span>`;
    }).join("");
    legendEl.querySelectorAll(".toggleable").forEach(item => {
      item.addEventListener("click", () => {
        const app = item.getAttribute("data-app");
        if (!app) return;
        if (currentAppHiddenApps.has(app)) currentAppHiddenApps.delete(app);
        else currentAppHiddenApps.add(app);
        applyFilterAndRender();
      });
    });
    return;
  }
  visibleApps.forEach(app => {
    const color = colorFor(app, paletteApps);
    const series = seriesByApp[app] || {};
    const points = expandedBuckets.map((bucketYmd, idx) => ({
      x: xFor(idx),
      y: yFor(series[bucketYmd] || 0),
      count: series[bucketYmd] || 0,
      bucket: bucketYmd,
    }));
    const path = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
    svgParts.push(`<path class="line-path" d="${path}" stroke="${color}"></path>`);
    points.forEach(p => {
      svgParts.push(`<circle class="line-point" cx="${p.x}" cy="${p.y}" r="4.5" fill="${color}" data-tip="${escapeXml(`${app}: ${p.count} in ${bucketLabel(p.bucket)}`)}"></circle>`);
    });
  });

  const desiredLabels = Math.min(12, expandedBuckets.length);
  const labelIndexes = new Set();
  if (expandedBuckets.length <= desiredLabels){
    for (let i = 0; i < expandedBuckets.length; i++) labelIndexes.add(i);
  } else {
    for (let i = 0; i < desiredLabels; i++){
      labelIndexes.add(Math.round((i * (expandedBuckets.length - 1)) / (desiredLabels - 1)));
    }
  }
  expandedBuckets.forEach((bucketYmd, idx) => {
    if (!labelIndexes.has(idx)) return;
    svgParts.push(`<text class="line-label" x="${xFor(idx)}" y="${height - pad.bottom + 24}" text-anchor="middle">${escapeXml(bucketLabel(bucketYmd))}</text>`);
  });

  chartEl.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Usage over time by bucket">
    ${svgParts.join("")}
  </svg>`;

  if (mode === "single"){
    legendEl.innerHTML = `<span class="item line-badge"><span class="dot" style="background:${colorFor(appName, [appName])}"></span>${appName}</span>`;
  } else {
    legendEl.innerHTML = allApps.map(app => {
      const hidden = currentAppHiddenApps.has(app);
      const color = colorFor(app, allApps);
      return `<span class="item line-badge toggleable ${hidden ? "is-hidden" : ""}" data-app="${app}"><span class="dot" style="background:${color}"></span>${app} (${countsByApp[app] || 0})</span>`;
    }).join("");
    legendEl.querySelectorAll(".toggleable").forEach(item => {
      item.addEventListener("click", () => {
        const app = item.getAttribute("data-app");
        if (!app) return;
        if (currentAppHiddenApps.has(app)) currentAppHiddenApps.delete(app);
        else currentAppHiddenApps.add(app);
        applyFilterAndRender();
      });
    });
  }

  const tooltip = document.getElementById("chart-tooltip");
  chartEl.querySelectorAll(".line-point").forEach(point => {
    const position = (e) => {
      const padPx = 16;
      let x = e.clientX + padPx;
      let y = e.clientY - 12;
      const maxX = window.innerWidth - tooltip.offsetWidth - 10;
      if (x > maxX) x = e.clientX - tooltip.offsetWidth - padPx;
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    };
    point.addEventListener("mouseenter", (e) => {
      tooltip.textContent = point.getAttribute("data-tip");
      tooltip.style.display = "block";
      position(e);
    });
    point.addEventListener("mousemove", position);
    point.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });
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
    const columnTotals = {};
    let grandTotal = 0;
    appList.forEach(a => { columnTotals[a] = 0; });

    let rows = userList.map(u => {
      const cells = appList.map(a => {
        const c = (userAppCount[u] && userAppCount[u][a]) || 0;
        columnTotals[a] += c;
        grandTotal += c;
        return `<td class="num-cell">${c ? c : "&middot;"}</td>`;
      }).join("");
      const rowTotal = Object.values(userAppCount[u] || {}).reduce((a,b)=>a+b,0);
      return `<tr><td>${u}</td>${cells}<td class="num-cell"><strong>${rowTotal}</strong></td></tr>`;
    }).join("");
    const totalCells = appList.map(a => `<td class="num-cell"><strong>${columnTotals[a] || 0}</strong></td>`).join("");
    const head = appList.map(a => `<th><span class="app-pill" style="border-color:${colorFor(a, globalAppList)};color:${colorFor(a, globalAppList)}">${a}</span></th>`).join("");
    matrixEl.innerHTML = `<table>
      <thead><tr><th>User</th>${head}<th>Total</th></tr></thead>
      <tbody>${rows}<tr><td><strong>TOTAL</strong></td>${totalCells}<td class="num-cell"><strong>${grandTotal}</strong></td></tr></tbody>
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
