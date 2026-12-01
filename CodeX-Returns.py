import base64
import ctypes
import hashlib
import hmac
import json
import os
import platform
import random
import re
import shutil
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

import requests
import webview

# ==============================================================================
# 1. TINY BOOTSTRAP CONFIGURATION (EDIT AS NEEDED)
# ==============================================================================
ASSETS_REPO_URL = "https://github.com/Returns-CodeX/assets"
ASSETS_BRANCH = "main"

GAME_REPOS = [
    {
        "url": "https://github.com/Returns-CodeX/CodeX-files",
        "branch": "files",
        "folder": "files",
    },
    {
        "url": "https://github.com/Returns-CodeX/VIP",
        "branch": "main",
        "folder": "games",
    },
]

BASE_PORT = 8000
MAX_WORKERS = 24
MIN_SYNC_INTERVAL_SEC = 15.0
WINDOW_TITLE = "Ali's Productions Presents CODEX-RETURNS"

DEFAULT_CONFIG = {
    "assets_repo_url": ASSETS_REPO_URL,
    "assets_branch": ASSETS_BRANCH,
    "game_repos": GAME_REPOS,
    "max_workers": MAX_WORKERS,
    "show_boot_overlay": True,
    "bg_interaction_mode": "repel",
    "bg_density": 84,
}


DEFAULT_QUOTES = [
    ("It is fine to get hurt\nwounds always heal\nanyways, chicks dig scars.", "ALI"),
    ("I don't hold grudges,\nI just remember\nwho was there.", "ALI"),
    ("I don't need\na comeback,\nI never left and never will.", "ALI"),
    ("Scars are just,\nproof I showed up\nand survived.", "ALI"),
]

BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / ".cache"
ASSETS_CACHE_DIR = CACHE_DIR / "assets"
GAMES_CACHE_DIR = CACHE_DIR / "games"
INDEX_CACHE_PATH = CACHE_DIR / "games_index.json"
USER_STATE_PATH = CACHE_DIR / "launcher_state.json"

FALLBACK_UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Ali's Productions Presents CODEX-RETURNS</title>
<style>
:root {
  --bg: #050507;
  --panel: #10090c;
  --red: #ff0022;
  --red-dark: #990014;
  --gold: #d4af37;
  --text: #f5f5f7;
  --muted: #9e98a2;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  background: radial-gradient(circle at top, #1d0409 0%, var(--bg) 70%);
  color: var(--text);
  font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  min-height: 100vh;
}
.hidden { display: none !important; }
.center-screen {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.5rem;
}
.card {
  width: 100%;
  max-width: 440px;
  background: var(--panel);
  border: 1px solid rgba(255, 0, 34, 0.45);
  border-radius: 8px;
  padding: 1.8rem;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.85);
}
.presenter {
  color: var(--gold);
  font-size: 0.75rem;
  letter-spacing: 3px;
  text-transform: uppercase;
  font-weight: 700;
}
.title {
  color: var(--red);
  font-size: 1.75rem;
  font-weight: 900;
  letter-spacing: 2px;
  margin: 0.25rem 0 0.75rem;
}
.muted { color: var(--muted); font-size: 0.92rem; line-height: 1.45; }
label {
  display: block;
  margin-top: 1rem;
  margin-bottom: 0.35rem;
  font-size: 0.8rem;
  letter-spacing: 1px;
  text-transform: uppercase;
  color: var(--gold);
}
input, select {
  width: 100%;
  padding: 0.65rem 0.8rem;
  border-radius: 5px;
  border: 1px solid rgba(255, 0, 34, 0.35);
  background: #070608;
  color: var(--text);
  font-size: 1rem;
}
input:focus, select:focus { outline: none; border-color: var(--red); }
button {
  cursor: pointer;
  border: none;
  border-radius: 5px;
  font-weight: 700;
  letter-spacing: 0.8px;
}
button:disabled { opacity: 0.45; cursor: not-allowed; }
.btn-primary {
  width: 100%;
  margin-top: 1.1rem;
  padding: 0.72rem 1rem;
  background: linear-gradient(135deg, var(--red-dark), var(--red));
  color: #fff;
}
.btn-ghost {
  padding: 0.45rem 0.75rem;
  background: rgba(255, 255, 255, 0.06);
  color: var(--text);
  border: 1px solid rgba(255, 255, 255, 0.14);
  font-size: 0.82rem;
}
.err {
  margin-top: 0.8rem;
  color: #ff8899;
  font-size: 0.9rem;
  min-height: 1.2rem;
}
.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(8, 7, 10, 0.95);
  border-bottom: 1px solid rgba(255, 0, 34, 0.35);
  padding: 0.7rem 1.25rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}
.tabs { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.tab-btn {
  padding: 0.45rem 0.8rem;
  background: transparent;
  color: var(--muted);
  border: 1px solid transparent;
  font-size: 0.82rem;
}
.tab-btn.active {
  color: #fff;
  background: rgba(255, 0, 34, 0.22);
  border-color: var(--red);
}
.shell { max-width: 1380px; margin: 0 auto; padding: 1.25rem; }
.panel {
  background: var(--panel);
  border: 1px solid rgba(255, 0, 34, 0.3);
  border-radius: 8px;
  padding: 1.25rem;
  margin-bottom: 1rem;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
  gap: 0.9rem;
  margin-top: 0.9rem;
}
.game-card {
  background: #09080b;
  border: 1px solid rgba(255, 0, 34, 0.28);
  border-radius: 6px;
  padding: 0.95rem;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 0.65rem;
}
.badge {
  display: inline-block;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  background: rgba(212, 175, 55, 0.16);
  color: var(--gold);
  font-size: 0.72rem;
  font-weight: 700;
}
.row { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: center; justify-content: space-between; }
table { width: 100%; border-collapse: collapse; margin-top: 0.75rem; font-size: 0.92rem; }
th, td { text-align: left; padding: 0.55rem; border-bottom: 1px solid rgba(255,255,255,0.08); }
th { color: var(--gold); font-size: 0.78rem; text-transform: uppercase; }
</style>
</head>
<body>
<div id="view-login" class="center-screen">
  <div class="card">
    <div class="presenter">Ali's Productions Presents</div>
    <div class="title">CODEX-RETURNS</div>
    <p class="muted" id="login-sync-status">Syncing assets...</p>

    <div id="step-name">
      <label for="input-name">Your Name</label>
      <input id="input-name" type="text" autocomplete="off" placeholder="Enter registered name" />
      <button class="btn-primary" id="btn-next-name">CONTINUE</button>
    </div>

    <div id="step-password" class="hidden">
      <h3 id="hello-greeting" style="margin-top:0.85rem;color:var(--gold);"></h3>
      <label for="input-password">Password</label>
      <input id="input-password" type="password" placeholder="Enter password" />
      <button class="btn-primary" id="btn-login">LOG IN</button>
      <button class="btn-ghost" id="btn-back-name" style="margin-top:0.5rem;width:100%;">USE DIFFERENT NAME</button>
    </div>

    <div class="err" id="login-error"></div>
  </div>
</div>

<div id="view-maintenance" class="center-screen hidden">
  <div class="card">
    <div class="presenter">System Notice</div>
    <div class="title">MAINTENANCE MODE</div>
    <p class="muted" id="maint-message"></p>
    <p class="muted" id="maint-eta" style="margin-top:0.5rem;color:var(--gold);"></p>
    <button class="btn-primary hidden" id="btn-bypass-maint">BYPASS AS ADMIN</button>
    <button class="btn-ghost" id="btn-maint-logout" style="margin-top:0.6rem;width:100%;">SIGN OUT</button>
  </div>
</div>

<div id="view-app" class="hidden">
  <div class="topbar">
    <div class="row">
      <strong style="color:var(--red);letter-spacing:1.5px;">CODEX-RETURNS</strong>
      <span class="badge" id="user-badge">MEMBER</span>
      <span class="muted" id="user-greeting"></span>
    </div>
    <div class="tabs">
      <button class="tab-btn active" data-tab="home">Home</button>
      <button class="tab-btn" data-tab="games">Games</button>
      <button class="tab-btn" data-tab="library">Library</button>
      <button class="tab-btn" data-tab="activity">Activity</button>
      <button class="tab-btn" data-tab="stats">Stats</button>
      <button class="tab-btn" data-tab="settings">Settings</button>
    </div>
    <button class="btn-ghost" id="btn-logout">SIGN OUT</button>
  </div>

  <div class="shell">
    <div class="panel">
      <div class="row">
        <strong style="color:var(--gold);font-size:0.85rem;">ACTIVE GAME PORTS</strong>
        <button class="btn-ghost" id="btn-stop-all">STOP ALL</button>
      </div>
      <div id="ports-bar" class="muted" style="margin-top:0.4rem;">None active.</div>
    </div>

    <section id="tab-home" class="panel">
      <div id="announcement-box" class="badge hidden" style="margin-bottom:0.75rem;"></div>
      <blockquote id="quote-text" style="font-size:1.15rem;white-space:pre-line;"></blockquote>
      <div class="row" style="margin-top:0.6rem;">
        <span style="color:var(--gold);font-weight:700;" id="quote-author"></span>
        <button class="btn-ghost" id="btn-next-quote">NEXT QUOTE</button>
      </div>
    </section>

    <section id="tab-games" class="panel hidden">
      <div class="row">
        <input id="search-box" type="search" placeholder="Search game by name or #number..." style="max-width:340px;" />
        <div class="row">
          <button class="btn-ghost" id="btn-refresh-games">REFRESH</button>
          <button class="btn-ghost" id="btn-random-game">RANDOM</button>
        </div>
      </div>
      <p class="muted" id="launch-status" style="margin-top:0.75rem;"></p>
      <div class="grid" id="games-grid"></div>
    </section>

    <section id="tab-library" class="panel hidden">
      <div class="row">
        <strong id="lib-summary">Cached Library</strong>
        <button class="btn-ghost" id="btn-clear-cache">CLEAR CACHE</button>
      </div>
      <div class="grid" id="library-grid"></div>
    </section>

    <section id="tab-activity" class="panel hidden">
      <strong>Recent Play Activity</strong>
      <table>
        <thead><tr><th>Time</th><th>Game</th><th>Port</th><th>Duration</th><th>Source</th></tr></thead>
        <tbody id="activity-body"></tbody>
      </table>
    </section>

    <section id="tab-stats" class="panel hidden">
      <strong>System &amp; Playtime Telemetry</strong>
      <div id="stats-grid" class="grid"></div>
    </section>

    <section id="tab-settings" class="panel hidden">
      <strong>Launcher Settings</strong>
      <label for="cfg-assets-repo">Assets Repo URL</label>
      <input id="cfg-assets-repo" type="text" />
      <label for="cfg-games-repo">Games Repo URL</label>
      <input id="cfg-games-repo" type="text" />
      <label for="cfg-workers">Download Workers (1-64)</label>
      <input id="cfg-workers" type="number" min="1" max="64" />
      <button class="btn-primary" id="btn-save-cfg" style="max-width:220px;">SAVE SETTINGS</button>
    </section>
  </div>
</div>

<script>
let sessionUser = null;
let allGames = [];

function $(id) { return document.getElementById(id); }
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, m => ({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  }[m]));
}

function showView(name) {
  $("view-login").classList.toggle("hidden", name !== "login");
  $("view-maintenance").classList.toggle("hidden", name !== "maintenance");
  $("view-app").classList.toggle("hidden", name !== "app");
}

function switchTab(tab) {
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
  ["home","games","library","activity","stats","settings"].forEach(t => {
    $("tab-" + t).classList.toggle("hidden", t !== tab);
  });
  if (tab === "games") renderGames($("search-box").value);
  if (tab === "library") loadLibrary();
  if (tab === "activity") loadActivity();
  if (tab === "stats") loadStats();
}

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

$("btn-next-name").addEventListener("click", async () => {
  $("login-error").textContent = "";
  const name = $("input-name").value.trim();
  if (!name) { $("login-error").textContent = "Enter your name."; return; }
  const res = await window.pywebview.api.check_user_name(name);
  if (!res.ok) { $("login-error").textContent = res.error; return; }
  $("hello-greeting").textContent = `Hello ${res.name}!`;
  $("step-name").classList.add("hidden");
  $("step-password").classList.remove("hidden");
  $("input-password").value = "";
  $("input-password").focus();
});

$("btn-back-name").addEventListener("click", () => {
  $("login-error").textContent = "";
  $("step-password").classList.add("hidden");
  $("step-name").classList.remove("hidden");
  $("input-name").focus();
});

$("btn-login").addEventListener("click", async () => {
  $("login-error").textContent = "";
  const name = $("input-name").value.trim();
  const pw = $("input-password").value;
  const res = await window.pywebview.api.verify_login(name, pw);
  if (!res.ok) { $("login-error").textContent = res.error; return; }
  enterAuthenticatedSession(res.user, res.maintenance);
});

$("input-name").addEventListener("keydown", e => { if (e.key === "Enter") $("btn-next-name").click(); });
$("input-password").addEventListener("keydown", e => { if (e.key === "Enter") $("btn-login").click(); });

function enterAuthenticatedSession(user, maint) {
  sessionUser = user;
  $("user-greeting").textContent = `Hello ${user.name}!`;
  $("user-badge").textContent = `${user.role || "member"}${user.badge ? " · " + user.badge : ""}`.toUpperCase();
  if (maint && maint.enabled && !(maint.allow_admin_bypass && user.role === "admin")) {
    $("maint-message").textContent = maint.message || "Scheduled maintenance in progress.";
    $("maint-eta").textContent = maint.eta ? `ETA: ${maint.eta}` : "";
    $("btn-bypass-maint").classList.toggle("hidden", user.role !== "admin");
    showView("maintenance");
    return;
  }
  showView("app");
  switchTab("home");
  refreshGames(false);
}

$("btn-bypass-maint").addEventListener("click", () => {
  showView("app");
  switchTab("home");
  refreshGames(false);
});

async function logoutNow() {
  await window.pywebview.api.logout();
  sessionUser = null;
  $("input-name").value = "";
  $("input-password").value = "";
  $("step-password").classList.add("hidden");
  $("step-name").classList.remove("hidden");
  $("login-error").textContent = "";
  showView("login");
}

$("btn-logout").addEventListener("click", logoutNow);
$("btn-maint-logout").addEventListener("click", logoutNow);

function renderPorts(servers) {
  if (!servers || !servers.length) {
    $("ports-bar").textContent = "None active.";
    return;
  }
  $("ports-bar").innerHTML = servers.map(s =>
    `<span style="margin-right:0.8rem;">#${esc(s.number)} ${esc(s.name)} -> <strong>:${esc(s.port)}</strong></span>`
  ).join("");
}

$("btn-stop-all").addEventListener("click", async () => {
  const res = await window.pywebview.api.stop_all_servers();
  renderPorts(res.servers || []);
});

$("btn-next-quote").addEventListener("click", async () => {
  const q = await window.pywebview.api.cycle_quote();
  $("quote-text").textContent = (q.lines || []).join("\\n");
  $("quote-author").textContent = `— ${q.author || "CODEX"}`;
});

function renderGames(filterText = "") {
  const q = filterText.trim().toLowerCase().replace(/^#/, "");
  const filtered = allGames.filter(g =>
    !q || g.name.toLowerCase().includes(q) || String(g.number).includes(q)
  );
  $("games-grid").innerHTML = filtered.map(g => `
    <div class="game-card">
      <div>
        <div class="row">
          <span style="color:var(--gold);font-weight:700;">#${g.number}</span>
          ${g.cached ? '<span class="badge">CACHED</span>' : ""}
        </div>
        <div style="font-weight:700;margin-top:0.35rem;">${esc(g.title || g.name)}</div>
        <div class="muted" style="font-size:0.82rem;margin-top:0.2rem;">
          ${g.plays || 0} plays · ${esc(g.playtime_label || "0s")}
        </div>
      </div>
      <button class="btn-primary" style="margin-top:0.5rem;" onclick="launchGame(${g.number})">PLAY</button>
    </div>
  `).join("") || '<p class="muted">No games match.</p>';
}

window.updateLaunchProgress = function(p) {
  if (!p) return;
  $("launch-status").textContent = `${p.stage || ""} ${p.percent != null ? "(" + p.percent + "%)" : ""} ${p.current_file || ""}`;
};

async function launchGame(num) {
  $("launch-status").textContent = `Launching game #${num}...`;
  const res = await window.pywebview.api.launch_game_by_number(num, false);
  renderPorts(res.servers || []);
  if (!res.ok) {
    $("launch-status").textContent = `Error: ${res.error}`;
    return;
  }
  $("launch-status").textContent = `Running #${res.number} ${res.name} on ${res.url}`;
  await refreshGames(false);
}

async function refreshGames(force) {
  const res = await window.pywebview.api.get_games_list(force);
  renderPorts(res.servers || []);
  if (res.ok) {
    allGames = res.games || [];
    renderGames($("search-box").value);
  } else {
    $("launch-status").textContent = res.error || "Failed to load games.";
  }
}

$("search-box").addEventListener("input", e => renderGames(e.target.value));
$("btn-refresh-games").addEventListener("click", () => refreshGames(true));
$("btn-random-game").addEventListener("click", () => {
  if (!allGames.length) return;
  const pick = allGames[Math.floor(Math.random() * allGames.length)];
  launchGame(pick.number);
});

async function loadLibrary() {
  const res = await window.pywebview.api.get_library_details();
  $("lib-summary").textContent = `Cached Library (${res.items?.length || 0} · ${res.total_size_label || "0 B"})`;
  $("library-grid").innerHTML = (res.items || []).map(it => `
    <div class="game-card">
      <div>
        <strong>${esc(it.name)}</strong>
        <div class="muted">${esc(it.size_label)} · ${it.file_count} files</div>
      </div>
      <button class="btn-ghost" onclick="deleteCachedGame('${esc(it.name)}')">REMOVE</button>
    </div>
  `).join("") || '<p class="muted">Cache empty.</p>';
}

async function deleteCachedGame(name) {
  await window.pywebview.api.delete_game_cache(name);
  loadLibrary();
  refreshGames(false);
}

$("btn-clear-cache").addEventListener("click", async () => {
  await window.pywebview.api.clear_all_game_cache();
  loadLibrary();
  refreshGames(false);
});

async function loadActivity() {
  const res = await window.pywebview.api.get_activity();
  $("activity-body").innerHTML = (res.items || []).map(a => `
    <tr>
      <td>${esc(a.timestamp)}</td>
      <td>#${a.number} ${esc(a.name)}</td>
      <td>:${esc(a.port)}</td>
      <td>${esc(a.duration_label || "0s")}</td>
      <td>${esc(a.source)}</td>
    </tr>
  `).join("") || '<tr><td colspan="5" class="muted">No activity yet.</td></tr>';
}

async function loadStats() {
  const s = await window.pywebview.api.get_system_telemetry();
  const cards = [
    ["CPU", s.cpu_percent != null ? `${s.cpu_percent}%` : "N/A", `${s.cpu_cores} cores`],
    ["RAM", s.ram_percent != null ? `${s.ram_percent}%` : "N/A", `${s.ram_used} / ${s.ram_total}`],
    ["Playtime", s.total_playtime_label || "0s", `Launches: ${s.total_launches || 0}`],
    ["Cache", s.cache_size || "0 B", `${s.cached_games || 0} games · Uptime ${s.uptime}`]
  ];
  $("stats-grid").innerHTML = cards.map(([k, v, sub]) => `
    <div class="game-card">
      <span class="muted" style="font-size:0.78rem;">${esc(k)}</span>
      <strong style="font-size:1.3rem;color:var(--gold);">${esc(v)}</strong>
      <span class="muted" style="font-size:0.85rem;">${esc(sub)}</span>
    </div>
  `).join("");
}

$("btn-save-cfg").addEventListener("click", async () => {
  const res = await window.pywebview.api.save_settings({
    assets_repo_url: $("cfg-assets-repo").value.trim(),
    games_repo_url: $("cfg-games-repo").value.trim(),
    max_workers: parseInt($("cfg-workers").value, 10) || 24
  });
  if (res.ok) {
    await window.pywebview.api.sync_assets(true);
    refreshGames(true);
  }
});

window.addEventListener("pywebviewready", async () => {
  showView("login");
  $("login-sync-status").textContent = "Scanning remote assets & user table...";
  const boot = await window.pywebview.api.bootstrap_client();
  if (boot && boot.config) {
    $("cfg-assets-repo").value = boot.config.assets_repo_url || "";
    $("cfg-games-repo").value = boot.config.games_repo_url || "";
    $("cfg-workers").value = boot.config.max_workers || 24;
  }
  if (boot && boot.quote) {
    $("quote-text").textContent = (boot.quote.lines || []).join("\\n");
    $("quote-author").textContent = `— ${boot.quote.author || "CODEX"}`;
  }
  if (boot && boot.announcement) {
    $("announcement-box").textContent = boot.announcement;
    $("announcement-box").classList.remove("hidden");
  }
  renderPorts(boot?.servers || []);
  $("login-sync-status").textContent = boot?.sync_message || "Ready to sign in.";
  $("input-name").focus();
});
</script>
</body>
</html>
"""


def hide_console_window():
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def maximize_app_window(win):
    try:
        win.maximize()
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            hwnd = ctypes.windll.user32.FindWindowW(None, WINDOW_TITLE)
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 3)
        except Exception:
            pass


def verify_salted_password(
    password: str, salt_b64: str, expected_hash_hex: str, iterations: int = 200_000
) -> bool:
    if not password or not salt_b64 or not expected_hash_hex:
        return False
    try:
        salt = base64.b64decode(salt_b64.encode("ascii"))
        derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(derived.hex(), expected_hash_hex.strip().lower())
    except Exception:
        return False


def parse_github_repo(repo_url: str) -> tuple[str, str]:
    cleaned = (repo_url or "").strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    match = re.search(r"github\.com[:/]([^/]+)/([^/]+)$", cleaned)
    if match:
        return match.group(1), match.group(2)
    parts = cleaned.split("/")
    if len(parts) == 2 and all(parts):
        return parts[0], parts[1]
    raise ValueError(f"Invalid GitHub repository URL: {repo_url}")


def build_session(pool_size: int = MAX_WORKERS) -> requests.Session:
    workers = max(1, min(64, int(pool_size or MAX_WORKERS)))
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "CodeX-Returns-Bootstrap/1.1",
            "Accept": "application/vnd.github+json",
        }
    )
    adapter = requests.adapters.HTTPAdapter(pool_connections=workers, pool_maxsize=workers)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def find_free_port(preferred: int | None = None) -> tuple[int, bool]:
    if preferred is not None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", preferred))
                return preferred, True
            except OSError:
                pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1]), False


def format_speed(bps: float) -> str:
    if bps <= 0:
        return "0.0 KB/s"
    if bps >= 1024 * 1024:
        return f"{bps / (1024 * 1024):.2f} MB/s"
    return f"{bps / 1024:.1f} KB/s"


def format_size(num_bytes: int) -> str:
    n = max(0, int(num_bytes or 0))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    if n < 1024 * 1024 * 1024:
        return f"{n / (1024 * 1024):.2f} MB"
    return f"{n / (1024 * 1024 * 1024):.2f} GB"


def format_duration(seconds: float) -> str:
    sec = max(0, int(round(float(seconds or 0))))
    hrs, rem = divmod(sec, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}h {mins}m {secs}s"
    if mins > 0:
        return f"{mins}m {secs}s"
    return f"{secs}s"


def get_dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                total += p.stat().st_size
    except Exception:
        pass
    return total


def get_battery_status() -> dict:
    try:
        import psutil  # type: ignore

        bat = psutil.sensors_battery()
        if bat is not None:
            pct = max(0, min(100, int(round(bat.percent))))
            charging = bool(bat.power_plugged)
            return {
                "percent": pct,
                "charging": charging,
                "label": f"{pct}% {'(AC)' if charging else ''}".strip(),
            }
    except Exception:
        pass
    return {"percent": None, "charging": False, "label": "AC / Desktop"}


def get_system_stats(
    active_servers_count: int,
    cached_games_count: int,
    launcher_uptime_sec: float,
    total_playtime_sec: float,
    total_launches: int,
) -> dict:
    now = datetime.now()
    bat = get_battery_status()
    cpu_percent = None
    cpu_cores = os.cpu_count() or 1
    ram_used_str = "N/A"
    ram_total_str = "N/A"
    ram_percent = None
    proc_mem_str = "N/A"
    proc_threads = threading.active_count()

    try:
        import psutil  # type: ignore

        cpu_percent = round(float(psutil.cpu_percent(interval=0.05)), 1)
        cpu_cores = psutil.cpu_count(logical=True) or cpu_cores
        vm = psutil.virtual_memory()
        ram_percent = round(float(vm.percent), 1)
        ram_used_str = format_size(int(vm.used))
        ram_total_str = format_size(int(vm.total))
        proc = psutil.Process(os.getpid())
        proc_mem_str = format_size(int(proc.memory_info().rss))
        proc_threads = int(proc.num_threads())
    except Exception:
        pass

    return {
        "time": now.strftime("%I:%M:%S %p"),
        "date": now.strftime("%a, %b %d, %Y"),
        "battery": bat,
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine() or "Unknown",
        "python": platform.python_version(),
        "cpu_percent": cpu_percent,
        "cpu_cores": cpu_cores,
        "ram_percent": ram_percent,
        "ram_used": ram_used_str,
        "ram_total": ram_total_str,
        "cache_size": format_size(get_dir_size_bytes(CACHE_DIR)),
        "cached_games": cached_games_count,
        "active_servers": active_servers_count,
        "proc_mem": proc_mem_str,
        "proc_threads": proc_threads,
        "pid": os.getpid(),
        "uptime": format_duration(launcher_uptime_sec),
        "total_playtime_label": format_duration(total_playtime_sec),
        "total_launches": int(total_launches),
    }


def _parse_lfs_pointer(data: bytes) -> tuple[str, int] | None:
    if not data or len(data) > 2048 or b"https://git-lfs.github.com/spec/v1" not in data:
        return None
    text = data.decode("utf-8", errors="ignore")
    oid_match = re.search(r"^oid sha256:([0-9a-f]{64})\s*$", text, re.MULTILINE)
    size_match = re.search(r"^size (\d+)\s*$", text, re.MULTILINE)
    if not oid_match or not size_match:
        return None
    return oid_match.group(1), int(size_match.group(1))


def _resolve_lfs_download_url(
    session: requests.Session, owner: str, repo: str, oid: str, size: int
) -> str:
    batch_url = f"https://github.com/{quote(owner)}/{quote(repo)}.git/info/lfs/objects/batch"
    payload = {
        "operation": "download",
        "transfers": ["basic"],
        "objects": [{"oid": oid, "size": size}],
    }
    resp = session.post(
        batch_url,
        json=payload,
        headers={
            "Accept": "application/vnd.git-lfs+json",
            "Content-Type": "application/vnd.git-lfs+json",
        },
        timeout=30,
    )
    resp.raise_for_status()
    objs = resp.json().get("objects") or []
    if not objs or "error" in objs[0]:
        raise RuntimeError(f"Git LFS error for {oid[:12]}")
    href = ((objs[0].get("actions") or {}).get("download") or {}).get("href")
    if not href:
        raise RuntimeError(f"Missing Git LFS download href for {oid[:12]}")
    return href


def build_boot_snippet(enabled: bool = True) -> str:
    if not enabled:
        return ""
    return """
<!-- CODEX-RETURNS GAME BOOT OVERLAY -->
<style id="codex-boot-style">
#codex-browser-boot {
    position: fixed; inset: 0; z-index: 2147483647;
    background: radial-gradient(circle at center, #1c0206 0%, #000000 78%);
    color: #f5f5f5; font-family: system-ui, -apple-system, sans-serif;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px;
    transition: opacity 0.45s ease;
}
#codex-browser-boot.fade-out { opacity: 0; pointer-events: none; }
.cx-sub { font-size: 12px; letter-spacing: 3px; text-transform: uppercase; color: #d4af37; }
.cx-logo { font-size: clamp(28px, 6vw, 56px); font-weight: 900; letter-spacing: 3px; color: #ff0022; }
</style>
<div id="codex-browser-boot">
    <div class="cx-sub">Ali's Productions Presents</div>
    <div class="cx-logo">CODEX-RETURNS</div>
</div>
<script id="codex-boot-script">
(function() {
    function done() {
        const el = document.getElementById("codex-browser-boot");
        const st = document.getElementById("codex-boot-style");
        const sc = document.getElementById("codex-boot-script");
        if (!el) return;
        el.classList.add("fade-out");
        setTimeout(() => { el.remove(); st && st.remove(); sc && sc.remove(); }, 480);
    }
    if (document.readyState === "complete") setTimeout(done, 700);
    else window.addEventListener("load", () => setTimeout(done, 700), { once: true });
})();
</script>
"""


class GameBootHTTPHandler(SimpleHTTPRequestHandler):
    boot_enabled = True

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        clean_path = "/index.html" if parsed.path in ("", "/") else parsed.path
        fs_path = Path(self.translate_path(clean_path)).resolve()
        root_dir = Path(self.directory).resolve()
        if not str(fs_path).startswith(str(root_dir)):
            self.send_error(403)
            return

        if fs_path.is_file() and fs_path.suffix.lower() in (".html", ".htm"):
            try:
                raw = fs_path.read_text(encoding="utf-8", errors="replace")
                snippet = build_boot_snippet(self.boot_enabled)
                if snippet and "codex-browser-boot" not in raw:
                    raw = (
                        re.sub(r"(<body[^>]*>)", r"\1" + snippet, raw, count=1, flags=re.IGNORECASE)
                        if "<body" in raw.lower()
                        else snippet + raw
                    )
                encoded = raw.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
                return
            except Exception:
                pass

        super().do_GET()


class QuietUIHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class LauncherAPI:
    def __init__(self):
        self._state_lock = threading.Lock()
        self._server_lock = threading.Lock()
        self._sync_lock = threading.Lock()
        self._state = self._load_state()
        self._apply_config_to_runtime(self._state["config"])

        self._window = None
        self._servers: dict[int, dict] = {}
        self._ui_server: ThreadingHTTPServer | None = None
        self._ui_port: int | None = None
        self._started_at = time.monotonic()
        self._last_asset_sync_at: float = 0.0

        # Active user session is strictly in-memory; never persisted to disk
        self._active_user: dict | None = None
        self._failed_attempts: dict[str, tuple[int, float]] = {}

        # Remote synced structures
        self._users: list[dict] = []
        self._quotes: list[tuple[str, str]] = list(DEFAULT_QUOTES)
        self._last_quote_idx: int | None = None
        self._maintenance: dict = {
            "enabled": False,
            "message": "",
            "eta": "",
            "allow_admin_bypass": True,
        }
        self._announcement: str = ""
        self._games_meta: dict[str, dict] = {}

    def _load_state(self) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        play_counts: dict[str, int] = {}
        playtime_sec: dict[str, float] = {}
        activity: list[dict] = []
        metrics = {
            "total_launches": 0,
            "total_downloaded_bytes": 0,
            "total_playtime_sec": 0.0,
        }

        if USER_STATE_PATH.exists():
            try:
                raw = json.loads(USER_STATE_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    if isinstance(raw.get("config"), dict):
                        cfg.update(raw["config"])
                    if isinstance(raw.get("play_counts"), dict):
                        play_counts = {str(k): int(v) for k, v in raw["play_counts"].items()}
                    if isinstance(raw.get("playtime_sec"), dict):
                        playtime_sec = {str(k): float(v) for k, v in raw["playtime_sec"].items()}
                    if isinstance(raw.get("activity"), list):
                        activity = raw["activity"][-120:]
                    if isinstance(raw.get("metrics"), dict):
                        metrics.update(raw["metrics"])
            except Exception:
                pass

        return {
            "config": cfg,
            "play_counts": play_counts,
            "playtime_sec": playtime_sec,
            "activity": activity,
            "metrics": metrics,
        }

    def _save_state(self):
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            USER_STATE_PATH.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _apply_config_to_runtime(self, cfg: dict):
        self.assets_owner, self.assets_repo = parse_github_repo(
            cfg.get("assets_repo_url") or ASSETS_REPO_URL
        )
        self.assets_branch = (cfg.get("assets_branch") or ASSETS_BRANCH).strip() or "main"
        self.games_owner, self.games_repo = parse_github_repo(
            cfg.get("games_repo_url") or GAMES_REPO_URL
        )
        self.games_branch = (cfg.get("games_branch") or GAMES_BRANCH).strip() or "main"
        self.games_folder = (cfg.get("games_folder") or GAMES_FOLDER).strip().strip("/") or "files"
        self.max_workers = max(1, min(64, int(cfg.get("max_workers") or MAX_WORKERS)))
        self.session = build_session(self.max_workers)
        GameBootHTTPHandler.boot_enabled = bool(cfg.get("show_boot_overlay", True))

    def set_window(self, window):
        self._window = window

    def start_ui_server(self) -> int:
        ASSETS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        index_path = ASSETS_CACHE_DIR / "ui" / "index.html"
        if not index_path.is_file():
            index_path.parent.mkdir(parents=True, exist_ok=True)
            index_path.write_text(FALLBACK_UI_HTML, encoding="utf-8")

        handler = partial(QuietUIHandler, directory=str(ASSETS_CACHE_DIR))
        port, _ = find_free_port(None)
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self._ui_server = server
        self._ui_port = port
        return port

    def _emit_progress(self, payload: dict):
        if not self._window:
            return
        try:
            self._window.evaluate_js(
                f"window.updateLaunchProgress && window.updateLaunchProgress({json.dumps(payload)});"
            )
        except Exception:
            pass

    def _raw_asset_url(self, rel_path: str) -> str:
        clean = rel_path.lstrip("/")
        encoded = "/".join(quote(part) for part in clean.split("/"))
        return (
            f"https://raw.githubusercontent.com/{quote(self.assets_owner)}/{quote(self.assets_repo)}"
            f"/{quote(self.assets_branch)}/{encoded}"
        )

    def _fetch_bytes(self, url: str, timeout: int = 25) -> bytes:
        resp = self.session.get(url, timeout=timeout)
        resp.raise_for_status()
        return resp.content

    def _fetch_assets_tree_files(self) -> dict[str, str]:
        """Scan all files in the assets repository and return {rel_path: blob_sha}."""
        url = (
            f"https://api.github.com/repos/{quote(self.assets_owner)}/{quote(self.assets_repo)}"
            f"/git/trees/{quote(self.assets_branch)}?recursive=1"
        )
        resp = self.session.get(url, timeout=25)
        if resp.status_code == 403:
            raise RuntimeError("GitHub API rate limit reached.")
        resp.raise_for_status()
        data = resp.json()
        if data.get("truncated"):
            raise RuntimeError("Assets repository tree exceeded GitHub API limit.")

        found: dict[str, str] = {}
        for item in data.get("tree", []):
            if item.get("type") != "blob":
                continue
            raw_path = str(item.get("path") or "").strip("/")
            if not raw_path or ".." in Path(raw_path).parts:
                continue
            found[raw_path] = str(item.get("sha") or "")
        return found

    def sync_assets(self, force: bool = False) -> dict:
        """
        Rescan the assets repo tree on sync, download only changed/new files,
        enforce a small minimum pause between rapid rescans, and fall back smoothly to cache.
        """
        with self._sync_lock:
            ASSETS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            sha_record_path = ASSETS_CACHE_DIR / ".codex_assets_shas.json"
            cached_shas: dict[str, str] = {}
            if sha_record_path.is_file():
                try:
                    loaded = json.loads(sha_record_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        cached_shas = {str(k): str(v) for k, v in loaded.items()}
                except Exception:
                    cached_shas = {}

            now = time.monotonic()
            elapsed_since_sync = now - self._last_asset_sync_at
            if self._last_asset_sync_at > 0 and elapsed_since_sync < MIN_SYNC_INTERVAL_SEC:
                wait_left = round(MIN_SYNC_INTERVAL_SEC - elapsed_since_sync, 1)
                self._load_synced_data()
                return {
                    "ok": True,
                    "synced": 0,
                    "used_cache": True,
                    "message": f"Using cached assets (next rescan in {wait_left}s).",
                }

            synced_count = 0
            used_cache = False
            msg = "Assets scanned."

            try:
                remote_tree = self._fetch_assets_tree_files()
                self._last_asset_sync_at = time.monotonic()

                to_download: list[tuple[str, str]] = []
                for rel_path, remote_sha in sorted(remote_tree.items()):
                    dest = ASSETS_CACHE_DIR / rel_path
                    if (
                        force
                        or not dest.is_file()
                        or not remote_sha
                        or cached_shas.get(rel_path) != remote_sha
                    ):
                        to_download.append((rel_path, remote_sha))

                for existing in list(ASSETS_CACHE_DIR.rglob("*")):
                    if existing.is_file() and existing.name != ".codex_assets_shas.json":
                        rel = existing.relative_to(ASSETS_CACHE_DIR).as_posix()
                        if rel not in remote_tree:
                            existing.unlink(missing_ok=True)
                            cached_shas.pop(rel, None)

                def _dl_asset(item: tuple[str, str]) -> tuple[str, str]:
                    rel_p, r_sha = item
                    data = self._fetch_bytes(self._raw_asset_url(rel_p), timeout=30)
                    out = (ASSETS_CACHE_DIR / rel_p).resolve()
                    if not str(out).startswith(str(ASSETS_CACHE_DIR.resolve())):
                        raise RuntimeError(f"Unsafe asset path blocked: {rel_p}")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(data)
                    return rel_p, r_sha

                if to_download:
                    with ThreadPoolExecutor(
                        max_workers=min(self.max_workers, len(to_download))
                    ) as pool:
                        futs = [pool.submit(_dl_asset, pair) for pair in to_download]
                        for fut in as_completed(futs):
                            rel_done, sha_done = fut.result()
                            if sha_done:
                                cached_shas[rel_done] = sha_done
                            synced_count += 1

                sha_record_path.write_text(json.dumps(cached_shas, indent=2), encoding="utf-8")
                msg = (
                    f"Scanned {len(remote_tree)} asset(s) — updated {synced_count}."
                    if synced_count
                    else f"Scanned {len(remote_tree)} asset(s) — all up to date."
                )
            except Exception as e:
                self._last_asset_sync_at = time.monotonic()
                used_cache = True
                msg = f"Using cached assets ({e})"

            ui_index = ASSETS_CACHE_DIR / "ui" / "index.html"
            if not ui_index.is_file():
                ui_index.parent.mkdir(parents=True, exist_ok=True)
                ui_index.write_text(FALLBACK_UI_HTML, encoding="utf-8")

            self._load_synced_data()
            return {"ok": True, "synced": synced_count, "used_cache": used_cache, "message": msg}

    def _load_synced_data(self):
        users_b64_path = ASSETS_CACHE_DIR / "users.b64"
        loaded_users: list[dict] = []
        if users_b64_path.is_file():
            try:
                raw_b64 = re.sub(r"\s+", "", users_b64_path.read_text(encoding="utf-8").strip())
                decoded_json = base64.b64decode(raw_b64).decode("utf-8")
                parsed = json.loads(decoded_json)
                if isinstance(parsed, list):
                    loaded_users = [u for u in parsed if isinstance(u, dict) and u.get("name")]
            except Exception:
                loaded_users = []
        self._users = loaded_users

        maint = {"enabled": False, "message": "", "eta": "", "allow_admin_bypass": True}
        announcement = ""
        status_path = ASSETS_CACHE_DIR / "status.json"
        if status_path.is_file():
            try:
                st = json.loads(status_path.read_text(encoding="utf-8"))
                if isinstance(st, dict):
                    if isinstance(st.get("maintenance"), dict):
                        maint.update(st["maintenance"])
                    announcement = str(st.get("announcement") or "").strip()
            except Exception:
                pass
        self._maintenance = maint
        self._announcement = announcement

        quotes = list(DEFAULT_QUOTES)
        cfg_path = ASSETS_CACHE_DIR / "config.json"
        if cfg_path.is_file():
            try:
                remote_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(remote_cfg, dict) and isinstance(remote_cfg.get("quotes"), list):
                    parsed_q = []
                    for item in remote_cfg["quotes"]:
                        if isinstance(item, dict) and item.get("text"):
                            parsed_q.append((str(item["text"]), str(item.get("author") or "CODEX")))
                        elif isinstance(item, (list, tuple)) and len(item) >= 2:
                            parsed_q.append((str(item[0]), str(item[1])))
                    if parsed_q:
                        quotes = parsed_q
            except Exception:
                pass
        self._quotes = quotes

        meta_map: dict[str, dict] = {}
        meta_path = ASSETS_CACHE_DIR / "games_meta.json"
        if meta_path.is_file():
            try:
                gm = json.loads(meta_path.read_text(encoding="utf-8"))
                if isinstance(gm, dict):
                    meta_map = {str(k): v for k, v in gm.items() if isinstance(v, dict)}
            except Exception:
                pass
        self._games_meta = meta_map

    def pick_next_quote(self) -> dict:
        pool = self._quotes or DEFAULT_QUOTES
        idxs = list(range(len(pool)))
        if len(idxs) > 1 and self._last_quote_idx in idxs:
            idxs.remove(self._last_quote_idx)
        chosen = random.choice(idxs)
        self._last_quote_idx = chosen
        text, author = pool[chosen]
        return {"lines": text.splitlines() or [text], "author": author}

    def cycle_quote(self) -> dict:
        return self.pick_next_quote()

    def bootstrap_client(self) -> dict:
        sync_res = self.sync_assets(force=False)
        with self._state_lock:
            cfg = dict(self._state["config"])
        return {
            "ok": True,
            "config": cfg,
            "quote": self.pick_next_quote(),
            "announcement": self._announcement,
            "servers": self._serialize_servers(),
            "sync_message": sync_res.get("message", ""),
        }

    def _find_user_record(self, name: str) -> dict | None:
        target = (name or "").strip().casefold()
        if not target:
            return None
        for u in self._users:
            if str(u.get("name", "")).strip().casefold() == target:
                return u
        return None

    def check_user_name(self, name: str) -> dict:
        clean_name = (name or "").strip()
        if not clean_name:
            return {"ok": False, "error": "Please enter your name."}
        rec = self._find_user_record(clean_name)
        if not rec:
            return {"ok": False, "error": f'"{clean_name}" is not a registered user.'}
        if bool(rec.get("disabled", False)):
            return {"ok": False, "error": "This account is currently disabled."}
        return {"ok": True, "name": str(rec.get("name")).strip()}

    def verify_login(self, name: str, password: str) -> dict:
        clean_name = (name or "").strip()
        key = clean_name.casefold()
        now = time.monotonic()

        attempts, locked_until = self._failed_attempts.get(key, (0, 0.0))
        if now < locked_until:
            wait_sec = int(locked_until - now) + 1
            return {"ok": False, "error": f"Too many failed attempts. Try again in {wait_sec}s."}

        rec = self._find_user_record(clean_name)
        if not rec:
            return {"ok": False, "error": "User not found."}
        if bool(rec.get("disabled", False)):
            return {"ok": False, "error": "This account is disabled."}

        iterations = int(rec.get("iterations", 200_000))
        ok = verify_salted_password(
            password=password or "",
            salt_b64=str(rec.get("salt") or ""),
            expected_hash_hex=str(rec.get("password_hash") or ""),
            iterations=iterations,
        )
        if not ok:
            attempts += 1
            cooldown = min(60.0, 2.0 ** min(attempts, 5)) if attempts >= 3 else 0.0
            self._failed_attempts[key] = (attempts, now + cooldown)
            extra = f" (cooldown {int(cooldown)}s)" if cooldown > 0 else ""
            return {"ok": False, "error": f"Incorrect password.{extra}"}

        self._failed_attempts.pop(key, None)
        user_session = {
            "name": str(rec.get("name")).strip(),
            "role": str(rec.get("role") or "member").strip().lower(),
            "badge": str(rec.get("badge") or "").strip(),
        }
        self._active_user = user_session
        return {"ok": True, "user": user_session, "maintenance": dict(self._maintenance)}

    def logout(self) -> dict:
        self._active_user = None
        return {"ok": True}

    def _require_auth(self) -> tuple[bool, dict]:
        if not self._active_user:
            return False, {"ok": False, "error": "Authentication required."}
        return True, {}

    def _serialize_servers(self) -> list[dict]:
        with self._server_lock:
            now = time.monotonic()
            return [
                {
                    "port": port,
                    "number": info["number"],
                    "name": info["name"],
                    "url": info["url"],
                    "elapsed_label": format_duration(now - info["started_at"]),
                }
                for port, info in sorted(self._servers.items())
            ]

    def _fetch_repo_games_tree(self) -> dict[str, list[dict]]:
        url = (
            f"https://api.github.com/repos/{quote(self.games_owner)}/{quote(self.games_repo)}"
            f"/git/trees/{quote(self.games_branch)}?recursive=1"
        )
        resp = self.session.get(url, timeout=30)
        if resp.status_code == 403:
            raise RuntimeError("GitHub API rate limit reached.")
        resp.raise_for_status()
        data = resp.json()
        if data.get("truncated"):
            raise RuntimeError("Repository tree truncated by GitHub API.")

        prefix = self.games_folder + "/"
        grouped: dict[str, list[dict]] = {}
        for item in data.get("tree", []):
            if item.get("type") != "blob":
                continue
            path = item.get("path", "")
            if not path.startswith(prefix):
                continue
            rel = path[len(prefix) :]
            if "/" not in rel:
                continue
            game_name, sub_path = rel.split("/", 1)
            if not game_name or not sub_path:
                continue
            grouped.setdefault(game_name, []).append(
                {
                    "path": sub_path,
                    "sha": item.get("sha", ""),
                    "size": int(item.get("size") or 0),
                }
            )

        for name in grouped:
            grouped[name].sort(key=lambda x: x["path"])
        return grouped

    def _load_index_cache(self) -> list[dict]:
        if INDEX_CACHE_PATH.exists():
            try:
                raw = json.loads(INDEX_CACHE_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    return raw
            except Exception:
                pass
        return []

    def _save_index_cache(self, games: list[dict]):
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            INDEX_CACHE_PATH.write_text(json.dumps(games, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _enrich_games(self, games: list[dict]) -> list[dict]:
        with self._state_lock:
            counts = dict(self._state["play_counts"])
            times = dict(self._state["playtime_sec"])
        enriched = []
        for g in games:
            num = int(g["number"])
            name = str(g["name"])
            meta = self._games_meta.get(name, {})
            plays = int(counts.get(str(num), 0))
            p_sec = float(times.get(str(num), 0.0))
            enriched.append(
                {
                    **g,
                    "title": meta.get("title") or name,
                    "tags": meta.get("tags") if isinstance(meta.get("tags"), list) else [],
                    "window": meta.get("window") if isinstance(meta.get("window"), dict) else {},
                    "cached": (GAMES_CACHE_DIR / name / "index.html").is_file(),
                    "plays": plays,
                    "playtime_sec": p_sec,
                    "playtime_label": format_duration(p_sec),
                }
            )
        return enriched

    def get_games_list(self, force_refresh: bool = False) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err

        cached = self._load_index_cache()
        if cached and not force_refresh:
            return {
                "ok": True,
                "games": self._enrich_games(cached),
                "servers": self._serialize_servers(),
            }

        try:
            grouped = self._fetch_repo_games_tree()
            names = sorted(grouped.keys(), key=lambda s: s.lower())
            games = [
                {"number": idx, "name": name, "files": grouped[name]}
                for idx, name in enumerate(names, start=1)
            ]
            self._save_index_cache(games)
            return {
                "ok": True,
                "games": self._enrich_games(games),
                "servers": self._serialize_servers(),
            }
        except Exception as e:
            if cached:
                return {
                    "ok": True,
                    "games": self._enrich_games(cached),
                    "servers": self._serialize_servers(),
                    "warning": str(e),
                }
            return {"ok": False, "error": str(e), "servers": self._serialize_servers()}

    def _download_game_file(self, game_name: str, file_info: dict, dest_dir: Path) -> int:
        rel_file = file_info["path"]
        encoded_parts = "/".join(quote(part) for part in rel_file.split("/"))
        raw_url = (
            f"https://raw.githubusercontent.com/{quote(self.games_owner)}/{quote(self.games_repo)}"
            f"/{quote(self.games_branch)}/{quote(self.games_folder)}/{quote(game_name)}/{encoded_parts}"
        )
        content = self._fetch_bytes(raw_url, timeout=60)
        lfs_ptr = _parse_lfs_pointer(content)
        if lfs_ptr is not None:
            oid, size = lfs_ptr
            lfs_url = _resolve_lfs_download_url(
                self.session, self.games_owner, self.games_repo, oid, size
            )
            resp = self.session.get(lfs_url, stream=True, timeout=180)
            resp.raise_for_status()
            chunks = [c for c in resp.iter_content(chunk_size=65536) if c]
            content = b"".join(chunks)

        out_path = (dest_dir / rel_file).resolve()
        if not str(out_path).startswith(str(dest_dir.resolve())):
            raise RuntimeError(f"Unsafe path blocked: {rel_file}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content)
        return len(content)

    def _ensure_game_smart_cached(
        self, game_number: int, game_name: str, files: list[dict], force_redownload: bool
    ) -> tuple[Path, str]:
        dest_dir = GAMES_CACHE_DIR / game_name
        manifest_file = dest_dir / ".codex_manifest.json"
        index_file = dest_dir / "index.html"

        desired_shas = {f["path"]: f.get("sha", "") for f in files if f.get("path")}
        cached_shas: dict[str, str] = {}
        if manifest_file.is_file():
            try:
                cached_shas = json.loads(manifest_file.read_text(encoding="utf-8"))
            except Exception:
                cached_shas = {}

        if force_redownload:
            shutil.rmtree(dest_dir, ignore_errors=True)
            cached_shas = {}

        dest_dir.mkdir(parents=True, exist_ok=True)

        changed_files: list[dict] = []
        for f in files:
            p = f["path"]
            target = dest_dir / p
            expected_sha = f.get("sha", "")
            if not target.is_file() or not expected_sha or cached_shas.get(p) != expected_sha:
                changed_files.append(f)

        if desired_shas:
            for existing in list(dest_dir.rglob("*")):
                if existing.is_file() and existing.name != ".codex_manifest.json":
                    rel = existing.relative_to(dest_dir).as_posix()
                    if rel not in desired_shas:
                        existing.unlink(missing_ok=True)

        if not changed_files and index_file.is_file():
            self._emit_progress(
                {
                    "game_number": game_number,
                    "game_name": game_name,
                    "stage": "Verified local cache (up to date)",
                    "current_file": "index.html",
                    "percent": 85.0,
                }
            )
            return dest_dir, "Local Cache"

        total = len(changed_files)
        done = 0
        downloaded_bytes = 0
        start_t = time.monotonic()

        with ThreadPoolExecutor(max_workers=min(self.max_workers, max(1, total))) as pool:
            futs = {
                pool.submit(self._download_game_file, game_name, f, dest_dir): f
                for f in changed_files
            }
            for fut in as_completed(futs):
                f_info = futs[fut]
                nbytes = fut.result()
                done += 1
                downloaded_bytes += nbytes
                cached_shas[f_info["path"]] = f_info.get("sha", "")
                bps = downloaded_bytes / max(0.05, time.monotonic() - start_t)
                pct = 10.0 + (done / max(1, total)) * 75.0
                self._emit_progress(
                    {
                        "game_number": game_number,
                        "game_name": game_name,
                        "stage": f"Syncing game files ({format_speed(bps)})",
                        "current_file": f_info["path"],
                        "percent": round(pct, 1),
                    }
                )

        manifest_file.write_text(json.dumps(cached_shas, indent=2), encoding="utf-8")
        if not index_file.is_file():
            raise RuntimeError(f"'{game_name}' has no index.html.")

        with self._state_lock:
            self._state["metrics"]["total_downloaded_bytes"] = (
                int(self._state["metrics"].get("total_downloaded_bytes", 0)) + downloaded_bytes
            )
            self._save_state()

        return dest_dir, "GitHub Stream"

    def _record_playtime(self, game_number: int, elapsed_sec: float):
        sec = max(0.0, float(elapsed_sec or 0.0))
        if sec <= 0:
            return
        with self._state_lock:
            k = str(game_number)
            self._state["playtime_sec"][k] = float(self._state["playtime_sec"].get(k, 0.0)) + sec
            self._state["metrics"]["total_playtime_sec"] = (
                float(self._state["metrics"].get("total_playtime_sec", 0.0)) + sec
            )
            for entry in reversed(self._state["activity"]):
                if int(entry.get("number", -1)) == int(game_number):
                    prev = float(entry.get("duration_sec", 0.0)) + sec
                    entry["duration_sec"] = round(prev, 1)
                    entry["duration_label"] = format_duration(prev)
                    break
            self._save_state()

    def _start_game_server(self, game_number: int, game_name: str, game_dir: Path) -> tuple[int, str]:
        with self._server_lock:
            for port, info in self._servers.items():
                if info["number"] == game_number:
                    return port, info["url"]

        preferred = BASE_PORT + game_number
        port, _ = find_free_port(preferred)
        handler = partial(GameBootHTTPHandler, directory=str(game_dir))
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{port}/index.html"

        with self._server_lock:
            self._servers[port] = {
                "number": game_number,
                "name": game_name,
                "url": url,
                "server": server,
                "started_at": time.monotonic(),
            }
        return port, url

    def _stop_server_internal(self, port: int):
        with self._server_lock:
            info = self._servers.pop(port, None)
        if not info:
            return
        elapsed = time.monotonic() - float(info.get("started_at", time.monotonic()))
        self._record_playtime(int(info["number"]), elapsed)
        try:
            info["server"].shutdown()
            info["server"].server_close()
        except Exception:
            pass

    def stop_server(self, port: int) -> dict:
        self._stop_server_internal(int(port))
        return {"ok": True, "servers": self._serialize_servers()}

    def stop_all_servers(self) -> dict:
        with self._server_lock:
            ports = list(self._servers.keys())
        for p in ports:
            self._stop_server_internal(p)
        return {"ok": True, "servers": []}

    def open_game_window(self, url: str, name: str, number: int, win_cfg: dict | None = None):
        w = int((win_cfg or {}).get("width") or 1200)
        h = int((win_cfg or {}).get("height") or 800)
        resizable = bool((win_cfg or {}).get("resizable", True))

        def _spawn():
            try:
                webview.create_window(
                    title=f"#{number} — {name} | CODEX-RETURNS",
                    url=url,
                    width=w,
                    height=h,
                    resizable=resizable,
                )
            except Exception:
                pass

        threading.Thread(target=_spawn, daemon=True).start()

    def launch_game_by_number(self, game_number: int, force_redownload: bool = False) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err

        num = int(game_number)
        list_res = self.get_games_list(force_refresh=False)
        if not list_res.get("ok"):
            return {
                "ok": False,
                "error": list_res.get("error", "Could not load games."),
                "servers": self._serialize_servers(),
            }

        target = next((g for g in list_res["games"] if int(g["number"]) == num), None)
        if target is None:
            list_res = self.get_games_list(force_refresh=True)
            target = next((g for g in list_res.get("games", []) if int(g["number"]) == num), None)
        if target is None:
            return {
                "ok": False,
                "error": f"Game #{num} not found.",
                "servers": self._serialize_servers(),
            }

        game_name = target["name"]
        files = target.get("files") or [{"path": "index.html", "sha": ""}]
        game_dir, source = self._ensure_game_smart_cached(
            num, game_name, files, bool(force_redownload)
        )
        port, url = self._start_game_server(num, game_name, game_dir)
        self.open_game_window(url, game_name, num, target.get("window"))

        actor = (self._active_user or {}).get("name") or "User"
        with self._state_lock:
            k = str(num)
            self._state["play_counts"][k] = int(self._state["play_counts"].get(k, 0)) + 1
            self._state["metrics"]["total_launches"] = (
                int(self._state["metrics"].get("total_launches", 0)) + 1
            )
            self._state["activity"].append(
                {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %I:%M:%S %p"),
                    "user": actor,
                    "number": num,
                    "name": game_name,
                    "port": port,
                    "source": source,
                    "duration_sec": 0.0,
                    "duration_label": "0s",
                }
            )
            self._state["activity"] = self._state["activity"][-120:]
            self._save_state()

        self._emit_progress(
            {"game_number": num, "game_name": game_name, "stage": "Running", "percent": 100.0}
        )
        return {
            "ok": True,
            "number": num,
            "name": game_name,
            "port": port,
            "url": url,
            "servers": self._serialize_servers(),
        }

    def get_library_details(self) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err
        items = []
        total_bytes = 0
        if GAMES_CACHE_DIR.exists():
            for folder in sorted(GAMES_CACHE_DIR.iterdir(), key=lambda p: p.name.lower()):
                if not folder.is_dir():
                    continue
                sz = get_dir_size_bytes(folder)
                total_bytes += sz
                cnt = sum(
                    1
                    for f in folder.rglob("*")
                    if f.is_file() and f.name != ".codex_manifest.json"
                )
                items.append(
                    {"name": folder.name, "size_label": format_size(sz), "file_count": cnt}
                )
        return {"ok": True, "items": items, "total_size_label": format_size(total_bytes)}

    def delete_game_cache(self, game_name: str) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err
        safe = Path(str(game_name or "")).name
        if safe:
            shutil.rmtree(GAMES_CACHE_DIR / safe, ignore_errors=True)
        return {"ok": True}

    def clear_all_game_cache(self) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err
        if GAMES_CACHE_DIR.exists():
            shutil.rmtree(GAMES_CACHE_DIR, ignore_errors=True)
            GAMES_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        return {"ok": True}

    def get_activity(self) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err
        with self._state_lock:
            items = list(reversed(self._state["activity"]))
        return {"ok": True, "items": items}

    def get_system_telemetry(self) -> dict:
        with self._server_lock:
            active_cnt = len(self._servers)
        with self._state_lock:
            total_pt = float(self._state["metrics"].get("total_playtime_sec", 0.0))
            total_launches = int(self._state["metrics"].get("total_launches", 0))
        cached_cnt = (
            sum(
                1
                for p in GAMES_CACHE_DIR.iterdir()
                if p.is_dir() and (p / "index.html").is_file()
            )
            if GAMES_CACHE_DIR.exists()
            else 0
        )
        return get_system_stats(
            active_cnt,
            cached_cnt,
            time.monotonic() - self._started_at,
            total_pt,
            total_launches,
        )

    def save_settings(self, new_cfg: dict) -> dict:
        if not isinstance(new_cfg, dict):
            return {"ok": False, "error": "Invalid settings."}
        try:
            with self._state_lock:
                merged = dict(self._state["config"])
                for k in (
                    "assets_repo_url",
                    "assets_branch",
                    "games_repo_url",
                    "games_branch",
                    "games_folder",
                ):
                    if k in new_cfg and str(new_cfg[k]).strip():
                        merged[k] = str(new_cfg[k]).strip()
                if "max_workers" in new_cfg:
                    merged["max_workers"] = max(1, min(64, int(new_cfg["max_workers"])))
                if "show_boot_overlay" in new_cfg:
                    merged["show_boot_overlay"] = bool(new_cfg["show_boot_overlay"])
                self._apply_config_to_runtime(merged)
                self._state["config"] = merged
                self._save_state()
            return {"ok": True, "config": merged}
        except Exception as e:
            return {"ok": False, "error": str(e)}


def main():
    hide_console_window()
    api = LauncherAPI()
    ui_port = api.start_ui_server()
    ui_url = f"http://127.0.0.1:{ui_port}/ui/index.html"

    window = webview.create_window(
        title=WINDOW_TITLE,
        url=ui_url,
        js_api=api,
        width=1360,
        height=860,
        min_size=(900, 600),
        resizable=True,
    )
    api.set_window(window)
    window.events.shown += lambda: maximize_app_window(window)

    try:
        webview.start(debug=False)
    finally:
        api.stop_all_servers()
        if api._ui_server:
            try:
                api._ui_server.shutdown()
                api._ui_server.server_close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
