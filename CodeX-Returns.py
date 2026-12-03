import base64
import ctypes
import hashlib
import hmac
import importlib
import json
import os
import platform
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse

# ==============================================================================
# 1. BOOTSTRAP CONFIGURATION & DEPENDENCY AUTO-INSTALL
# ==============================================================================
ASSETS_REPO_URL = "https://github.com/Returns-CodeX/assets"
ASSETS_BRANCH = "main"
MAIN_SCRIPT_REPO_PATH = "main.py"

GAMES_REPO_URL = "https://github.com/Returns-CodeX/CodeX-files"
GAMES_BRANCH = "files"
GAMES_FOLDER = "files"

BASE_PORT = 8000
MAX_WORKERS = 24
MIN_SYNC_INTERVAL_SEC = 15.0
DEFAULT_MESSAGE_POLL_SEC = 60.0
WINDOW_TITLE = "Ali's Productions Presents CODEX-RETURNS"

REQUIRED_PACKAGES = [
    ("requests", "requests"),
    ("webview", "pywebview"),
    ("psutil", "psutil"),
]

DEFAULT_QUOTES = [
    ("It is fine to get hurt\nwounds always heal\nanyways, chicks dig scars.", "ALI"),
    ("I don't hold grudges,\nI just remember\nwho was there.", "ALI"),
    ("I don't need\na comeback,\nI never left and never will.", "ALI"),
    ("Scars are just,\nproof I showed up\nand survived.", "ALI"),
]

DEFAULT_CONFIG = {
    "assets_repo_url": ASSETS_REPO_URL,
    "assets_branch": ASSETS_BRANCH,
    "games_repo_url": GAMES_REPO_URL,
    "games_branch": GAMES_BRANCH,
    "games_folder": GAMES_FOLDER,
    "max_workers": MAX_WORKERS,
    "show_boot_overlay": True,
    "bg_interaction_mode": "repel",
    "bg_density": 115,
    "message_poll_interval_sec": DEFAULT_MESSAGE_POLL_SEC,
}

BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / ".cache"
ASSETS_CACHE_DIR = CACHE_DIR / "assets"
GAMES_CACHE_DIR = CACHE_DIR / "games"
SAVES_CACHE_DIR = CACHE_DIR / "saves"
INDEX_CACHE_PATH = CACHE_DIR / "games_index.json"
USER_STATE_PATH = CACHE_DIR / "launcher_state.json"

MINECRAFT_GAME_NUMBER = 9999
MINECRAFT_GAME_NAME = "Minecraft"


def _ensure_packages() -> list[str]:
    installed_now: list[str] = []
    for mod_name, pip_name in REQUIRED_PACKAGES:
        try:
            importlib.import_module(mod_name)
        except Exception:
            try:
                subprocess.check_call(
                    [sys.executable, "-m", "pip", "install", "--quiet", pip_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                importlib.invalidate_caches()
                importlib.import_module(mod_name)
                installed_now.append(pip_name)
            except Exception:
                pass
    return installed_now


INSTALLED_BOOT_PACKAGES = _ensure_packages()

import requests  # noqa: E402
import webview  # noqa: E402


FULL_UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Ali's Productions Presents CODEX-RETURNS</title>
<link rel="stylesheet" href="styles.css" />
</head>
<body>
<canvas id="bg-canvas"></canvas>
<div class="ambient-glow"></div>

<div id="boot-splash" class="boot-splash" title="Click to skip boot sequence">
  <div class="console-window">
    <div class="console-header">
      <div class="console-dots">
        <span class="dot red"></span>
        <span class="dot gold"></span>
        <span class="dot green"></span>
      </div>
      <span class="console-title">CODEX-RETURNS // BOOT KERNEL</span>
      <span class="console-hint">CLICK TO SKIP</span>
    </div>
    <div class="console-body" id="console-lines"></div>
    <div class="console-footer">
      <div class="green-bar-track">
        <div class="green-bar-fill" id="boot-bar-fill" style="width: 0%;"></div>
      </div>
      <div class="console-status-row">
        <span id="boot-status-text">Initializing runtime...</span>
        <span id="boot-pct-text">0%</span>
      </div>
    </div>
  </div>
</div>

<div id="welcome-overlay" class="welcome-overlay hidden" aria-live="polite">
  <div class="welcome-stage">
    <div class="welcome-kicker">IDENTITY VERIFIED</div>
    <div class="welcome-headline" id="welcome-overlay-text">Welcome!</div>
    <div class="welcome-sub">Preparing session...</div>
    <div class="welcome-bar-track">
      <div class="welcome-bar-fill" id="welcome-bar-fill"></div>
    </div>
  </div>
</div>

<div id="view-login" class="center-screen view-stage hidden">
  <div class="auth-card">
    <div class="auth-top">
      <span class="status-pill"><span class="pulse-dot"></span>SYS.AUTH // LOCKED</span>
      <span class="muted-tag">CODEX-RETURNS</span>
    </div>
    <div class="presenter">Ali's Productions Presents</div>
    <h1 class="brand-hero">CODEX-RETURNS</h1>
    <p class="auth-sub" id="login-sync-status">Checking repository updates...</p>

    <div id="step-name" class="step-pane active-step">
      <label class="field-label" for="input-name">Registered Name</label>
      <input class="field-input" id="input-name" type="text" autocomplete="off" placeholder="Enter your registered name" />
      <button type="button" class="btn-primary" id="btn-next-name">CONTINUE</button>
    </div>

    <div id="step-password" class="step-pane hidden">
      <div class="hello-banner" id="hello-greeting">Welcome!</div>
      <label class="field-label" for="input-password">Password</label>
      <input class="field-input" id="input-password" type="password" placeholder="Enter password" />
      <button type="button" class="btn-primary" id="btn-login">SIGN IN</button>
      <button type="button" class="btn-secondary" id="btn-back-name">CHANGE NAME</button>
    </div>

    <div class="auth-error" id="login-error"></div>
  </div>
</div>

<div id="view-maintenance" class="center-screen view-stage hidden">
  <div class="auth-card">
    <div class="auth-top">
      <span class="status-pill warn"><span class="pulse-dot gold"></span>SYS.STATUS // HOLD</span>
      <span class="muted-tag">MAINTENANCE</span>
    </div>
    <div class="presenter">System Notice</div>
    <h1 class="brand-hero">MAINTENANCE</h1>
    <p class="auth-sub" id="maint-message"></p>
    <p class="maint-eta" id="maint-eta"></p>
    <button type="button" class="btn-primary hidden" id="btn-bypass-maint">BYPASS AS ADMIN</button>
    <button type="button" class="btn-secondary" id="btn-maint-logout">SIGN OUT</button>
  </div>
</div>

<div id="view-app" class="app-shell view-stage hidden">
  <header class="top-nav">
    <div class="brand-block">
      <span class="brand-presenter">Ali's Productions Presents</span>
      <span class="brand-title">CODEX-RETURNS</span>
    </div>

    <nav class="nav-tabs" aria-label="Workspace Tabs">
      <button type="button" class="nav-tab active" data-tab="home">Home</button>
      <button type="button" class="nav-tab" data-tab="games">Games</button>
      <button type="button" class="nav-tab" data-tab="library">Library</button>
      <button type="button" class="nav-tab" data-tab="activity">Activity</button>
      <button type="button" class="nav-tab" data-tab="stats">Stats</button>
      <button type="button" class="nav-tab" data-tab="settings">Settings</button>
      <button type="button" class="nav-tab admin-only hidden" data-tab="admin">Admin</button>
    </nav>

    <div class="session-controls">
      <span class="user-chip" id="user-greeting">Welcome User!</span>
      <span class="role-badge" id="user-badge">MEMBER</span>
      <button type="button" class="btn-ghost" id="btn-logout">Sign Out</button>
    </div>
  </header>

  <main class="workspace">
    <section class="ports-strip">
      <div class="ports-title">
        <span class="live-dot"></span>
        <span>ACTIVE PORTS</span>
      </div>
      <div class="ports-list" id="ports-bar">
        <span class="muted">No active game servers.</span>
      </div>
      <button type="button" class="btn-ghost compact" id="btn-stop-all">Stop All</button>
    </section>

    <section id="tab-home" class="tab-view active">
      <div class="announcement-banner hidden" id="announcement-box"></div>
      <div class="quote-panel">
        <div class="quote-lines" id="quote-text"></div>
        <div class="quote-meta">
          <span class="quote-author" id="quote-author"></span>
          <button type="button" class="btn-ghost compact" id="btn-next-quote">Next Quote</button>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Featured <span>Picks</span></h2>
          <div class="btn-group">
            <button type="button" class="btn-ghost compact" id="btn-shuffle-featured">Shuffle</button>
            <button type="button" class="btn-primary compact" id="btn-go-games">Browse All</button>
          </div>
        </div>
        <div class="cards-grid" id="featured-grid"></div>
      </div>
    </section>

    <section id="tab-games" class="tab-view hidden">
      <div class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Game <span>Catalog</span></h2>
          <div class="btn-group">
            <button type="button" class="btn-ghost compact" id="btn-random-game">Random Pick</button>
            <button type="button" class="btn-ghost compact" id="btn-refresh-games">Sync Catalog</button>
          </div>
        </div>
        <div class="toolbar">
          <input class="field-input search-input" id="search-box" type="search" placeholder="Search by title, tag, or #number (press / to focus)..." />
          <select class="field-select" id="sort-select">
            <option value="number-asc">Sort: Catalog #</option>
            <option value="name-asc">Sort: Name (A-Z)</option>
            <option value="cached-first">Sort: Cached First</option>
            <option value="most-played">Sort: Most Played</option>
            <option value="most-time">Sort: Most Playtime</option>
          </select>
        </div>
        <div class="launch-telemetry" id="launch-telemetry">
          <div class="telemetry-top">
            <span class="telemetry-stage" id="launch-stage">Ready — select any game to verify cache or stream.</span>
            <span class="telemetry-metrics" id="launch-metrics">0%</span>
          </div>
          <div class="green-bar-track">
            <div class="green-bar-fill" id="launch-progress-fill" style="width: 0%;"></div>
          </div>
          <div class="telemetry-sub" id="launch-file-info">Idle · Local cache &amp; save snapshots ready</div>
        </div>
        <div class="cards-grid" id="games-grid"></div>
      </div>
    </section>

    <section id="tab-library" class="tab-view hidden">
      <div class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Offline <span>Library</span></h2>
          <div class="btn-group">
            <span class="meta-pill" id="lib-summary">0 CACHED | 0 B</span>
            <button type="button" class="btn-ghost compact" id="btn-clear-cache">Clear Cache</button>
          </div>
        </div>
        <p class="muted" style="margin-bottom:0.85rem;">Cached games can launch directly from local storage without internet access.</p>
        <div class="cards-grid" id="library-grid"></div>
      </div>
    </section>

    <section id="tab-activity" class="tab-view hidden">
      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Play <span>Activity</span></h2></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Time</th><th>User</th><th>Game</th><th>Port</th><th>Playtime</th><th>Source</th></tr></thead>
            <tbody id="activity-body"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section id="tab-stats" class="tab-view hidden">
      <div class="panel">
        <div class="panel-header">
          <h2 class="panel-title">System &amp; <span>Playtime Stats</span></h2>
          <button type="button" class="btn-ghost compact" id="btn-refresh-stats">Refresh</button>
        </div>
        <div class="stats-grid" id="stats-grid"></div>
      </div>
    </section>

    <section id="tab-settings" class="tab-view hidden">
      <div class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Launcher <span>Settings</span></h2>
          <button type="button" class="btn-primary compact" id="btn-save-cfg">Save Settings</button>
        </div>
        <div class="settings-grid">
          <div class="field-group">
            <label class="field-label" for="cfg-assets-repo">Assets Repo URL</label>
            <input class="field-input" id="cfg-assets-repo" type="text" />
          </div>
          <div class="field-group">
            <label class="field-label" for="cfg-games-repo">Games Repo URL</label>
            <input class="field-input" id="cfg-games-repo" type="text" />
          </div>
          <div class="field-group">
            <label class="field-label" for="cfg-workers">Download Workers (1-64)</label>
            <input class="field-input" id="cfg-workers" type="number" min="1" max="64" />
          </div>
          <div class="field-group">
            <label class="field-label" for="cfg-bg-mode">Background Pointer Mode</label>
            <select class="field-select" id="cfg-bg-mode">
              <option value="repel">Repel &amp; Deflect</option>
              <option value="attract">Swirl &amp; Orbit</option>
              <option value="pulse">Wave &amp; Ripple</option>
            </select>
          </div>
          <div class="field-group">
            <label class="field-label" for="cfg-bg-density">Particle Density (40-180)</label>
            <input class="field-input" id="cfg-bg-density" type="number" min="40" max="180" />
          </div>
          <div class="field-group">
            <label class="field-label">Game Boot Overlay</label>
            <label class="check-row">
              <input type="checkbox" id="cfg-boot-overlay" />
              <span>Show CODEX-RETURNS boot screen on launched games</span>
            </label>
          </div>
        </div>
      </div>
    </section>

    <section id="tab-admin" class="tab-view hidden">
      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Admin <span>Pop-Up Message Builder</span></h2></div>
        <div class="settings-grid">
          <div class="field-group">
            <label class="field-label" for="msg-target">Target User or ALL</label>
            <input class="field-input" id="msg-target" type="text" value="ALL" placeholder="ALL or exact username" />
          </div>
          <div class="field-group">
            <label class="field-label" for="msg-title">Pop-Up Title</label>
            <input class="field-input" id="msg-title" type="text" placeholder="Notice from Admin" />
          </div>
          <div class="field-group">
            <label class="field-label" for="msg-buttons">Button Labels (comma-separated)</label>
            <input class="field-input" id="msg-buttons" type="text" value="Sure" placeholder="e.g. Sure or Got it, Later" />
          </div>
        </div>
        <div class="field-group" style="margin-top:0.85rem;">
          <label class="field-label" for="msg-body">Message Body</label>
          <textarea class="field-input" id="msg-body" rows="3" placeholder="Type message to display on target user's screen..."></textarea>
        </div>
        <button type="button" class="btn-primary compact" id="btn-gen-msg" style="margin-top:0.85rem;">Next (Generate messages.json Entry)</button>
        <textarea class="field-input code-box" id="msg-output" rows="8" readonly style="margin-top:0.85rem;"></textarea>
      </div>

      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Admin <span>User Manager (Preserves Existing Users)</span></h2></div>
        <div class="settings-grid">
          <div class="field-group">
            <label class="field-label" for="adm-user-name">User Name</label>
            <input class="field-input" id="adm-user-name" type="text" placeholder="Username" />
          </div>
          <div class="field-group">
            <label class="field-label" for="adm-user-pw">Password (leave blank to keep existing)</label>
            <input class="field-input" id="adm-user-pw" type="password" placeholder="New or unchanged password" />
          </div>
          <div class="field-group">
            <label class="field-label" for="adm-user-role">Role</label>
            <select class="field-select" id="adm-user-role">
              <option value="member">member</option>
              <option value="admin">admin</option>
            </select>
          </div>
          <div class="field-group">
            <label class="field-label" for="adm-user-badge">Badge</label>
            <input class="field-input" id="adm-user-badge" type="text" placeholder="e.g. FOUNDER" />
          </div>
        </div>
        <div class="btn-group" style="margin-top:0.85rem;">
          <button type="button" class="btn-primary compact" id="btn-save-user">Save User &amp; Build users.b64</button>
          <button type="button" class="btn-ghost compact" id="btn-reload-users">Reload Users from Cache</button>
        </div>
        <div id="adm-users-list" class="muted" style="margin-top:0.85rem;"></div>
        <textarea class="field-input code-box" id="users-b64-output" rows="5" readonly style="margin-top:0.75rem;"></textarea>
      </div>
    </section>
  </main>
</div>

<div id="modal-backdrop" class="modal-backdrop hidden">
  <div class="modal-card">
    <div class="modal-kicker" id="modal-kicker">CODEX-RETURNS</div>
    <h3 class="modal-title" id="modal-title"></h3>
    <p class="modal-body" id="modal-body"></p>
    <pre class="modal-code hidden" id="modal-code"></pre>
    <div class="modal-actions" id="modal-actions"></div>
  </div>
</div>

<div class="toast" id="toast"></div>
<script src="app.js"></script>
</body>
</html>
"""

FULL_UI_CSS = """
:root {
  --bg: #000000;
  --surface: rgba(10, 10, 10, 0.88);
  --surface-elevated: rgba(14, 14, 14, 0.96);
  --border: rgba(255, 0, 34, 0.18);
  --primary: #ff0022;
  --primary-dark: #cc0019;
  --primary-light: #ff3355;
  --text: #f0f0f0;
  --muted: #888888;
}
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body { background: var(--bg); color: var(--text); font-family: system-ui, -apple-system, sans-serif; min-height: 100vh; overflow-x: hidden; }
h1, h2, h3, .brand-title, .brand-hero, .welcome-headline, button { font-family: system-ui, -apple-system, sans-serif; letter-spacing: 0.5px; }
.hidden { display: none !important; }
#bg-canvas { position: fixed; inset: 0; width: 100%; height: 100%; z-index: 0; pointer-events: none; opacity: 0.85; }
.ambient-glow {
  position: fixed; inset: 0; z-index: 1; pointer-events: none;
  background: radial-gradient(circle at 20% 15%, rgba(255, 0, 34, 0.16), transparent 45%),
              radial-gradient(circle at 82% 84%, rgba(204, 0, 25, 0.12), transparent 48%);
}
.boot-splash, .welcome-overlay, .modal-backdrop {
  position: fixed; inset: 0; z-index: 100; background: rgba(0, 0, 0, 0.92);
  backdrop-filter: blur(12px); display: flex; align-items: center; justify-content: center; padding: 1.5rem;
}
.welcome-overlay { z-index: 90; }
.modal-backdrop { z-index: 110; }
.boot-splash.fade-out { opacity: 0; pointer-events: none; transition: opacity 0.4s ease; }
.console-window, .auth-card, .modal-card {
  width: 100%; max-width: 640px; background: #070707; border: 1px solid rgba(255, 0, 34, 0.42);
  border-radius: 6px; overflow: hidden; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.9);
}
.auth-card, .modal-card { max-width: 480px; padding: 1.8rem; }
.console-header { background: #0d0d0d; border-bottom: 1px solid var(--border); padding: 0.65rem 1rem; display: flex; justify-content: space-between; font-size: 0.78rem; color: var(--muted); }
.console-dots { display: flex; gap: 0.35rem; }
.dot { width: 9px; height: 9px; border-radius: 50%; background: var(--primary); }
.console-body { padding: 1rem 1.2rem; min-height: 190px; font-family: Consolas, monospace; font-size: 0.84rem; display: flex; flex-direction: column; gap: 0.4rem; }
.console-line .ok { color: var(--primary-light); font-weight: 700; }
.console-footer { padding: 0.8rem 1.2rem; border-top: 1px solid var(--border); }
.console-status-row { margin-top: 0.4rem; display: flex; justify-content: space-between; font-size: 0.78rem; color: var(--muted); }
.welcome-stage { text-align: center; max-width: 480px; }
.welcome-headline { font-size: 2.3rem; margin: 0.4rem 0; }
.welcome-headline span { color: var(--primary); }
.welcome-bar-track, .green-bar-track { width: 100%; height: 8px; border-radius: 4px; background: rgba(255, 0, 34, 0.15); overflow: hidden; margin-top: 0.8rem; }
.welcome-bar-fill, .green-bar-fill { height: 100%; background: linear-gradient(90deg, var(--primary-dark), var(--primary), var(--primary-light)); transition: width 0.25s ease; }
.center-screen { position: relative; z-index: 10; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 1.5rem; }
.auth-top { display: flex; justify-content: space-between; font-size: 0.75rem; color: var(--muted); margin-bottom: 0.85rem; }
.status-pill { padding: 0.18rem 0.55rem; border-radius: 999px; background: rgba(255, 0, 34, 0.16); color: var(--primary-light); }
.presenter { font-size: 0.76rem; letter-spacing: 2px; text-transform: uppercase; color: var(--primary); font-weight: 700; }
.brand-hero { font-size: 1.9rem; margin: 0.25rem 0 0.5rem; }
.auth-sub, .muted { color: var(--muted); font-size: 0.9rem; }
.maint-eta { color: var(--primary-light); margin-top: 0.5rem; font-weight: 600; }
.hello-banner { margin-top: 0.9rem; padding: 0.6rem 0.85rem; border-radius: 4px; background: rgba(255, 0, 34, 0.14); color: var(--primary-light); font-weight: 700; }
.field-group { display: flex; flex-direction: column; gap: 0.35rem; }
.field-label { display: block; margin-top: 0.9rem; margin-bottom: 0.3rem; font-size: 0.78rem; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.field-group .field-label { margin-top: 0; }
.field-input, .field-select { width: 100%; padding: 0.62rem 0.8rem; border-radius: 4px; border: 1px solid #262626; background: #050505; color: var(--text); font-size: 0.96rem; }
.field-input:focus, .field-select:focus { outline: none; border-color: var(--primary); }
.code-box { font-family: Consolas, monospace; font-size: 0.82rem; }
button { cursor: pointer; border-radius: 4px; font-weight: 700; }
button:disabled { opacity: 0.45; cursor: not-allowed; }
.btn-primary { width: 100%; margin-top: 1rem; padding: 0.68rem 1rem; border: 1px solid rgba(255, 51, 85, 0.45); background: linear-gradient(135deg, var(--primary-dark), var(--primary)); color: #fff; }
.btn-secondary { width: 100%; margin-top: 0.5rem; padding: 0.58rem 0.9rem; border: 1px solid #262626; background: transparent; color: var(--muted); }
.btn-ghost { padding: 0.45rem 0.8rem; border: 1px solid #262626; background: rgba(255, 255, 255, 0.04); color: var(--text); font-size: 0.82rem; }
.compact { width: auto; margin-top: 0; padding: 0.42rem 0.8rem; font-size: 0.82rem; }
.auth-error { margin-top: 0.7rem; color: var(--primary-light); min-height: 1.2rem; font-weight: 600; }
.app-shell { position: relative; z-index: 5; min-height: 100vh; display: flex; flex-direction: column; }
.top-nav { position: sticky; top: 0; z-index: 30; background: rgba(0, 0, 0, 0.92); border-bottom: 1px solid var(--border); padding: 0.7rem 1.4rem; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.8rem; }
.brand-block { display: flex; flex-direction: column; }
.brand-presenter { font-size: 0.65rem; letter-spacing: 2px; text-transform: uppercase; color: var(--primary); font-weight: 700; }
.brand-title { font-size: 1.1rem; font-weight: 900; }
.nav-tabs { display: flex; flex-wrap: wrap; gap: 0.35rem; }
.nav-tab { padding: 0.42rem 0.82rem; border: 1px solid transparent; background: transparent; color: var(--muted); font-size: 0.84rem; }
.nav-tab.active { background: var(--primary); color: #000; }
.session-controls { display: flex; align-items: center; gap: 0.55rem; flex-wrap: wrap; }
.role-badge, .meta-pill { padding: 0.2rem 0.6rem; border-radius: 999px; background: rgba(255, 0, 34, 0.15); color: var(--primary-light); font-size: 0.74rem; font-weight: 700; }
.workspace { width: 100%; max-width: 1400px; margin: 0 auto; padding: 1.25rem 1.5rem 2.5rem; display: flex; flex-direction: column; gap: 1rem; }
.ports-strip, .panel, .quote-panel { background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 1.15rem 1.3rem; }
.ports-strip { display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; flex-wrap: wrap; padding: 0.65rem 1rem; }
.ports-title { display: flex; align-items: center; gap: 0.45rem; font-size: 0.78rem; font-weight: 700; color: var(--primary-light); }
.live-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--primary); }
.ports-list { display: flex; flex-wrap: wrap; gap: 0.5rem; flex: 1; }
.port-tag { padding: 0.2rem 0.6rem; border-radius: 4px; background: rgba(255, 0, 34, 0.14); font-size: 0.8rem; }
.announcement-banner { padding: 0.7rem 1rem; border-radius: 6px; background: rgba(255, 0, 34, 0.15); border: 1px solid rgba(255, 0, 34, 0.35); color: var(--primary-light); margin-bottom: 1rem; font-weight: 600; }
.quote-panel { text-align: center; margin-bottom: 1rem; }
.quote-lines { font-size: 1.15rem; white-space: pre-line; }
.quote-meta { margin-top: 0.7rem; display: flex; justify-content: center; gap: 0.8rem; align-items: center; }
.quote-author { color: var(--primary-light); font-weight: 700; font-size: 0.85rem; }
.panel-header { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.9rem; }
.panel-title span { color: var(--primary); }
.btn-group, .toolbar { display: flex; gap: 0.6rem; flex-wrap: wrap; align-items: center; margin-bottom: 0.8rem; }
.search-input { flex: 1; min-width: 220px; }
.field-select { width: auto; min-width: 180px; }
.launch-telemetry { background: #070707; border: 1px solid var(--border); border-radius: 6px; padding: 0.8rem 1rem; margin-bottom: 1rem; }
.telemetry-top, .telemetry-sub { display: flex; justify-content: space-between; gap: 0.75rem; font-size: 0.84rem; color: var(--muted); }
.telemetry-stage { color: var(--text); font-weight: 600; }
.cards-grid, .stats-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 0.95rem; }
.game-card, .stat-card { background: #080808; border: 1px solid var(--border); border-radius: 6px; padding: 1rem; display: flex; flex-direction: column; justify-content: space-between; gap: 0.7rem; }
.card-top { display: flex; justify-content: space-between; align-items: center; }
.game-num { color: var(--primary-light); font-weight: 700; font-size: 0.8rem; }
.cached-tag { font-size: 0.72rem; padding: 0.12rem 0.5rem; border-radius: 999px; background: rgba(255, 0, 34, 0.16); color: var(--primary-light); }
.game-title { font-weight: 700; font-size: 1rem; }
.card-actions { display: flex; gap: 0.45rem; flex-wrap: wrap; }
.tags-row { display: flex; flex-wrap: wrap; gap: 0.35rem; margin-top: 0.45rem; }
.tag-pill { font-size: 0.76rem; padding: 0.1rem 0.45rem; border-radius: 4px; background: rgba(255, 0, 34, 0.1); color: var(--muted); }
.stat-val { font-size: 1.35rem; font-weight: 900; color: var(--primary); }
.settings-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 0.9rem; }
.check-row { display: flex; align-items: center; gap: 0.5rem; padding-top: 0.4rem; }
.table-wrap { overflow-x: auto; }
.data-table { width: 100%; border-collapse: collapse; }
.data-table th, .data-table td { text-align: left; padding: 0.6rem; border-bottom: 1px solid var(--border); font-size: 0.9rem; }
.data-table th { color: var(--primary-light); font-size: 0.76rem; text-transform: uppercase; }
.modal-kicker { font-size: 0.72rem; letter-spacing: 2px; color: var(--primary-light); font-weight: 700; }
.modal-title { margin-top: 0.3rem; font-size: 1.25rem; }
.modal-body { margin-top: 0.6rem; color: var(--text); white-space: pre-line; line-height: 1.45; }
.modal-code { margin-top: 0.75rem; padding: 0.7rem; background: #040404; border: 1px solid var(--border); border-radius: 4px; font-family: Consolas, monospace; font-size: 0.8rem; white-space: pre-wrap; word-break: break-all; }
.modal-actions { margin-top: 1.1rem; display: flex; justify-content: flex-end; gap: 0.55rem; flex-wrap: wrap; }
.toast { position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); background: #101010; border: 1px solid rgba(255, 0, 34, 0.5); color: var(--text); padding: 0.6rem 1.1rem; border-radius: 6px; z-index: 120; opacity: 0; pointer-events: none; transition: opacity 0.2s ease; }
.toast.show { opacity: 1; }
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


def apply_windows_icon(icon_path: Path):
    if sys.platform != "win32" or not icon_path.is_file():
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, WINDOW_TITLE)
        if not hwnd:
            return
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        hicon = user32.LoadImageW(None, str(icon_path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE)
        if hicon:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon)
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon)
    except Exception:
        pass


def maximize_app_window(win, icon_path: Path | None = None):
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
        if icon_path:
            apply_windows_icon(icon_path)


def copy_to_clipboard(text: str) -> bool:
    val = str(text or "")
    if not val:
        return False
    if sys.platform == "win32":
        try:
            CF_UNICODETEXT = 13
            GMEM_MOVEABLE = 0x0002
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            if user32.OpenClipboard(None):
                try:
                    user32.EmptyClipboard()
                    data = (val + "\x00").encode("utf-16-le")
                    hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
                    if hmem:
                        ptr = kernel32.GlobalLock(hmem)
                        if ptr:
                            ctypes.memmove(ptr, data, len(data))
                            kernel32.GlobalUnlock(hmem)
                            user32.SetClipboardData(CF_UNICODETEXT, hmem)
                            return True
                finally:
                    user32.CloseClipboard()
        except Exception:
            pass
    try:
        import tkinter as tk

        r = tk.Tk()
        r.withdraw()
        r.clipboard_clear()
        r.clipboard_append(val)
        r.update()
        r.destroy()
        return True
    except Exception:
        return False


def create_salted_password_record(
    name: str,
    password: str,
    role: str = "member",
    badge: str = "",
    disabled: bool = False,
    iterations: int = 200_000,
) -> dict:
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("User name is required.")
    if not password:
        raise ValueError("Password is required.")
    clean_role = (role or "member").strip().lower()
    if clean_role not in ("member", "admin"):
        clean_role = "member"
    iters = max(50_000, int(iterations or 200_000))
    salt = os.urandom(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return {
        "name": clean_name,
        "salt": base64.b64encode(salt).decode("ascii"),
        "password_hash": derived.hex(),
        "iterations": iters,
        "role": clean_role,
        "badge": (badge or "").strip(),
        "disabled": bool(disabled),
    }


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
            "User-Agent": "CODEX-RETURNS-Launcher/2.0",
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
.cx-sub { font-size: 12px; letter-spacing: 3px; text-transform: uppercase; color: #ff3355; }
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
        self._last_msg_poll_at: float = 0.0
        self._msg_backoff_until: float = 0.0
        self._poll_thread_started = False

        # Session stays strictly in memory
        self._active_user: dict | None = None
        self._failed_attempts: dict[str, tuple[int, float]] = {}

        # Remote synced state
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
        self._remote_messages: list[dict] = []

    def _load_state(self) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        play_counts: dict[str, int] = {}
        playtime_sec: dict[str, float] = {}
        activity: list[dict] = []
        seen_message_ids: list[str] = []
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
                    if isinstance(raw.get("seen_message_ids"), list):
                        seen_message_ids = [str(x) for x in raw["seen_message_ids"]][-300:]
                    if isinstance(raw.get("metrics"), dict):
                        metrics.update(raw["metrics"])
            except Exception:
                pass

        return {
            "config": cfg,
            "play_counts": play_counts,
            "playtime_sec": playtime_sec,
            "activity": activity,
            "seen_message_ids": seen_message_ids,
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
        self.message_poll_interval = max(
            30.0, float(cfg.get("message_poll_interval_sec") or DEFAULT_MESSAGE_POLL_SEC)
        )
        self.session = build_session(self.max_workers)
        GameBootHTTPHandler.boot_enabled = bool(cfg.get("show_boot_overlay", True))

    def get_icon_path(self) -> Path | None:
        for candidate in (
            ASSETS_CACHE_DIR / "icon.ico",
            ASSETS_CACHE_DIR / "ui" / "icon.ico",
            BASE_DIR / "icon.ico",
        ):
            if candidate.is_file():
                return candidate
        return None

    def set_window(self, window):
        self._window = window
        icon_p = self.get_icon_path()
        if icon_p:
            apply_windows_icon(icon_p)

    def _ensure_ui_files(self):
        ASSETS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        ui_dir = ASSETS_CACHE_DIR / "ui"
        ui_dir.mkdir(parents=True, exist_ok=True)
        index_path = ui_dir / "index.html"
        css_path = ui_dir / "styles.css"
        if not index_path.is_file():
            index_path.write_text(FULL_UI_HTML, encoding="utf-8")
        if not css_path.is_file():
            css_path.write_text(FULL_UI_CSS, encoding="utf-8")

    def start_ui_server(self) -> int:
        self._ensure_ui_files()
        handler = partial(QuietUIHandler, directory=str(ASSETS_CACHE_DIR))
        port, _ = find_free_port(None)
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self._ui_server = server
        self._ui_port = port
        self._start_message_poll_loop()
        return port

    def _start_message_poll_loop(self):
        if self._poll_thread_started:
            return
        self._poll_thread_started = True

        def _loop():
            while True:
                time.sleep(10.0)
                if not self._active_user:
                    continue
                now = time.monotonic()
                if now < self._msg_backoff_until:
                    continue
                if (now - self._last_msg_poll_at) >= self.message_poll_interval:
                    self.poll_messages_now(force=False)

        threading.Thread(target=_loop, daemon=True).start()

    def _emit_progress(self, payload: dict):
        if not self._window:
            return
        try:
            self._window.evaluate_js(
                f"window.updateLaunchProgress && window.updateLaunchProgress({json.dumps(payload)});"
            )
        except Exception:
            pass

    def _emit_popup_message(self, msg_obj: dict):
        if not self._window:
            return
        try:
            self._window.evaluate_js(
                f"window.onRemoteMessage && window.onRemoteMessage({json.dumps(msg_obj)});"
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
        if resp.status_code in (403, 429):
            self._msg_backoff_until = time.monotonic() + 180.0
        resp.raise_for_status()
        return resp.content

    def _fetch_assets_tree_files(self) -> dict[str, str]:
        url = (
            f"https://api.github.com/repos/{quote(self.assets_owner)}/{quote(self.assets_repo)}"
            f"/git/trees/{quote(self.assets_branch)}?recursive=1"
        )
        resp = self.session.get(url, timeout=25)
        if resp.status_code in (403, 429):
            self._msg_backoff_until = time.monotonic() + 180.0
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

    def _maybe_self_update_script(self, remote_main_sha: str | None) -> bool:
        """Update main.py in-place when running as a .py script and remote content differs."""
        if getattr(sys, "frozen", False):
            return False
        current_file = Path(__file__).resolve()
        if current_file.suffix.lower() != ".py" or not remote_main_sha:
            return False
        try:
            current_bytes = current_file.read_bytes()
            current_git_sha = hashlib.sha1(
                f"blob {len(current_bytes)}\0".encode("utf-8") + current_bytes
            ).hexdigest()
            if current_git_sha.lower() == remote_main_sha.strip().lower():
                return False
            remote_bytes = self._fetch_bytes(self._raw_asset_url(MAIN_SCRIPT_REPO_PATH), timeout=30)
            if not remote_bytes or b"class LauncherAPI" not in remote_bytes:
                return False
            if remote_bytes == current_bytes:
                return False
            tmp_path = current_file.with_suffix(".py.tmp")
            tmp_path.write_bytes(remote_bytes)
            os.replace(tmp_path, current_file)
            return True
        except Exception:
            return False

    def sync_assets(self, force: bool = False, allow_self_update: bool = True) -> dict:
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
            elapsed = now - self._last_asset_sync_at
            if not force and self._last_asset_sync_at > 0 and elapsed < MIN_SYNC_INTERVAL_SEC:
                wait_left = round(MIN_SYNC_INTERVAL_SEC - elapsed, 1)
                self._load_synced_data()
                return {
                    "ok": True,
                    "synced": 0,
                    "used_cache": True,
                    "updated_self": False,
                    "message": f"Using cached assets (next scan in {wait_left}s).",
                }

            synced_count = 0
            used_cache = False
            updated_self = False
            msg = "Assets scanned."

            try:
                remote_tree = self._fetch_assets_tree_files()
                self._last_asset_sync_at = time.monotonic()

                if allow_self_update and MAIN_SCRIPT_REPO_PATH in remote_tree:
                    if self._maybe_self_update_script(remote_tree[MAIN_SCRIPT_REPO_PATH]):
                        updated_self = True

                asset_entries = {
                    k: v for k, v in remote_tree.items() if k != MAIN_SCRIPT_REPO_PATH
                }
                to_download: list[tuple[str, str]] = []
                for rel_path, remote_sha in sorted(asset_entries.items()):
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
                        if rel not in asset_entries:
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
                    f"Scanned {len(asset_entries)} file(s) — updated {synced_count}."
                    if synced_count
                    else f"Scanned {len(asset_entries)} file(s) — up to date."
                )
            except Exception as e:
                self._last_asset_sync_at = time.monotonic()
                used_cache = True
                msg = f"Using cached assets ({e})"

            self._ensure_ui_files()
            self._load_synced_data()
            icon_p = self.get_icon_path()
            if icon_p:
                apply_windows_icon(icon_p)
            return {
                "ok": True,
                "synced": synced_count,
                "used_cache": used_cache,
                "updated_self": updated_self,
                "message": msg,
            }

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
                if isinstance(remote_cfg, dict):
                    if isinstance(remote_cfg.get("quotes"), list):
                        parsed_q = []
                        for item in remote_cfg["quotes"]:
                            if isinstance(item, dict) and item.get("text"):
                                parsed_q.append((str(item["text"]), str(item.get("author") or "CODEX")))
                            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                                parsed_q.append((str(item[0]), str(item[1])))
                        if parsed_q:
                            quotes = parsed_q
                    if "message_poll_interval_sec" in remote_cfg:
                        self.message_poll_interval = max(
                            30.0, float(remote_cfg["message_poll_interval_sec"])
                        )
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

        msgs: list[dict] = []
        msgs_path = ASSETS_CACHE_DIR / "messages.json"
        if msgs_path.is_file():
            try:
                raw_m = json.loads(msgs_path.read_text(encoding="utf-8"))
                if isinstance(raw_m, dict) and isinstance(raw_m.get("messages"), list):
                    msgs = [m for m in raw_m["messages"] if isinstance(m, dict) and m.get("id")]
                elif isinstance(raw_m, list):
                    msgs = [m for m in raw_m if isinstance(m, dict) and m.get("id")]
            except Exception:
                msgs = []
        self._remote_messages = msgs

    def _is_message_expired(self, msg: dict) -> bool:
        exp = str(msg.get("expires_at") or "").strip()
        if not exp:
            return False
        try:
            dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) > dt
        except Exception:
            return False

    def poll_messages_now(self, force: bool = False) -> dict:
        """Sensible message check: refreshes messages.json periodically and delivers unseen user messages."""
        if not self._active_user:
            return {"ok": False, "error": "Authentication required."}
        now = time.monotonic()
        if not force and now < self._msg_backoff_until:
            return {"ok": True, "messages": [], "throttled": True}

        if force or (now - self._last_msg_poll_at) >= self.message_poll_interval:
            self._last_msg_poll_at = now
            try:
                data = self._fetch_bytes(self._raw_asset_url("messages.json"), timeout=20)
                out_path = ASSETS_CACHE_DIR / "messages.json"
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(data)
                self._load_synced_data()
            except Exception:
                pass

        active_name = str((self._active_user or {}).get("name") or "").strip().casefold()
        delivered: list[dict] = []

        with self._state_lock:
            seen_set = set(self._state.get("seen_message_ids") or [])
            changed_seen = False
            for m in self._remote_messages:
                msg_id = str(m.get("id") or "").strip()
                if not msg_id or msg_id in seen_set:
                    continue
                if self._is_message_expired(m):
                    continue
                target = str(m.get("target") or "ALL").strip()
                if target.casefold() not in ("all", active_name):
                    continue

                raw_btns = m.get("buttons")
                buttons = []
                if isinstance(raw_btns, list) and raw_btns:
                    for b in raw_btns:
                        if isinstance(b, dict) and b.get("label"):
                            buttons.append(
                                {
                                    "label": str(b["label"]),
                                    "variant": str(b.get("variant") or "primary"),
                                }
                            )
                        elif isinstance(b, str) and b.strip():
                            buttons.append({"label": b.strip(), "variant": "primary"})
                if not buttons:
                    buttons = [{"label": "Sure", "variant": "primary"}]

                payload = {
                    "id": msg_id,
                    "from": str(m.get("from") or "ADMIN"),
                    "title": str(m.get("title") or "Message"),
                    "body": str(m.get("body") or ""),
                    "style": str(m.get("style") or "info"),
                    "buttons": buttons,
                }
                delivered.append(payload)
                seen_set.add(msg_id)
                self._state["seen_message_ids"] = list(seen_set)[-300:]
                changed_seen = True

            if changed_seen:
                self._save_state()

        for item in delivered:
            self._emit_popup_message(item)

        return {"ok": True, "messages": delivered}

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
        sync_res = self.sync_assets(force=False, allow_self_update=True)
        with self._state_lock:
            cfg = dict(self._state["config"])
        return {
            "ok": True,
            "config": cfg,
            "installed_packages": INSTALLED_BOOT_PACKAGES,
            "quote": self.pick_next_quote(),
            "announcement": self._announcement,
            "servers": self._serialize_servers(),
            "sync_message": sync_res.get("message", ""),
            "updated_self": bool(sync_res.get("updated_self")),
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
        self._last_msg_poll_at = 0.0
        msg_res = self.poll_messages_now(force=True)
        return {
            "ok": True,
            "user": user_session,
            "maintenance": dict(self._maintenance),
            "pending_messages": msg_res.get("messages") or [],
        }

    def logout(self) -> dict:
        self._active_user = None
        return {"ok": True}

    def _require_auth(self) -> tuple[bool, dict]:
        if not self._active_user:
            return False, {"ok": False, "error": "Authentication required."}
        return True, {}

    def _require_admin(self) -> tuple[bool, dict]:
        ok, err = self._require_auth()
        if not ok:
            return False, err
        if (self._active_user or {}).get("role") != "admin":
            return False, {"ok": False, "error": "Admin privileges required."}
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
        if resp.status_code in (403, 429):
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

    def _has_java_installed(self) -> bool:
        if shutil.which("java"):
            return True
        if sys.platform == "win32":
            for env_var in ("JAVA_HOME", "ProgramFiles", "ProgramFiles(x86)"):
                base = os.environ.get(env_var)
                if base and Path(base).exists():
                    for candidate in Path(base).rglob("java.exe"):
                        if candidate.is_file():
                            return True
        return False

    def _build_minecraft_card(self, counts: dict, times: dict) -> dict:
        num = MINECRAFT_GAME_NUMBER
        plays = int(counts.get(str(num), 0))
        p_sec = float(times.get(str(num), 0.0))
        has_pmc = shutil.which("portablemc") is not None
        return {
            "number": num,
            "name": MINECRAFT_GAME_NAME,
            "title": "Minecraft",
            "launch_mode": "minecraft_desktop",
            "no_browser": True,
            "tags": ["Sandbox", "portablemc", "Desktop"],
            "window": {"width": 1280, "height": 780, "resizable": True},
            "files": [],
            "cached": has_pmc,
            "plays": plays,
            "playtime_sec": p_sec,
            "playtime_label": format_duration(p_sec),
        }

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
                    "launch_mode": "web",
                    "no_browser": False,
                    "tags": meta.get("tags") if isinstance(meta.get("tags"), list) else [],
                    "window": meta.get("window") if isinstance(meta.get("window"), dict) else {},
                    "cached": (GAMES_CACHE_DIR / name / "index.html").is_file(),
                    "plays": plays,
                    "playtime_sec": p_sec,
                    "playtime_label": format_duration(p_sec),
                }
            )
        enriched.append(self._build_minecraft_card(counts, times))
        return enriched

    def get_games_list(self, force_refresh: bool = False, offline_only: bool = False) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err

        cached = self._load_index_cache()
        if offline_only:
            return {
                "ok": True,
                "games": self._enrich_games(cached),
                "servers": self._serialize_servers(),
            }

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

    def _backup_game_save(self, game_name: str):
        save_dir = SAVES_CACHE_DIR / game_name
        save_dir.mkdir(parents=True, exist_ok=True)
        meta_file = save_dir / "save_snapshot.json"
        with self._state_lock:
            snap = {
                "updated_at": datetime.now().isoformat(),
                "play_counts": self._state.get("play_counts", {}),
                "playtime_sec": self._state.get("playtime_sec", {}),
            }
        try:
            meta_file.write_text(json.dumps(snap, indent=2), encoding="utf-8")
        except Exception:
            pass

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
        self,
        game_number: int,
        game_name: str,
        files: list[dict],
        force_redownload: bool,
        offline_only: bool = False,
    ) -> tuple[Path, str]:
        dest_dir = GAMES_CACHE_DIR / game_name
        manifest_file = dest_dir / ".codex_manifest.json"
        index_file = dest_dir / "index.html"

        if offline_only:
            if not index_file.is_file():
                raise RuntimeError(f"'{game_name}' is not cached locally for offline play.")
            self._emit_progress(
                {
                    "game_number": game_number,
                    "game_name": game_name,
                    "stage": "Loaded from offline cache",
                    "current_file": "index.html",
                    "percent": 100.0,
                }
            )
            return dest_dir, "Offline Cache"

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
        self._backup_game_save(str(info["name"]))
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

    def _launch_minecraft(self) -> dict:
        self._emit_progress(
            {
                "game_number": MINECRAFT_GAME_NUMBER,
                "game_name": MINECRAFT_GAME_NAME,
                "stage": "Checking portablemc & Java...",
                "percent": 20.0,
            }
        )
        if shutil.which("portablemc") is None:
            self._emit_progress(
                {
                    "game_number": MINECRAFT_GAME_NUMBER,
                    "game_name": MINECRAFT_GAME_NAME,
                    "stage": "Installing portablemc via pip...",
                    "percent": 45.0,
                }
            )
            subprocess.check_call([sys.executable, "-m", "pip", "install", "portablemc"])

        if not self._has_java_installed():
            return {
                "ok": False,
                "error": "Java was not found on your system.",
                "java_instructions": (
                    "1. Open Windows Search (Start / Win key).\n"
                    "2. Search for 'Software Center' and open it.\n"
                    "3. Inside Software Center, search for 'Java'.\n"
                    "4. Install both Java results that show up (including the Java runtime/JRE), then launch Minecraft again."
                ),
                "servers": self._serialize_servers(),
            }

        self._emit_progress(
            {
                "game_number": MINECRAFT_GAME_NUMBER,
                "game_name": MINECRAFT_GAME_NAME,
                "stage": "Starting portablemc...",
                "percent": 80.0,
            }
        )
        proc = subprocess.Popen(["portablemc", "start"])
        self._backup_game_save(MINECRAFT_GAME_NAME)

        def _watch_mc():
            t0 = time.monotonic()
            proc.wait()
            self._record_playtime(MINECRAFT_GAME_NUMBER, time.monotonic() - t0)
            self._backup_game_save(MINECRAFT_GAME_NAME)

        threading.Thread(target=_watch_mc, daemon=True).start()

        actor = (self._active_user or {}).get("name") or "User"
        with self._state_lock:
            k = str(MINECRAFT_GAME_NUMBER)
            self._state["play_counts"][k] = int(self._state["play_counts"].get(k, 0)) + 1
            self._state["metrics"]["total_launches"] = (
                int(self._state["metrics"].get("total_launches", 0)) + 1
            )
            self._state["activity"].append(
                {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %I:%M:%S %p"),
                    "user": actor,
                    "number": MINECRAFT_GAME_NUMBER,
                    "name": MINECRAFT_GAME_NAME,
                    "port": "APP",
                    "source": "portablemc",
                    "duration_sec": 0.0,
                    "duration_label": "0s",
                }
            )
            self._state["activity"] = self._state["activity"][-120:]
            self._save_state()

        self._emit_progress(
            {
                "game_number": MINECRAFT_GAME_NUMBER,
                "game_name": MINECRAFT_GAME_NAME,
                "stage": "Minecraft running via portablemc start",
                "percent": 100.0,
            }
        )
        return {
            "ok": True,
            "number": MINECRAFT_GAME_NUMBER,
            "name": MINECRAFT_GAME_NAME,
            "mode": "app",
            "no_browser": True,
            "servers": self._serialize_servers(),
        }

    def launch_game_by_number(
        self,
        game_number: int,
        force_redownload: bool = False,
        run_mode: str = "app",
        offline_only: bool = False,
    ) -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err

        num = int(game_number)
        if num == MINECRAFT_GAME_NUMBER:
            try:
                return self._launch_minecraft()
            except Exception as e:
                return {
                    "ok": False,
                    "error": str(e),
                    "servers": self._serialize_servers(),
                }

        list_res = self.get_games_list(force_refresh=False, offline_only=offline_only)
        if not list_res.get("ok"):
            return {
                "ok": False,
                "error": list_res.get("error", "Could not load games."),
                "servers": self._serialize_servers(),
            }

        target = next((g for g in list_res["games"] if int(g["number"]) == num), None)
        if target is None and not offline_only:
            list_res = self.get_games_list(force_refresh=True, offline_only=False)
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
            num,
            game_name,
            files,
            bool(force_redownload),
            offline_only=bool(offline_only),
        )
        port, url = self._start_game_server(num, game_name, game_dir)
        self._backup_game_save(game_name)

        chosen_mode = (run_mode or "app").strip().lower()
        copied = False
        instructions = ""
        if chosen_mode == "browser":
            copied = copy_to_clipboard(url)
            instructions = (
                f"Localhost link: {url}\n"
                f"Clipboard: {'Copied automatically' if copied else 'Copy manually'}\n"
                "1. Open your web browser.\n"
                "2. Click the address/search bar at the top.\n"
                "3. Press Ctrl+V (or Cmd+V) to paste the link and press Enter."
            )
        else:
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
                    "source": "Offline Cache" if offline_only else source,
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
            "mode": chosen_mode,
            "copied": copied,
            "instructions": instructions,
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
                    {
                        "name": folder.name,
                        "size_label": format_size(sz),
                        "file_count": cnt,
                        "can_run_offline": (folder / "index.html").is_file(),
                    }
                )
        return {"ok": True, "items": items, "total_size_label": format_size(total_bytes)}

    def launch_cached_game_offline(self, game_name: str, run_mode: str = "app") -> dict:
        ok, err = self._require_auth()
        if not ok:
            return err
        safe = Path(str(game_name or "")).name
        if not safe or not (GAMES_CACHE_DIR / safe / "index.html").is_file():
            return {"ok": False, "error": f"'{safe}' is not available in offline cache."}

        cached_list = self._load_index_cache()
        found = next((g for g in cached_list if str(g.get("name")) == safe), None)
        num = int(found["number"]) if found else (abs(hash(safe)) % 900 + 100)
        return self.launch_game_by_number(
            num, force_redownload=False, run_mode=run_mode, offline_only=True
        )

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
                    "bg_interaction_mode",
                ):
                    if k in new_cfg and str(new_cfg[k]).strip():
                        merged[k] = str(new_cfg[k]).strip()
                if "max_workers" in new_cfg:
                    merged["max_workers"] = max(1, min(64, int(new_cfg["max_workers"])))
                if "bg_density" in new_cfg:
                    merged["bg_density"] = max(40, min(180, int(new_cfg["bg_density"])))
                if "show_boot_overlay" in new_cfg:
                    merged["show_boot_overlay"] = bool(new_cfg["show_boot_overlay"])
                self._apply_config_to_runtime(merged)
                self._state["config"] = merged
                self._save_state()
            return {"ok": True, "config": merged}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def admin_build_message_snippet(
        self, target: str, title: str, body: str, button_labels: list[str]
    ) -> dict:
        ok, err = self._require_admin()
        if not ok:
            return err
        clean_target = (target or "ALL").strip() or "ALL"
        clean_title = (title or "Notice").strip() or "Notice"
        clean_body = (body or "").strip()
        if not clean_body:
            return {"ok": False, "error": "Message body cannot be empty."}

        labels = [str(x).strip() for x in (button_labels or []) if str(x).strip()]
        if not labels:
            labels = ["Sure"]

        entry = {
            "id": f"msg-{int(time.time())}-{random.randint(100, 999)}",
            "target": clean_target,
            "from": str((self._active_user or {}).get("name") or "ADMIN"),
            "title": clean_title,
            "body": clean_body,
            "style": "info",
            "buttons": [
                {"label": lbl, "variant": "primary" if idx == 0 else "ghost"}
                for idx, lbl in enumerate(labels)
            ],
        }
        snippet = json.dumps(entry, indent=2)
        copy_to_clipboard(snippet)
        return {"ok": True, "entry": entry, "snippet": snippet}

    def admin_upsert_user_b64(
        self, name: str, password: str, role: str = "member", badge: str = "", disabled: bool = False
    ) -> dict:
        ok, err = self._require_admin()
        if not ok:
            return err

        self._load_synced_data()
        existing_users = [dict(u) for u in self._users]
        clean_name = (name or "").strip()
        if not clean_name:
            return {"ok": False, "error": "User name is required."}

        idx = next(
            (i for i, u in enumerate(existing_users) if str(u.get("name", "")).strip().casefold() == clean_name.casefold()),
            -1,
        )

        if idx >= 0 and not (password or ""):
            existing_users[idx]["name"] = clean_name
            existing_users[idx]["role"] = (role or "member").strip().lower()
            existing_users[idx]["badge"] = (badge or "").strip()
            existing_users[idx]["disabled"] = bool(disabled)
        else:
            rec = create_salted_password_record(
                name=clean_name,
                password=password or "",
                role=role,
                badge=badge,
                disabled=disabled,
            )
            if idx >= 0:
                existing_users[idx] = rec
            else:
                existing_users.append(rec)

        self._users = existing_users
        b64_str = base64.b64encode(
            json.dumps(existing_users, indent=2).encode("utf-8")
        ).decode("ascii")
        try:
            (ASSETS_CACHE_DIR / "users.b64").write_text(b64_str + "\n", encoding="utf-8")
        except Exception:
            pass
        copy_to_clipboard(b64_str)

        summary = [
            {
                "name": u.get("name"),
                "role": u.get("role", "member"),
                "badge": u.get("badge", ""),
                "disabled": bool(u.get("disabled", False)),
            }
            for u in existing_users
        ]
        return {"ok": True, "users_b64": b64_str, "users": summary}


def main():
    hide_console_window()
    api = LauncherAPI()
    api.sync_assets(force=False, allow_self_update=True)
    ui_port = api.start_ui_server()
    ui_url = f"http://127.0.0.1:{ui_port}/ui/index.html"
    icon_p = api.get_icon_path()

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
    window.events.shown += lambda: maximize_app_window(window, icon_p)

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
