#!/usr/bin/env python3
"""Internal Staff & Knowledge Portal for CT 301 (dmz-web-01).

Lightweight Python 3 stdlib HTTP + SQLite web application designed to run
behind Nginx (:80) and Traefik (https://app.lab.internal) for enterprise
security telemetry and Suricata IPS / Wazuh SIEM demonstration.

Intentionally exposes three HTTP GET OWASP Top 10 endpoints so payloads
remain visible in Suricata `http.uri` inspection on traefik-01:
  1. GET /user?id=...    -> SQL Injection (UNION SELECT & Boolean `' OR`)
  2. GET /search?q=...   -> Reflected Cross-Site Scripting (`<script>`)
  3. GET /view?file=...  -> Path Traversal / Local File Inclusion (`../`)
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import secrets
import sqlite3
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HOST = os.environ.get("PORTAL_HOST", "127.0.0.1")
PORT = int(os.environ.get("PORTAL_PORT", "8080"))
DB_PATH = os.environ.get("PORTAL_DB_PATH", os.path.join(BASE_DIR, "data", "portal.db"))
NOTES_DIR = os.environ.get("PORTAL_NOTES_DIR", os.path.join(BASE_DIR, "notes"))

DEFAULT_NOTE_FILES = (
    "sop-onboarding.txt",
    "maintenance-schedule.txt",
    "dmz-routing-policy.txt",
)

STAFF_SEED = [
    (
        101,
        "Nadia Kusuma",
        "Network & SDN Operations",
        "nadia.kusuma@lab.internal",
        1,
    ),
    (
        102,
        "Reza Pratama",
        "Platform & Virtualization",
        "reza.pratama@lab.internal",
        1,
    ),
    (
        103,
        "Sinta Maharani",
        "Identity & PKI Governance",
        "sinta.maharani@lab.internal",
        1,
    ),
    (
        104,
        "Bagus Wibowo",
        "Security Operations Center",
        "bagus.wibowo@lab.internal",
        1,
    ),
    (
        105,
        "Hendra Wijaya",
        "Infrastructure Directorate [RESTRICTED]",
        "hendra.wijaya@lab.internal",
        0,
    ),
    (
        106,
        "Arif Santoso",
        "Incident Response Lead [RESTRICTED]",
        "arif.santoso@lab.internal",
        0,
    ),
]

SYSTEM_ACCOUNTS_SEED = [
    (
        901,
        "svc-ldap-replicator",
        "Tier-0 Directory Sync",
        "Scope: VNet20-Core / Rotation: Quarterly-Policy-A",
    ),
    (
        902,
        "adm-breakglass-dmz",
        "Emergency Privileged",
        "Vault Ref: CORP-DMZ-301-BREAKGLASS [CONFIDENTIAL]",
    ),
    (
        903,
        "svc-archive-auditor",
        "Read-Only Compliance",
        "Scope: Offsite-Ledger / Custodian: SOC-Lead",
    ),
]

KNOWLEDGE_SEED = [
    (
        "KB-104",
        "Standard Operating Procedure: DMZ Service Deployment",
        "Infrastructure",
        "2026-11-28",
        "Guidelines for publishing internal web services behind Nginx and Traefik TLS termination in VNet 30.",
    ),
    (
        "KB-112",
        "Step-CA Short-Lived SSH Certificate Workflow",
        "Identity & Access",
        "2026-12-02",
        "Operational guide for issuing 8-hour ephemeral SSH user certificates from Smallstep CA.",
    ),
    (
        "KB-119",
        "Offsite Encrypted Backup & Restore Verification",
        "Operations",
        "2026-12-03",
        "Monthly verification steps for Restic SFTP repositories and container disaster recovery drills.",
    ),
    (
        "KB-125",
        "Centralized Log & SIEM Escalation Matrix",
        "Security Operations",
        "2026-12-11",
        "Telemetry forwarding architecture from Promtail and Wazuh Agents to Loki and Wazuh Manager.",
    ),
]

# SHA-256 hashes for demo portal accounts (brute-force target on POST /login):
#   admin         -> Admin123!
#   operator      -> operator123
#   nadia.kusuma  -> password
PORTAL_USERS_SEED = [
    (
        "admin",
        "Portal Administrator",
        "Infrastructure Operations",
        "3eb3fe66b31e3b4d10fa70b5cad49c7112294af6ae4e476a1c405155d45aa121",
    ),
    (
        "operator",
        "DMZ Duty Operator",
        "Network & SDN Operations",
        "ec6e1c25258002eb1c67d15c7f45da7945fa4c58778fd7d88faa5e53e3b4698d",
    ),
    (
        "nadia.kusuma",
        "Nadia Kusuma",
        "Network & SDN Operations",
        "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8",
    ),
]

SESSIONS: dict[str, dict[str, str]] = {}
MAX_SESSIONS = 256

CSS_STYLES = """
:root {
  --bg-page: #F8FAFC;
  --bg-surface: #FFFFFF;
  --bg-subtle: #F1F5F9;
  --border-color: #E2E8F0;
  --border-strong: #CBD5E1;
  --text-primary: #0F172A;
  --text-secondary: #475569;
  --text-muted: #64748B;
  --accent: #1D4ED8;
  --accent-hover: #1E40AF;
  --accent-tint: #EFF6FF;
  --accent-border: #BFDBFE;
  --alert-bg: #FEF2F2;
  --alert-border: #FECACA;
  --alert-text: #991B1B;
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  background-color: var(--bg-page);
  color: var(--text-primary);
  font-family: 'Inter', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  font-size: 14px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}
a {
  color: var(--accent);
  text-decoration: none;
}
a:hover {
  text-decoration: underline;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, 'JetBrains Mono', Menlo, Consolas, 'Liberation Mono', monospace;
}
.topbar {
  background-color: var(--bg-surface);
  border-bottom: 1px solid var(--border-color);
}
.topbar-inner {
  max-width: 1180px;
  margin: 0 auto;
  padding: 0 24px;
  min-height: 58px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 24px;
  flex-wrap: wrap;
}
.brand-group {
  display: flex;
  flex-direction: column;
  padding: 10px 0;
}
.brand-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--text-primary);
  line-height: 1.25;
}
.brand-title a {
  color: inherit;
  text-decoration: none;
}
.brand-subtitle {
  font-size: 11.5px;
  color: var(--text-muted);
  line-height: 1.25;
}
.main-nav {
  display: flex;
  align-items: center;
  gap: 4px;
}
.nav-item {
  display: inline-block;
  padding: 6px 11px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
  border-radius: 4px;
}
.nav-item:hover {
  color: var(--text-primary);
  background-color: var(--bg-subtle);
  text-decoration: none;
}
.nav-item-active {
  color: var(--accent);
  background-color: var(--accent-tint);
}
.nav-item-active:hover {
  color: var(--accent);
  background-color: var(--accent-tint);
}
.topbar-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
}
.zone-badge {
  display: inline-block;
  padding: 3px 9px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--accent);
  background-color: var(--accent-tint);
  border: 1px solid var(--accent-border);
  border-radius: 4px;
}
.container {
  max-width: 1180px;
  margin: 0 auto;
  padding: 24px;
}
.workspace-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}
.single-module-wrap {
  max-width: 900px;
  margin: 0 auto;
}
@media (max-width: 960px) {
  .workspace-grid {
    grid-template-columns: 1fr;
  }
  .topbar-inner {
    padding: 8px 16px;
  }
  .main-nav {
    flex-wrap: wrap;
  }
}
.column-stack {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.panel {
  background-color: var(--bg-surface);
  border: 1px solid var(--border-color);
  border-radius: 6px;
}
.panel-active {
  border-color: var(--accent-border);
}
.panel-header {
  padding: 14px 18px;
  border-bottom: 1px solid var(--border-color);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.panel-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}
.panel-endpoint {
  font-size: 11px;
  color: var(--text-muted);
  background-color: var(--bg-subtle);
  padding: 2px 7px;
  border-radius: 4px;
  border: 1px solid var(--border-color);
}
.panel-body {
  padding: 16px 18px;
}
.panel-desc {
  margin: 0 0 12px 0;
  font-size: 13px;
  color: var(--text-secondary);
}
.form-row {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
.input-text {
  flex: 1;
  min-width: 0;
  padding: 7px 11px;
  font-size: 13px;
  font-family: inherit;
  color: var(--text-primary);
  background-color: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: 4px;
}
.input-text:focus {
  outline: none;
  border-color: var(--accent);
}
.btn-primary {
  padding: 7px 14px;
  font-size: 13px;
  font-weight: 500;
  font-family: inherit;
  color: #FFFFFF;
  background-color: var(--accent);
  border: 1px solid var(--accent);
  border-radius: 4px;
  cursor: pointer;
  white-space: nowrap;
}
.btn-primary:hover {
  background-color: var(--accent-hover);
  border-color: var(--accent-hover);
}
.quick-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 14px;
  font-size: 12px;
  color: var(--text-muted);
}
.quick-chip {
  display: inline-block;
  padding: 2px 8px;
  font-size: 12px;
  color: var(--text-secondary);
  background-color: var(--bg-page);
  border: 1px solid var(--border-color);
  border-radius: 4px;
}
.quick-chip:hover {
  border-color: var(--accent);
  color: var(--accent);
  text-decoration: none;
}
.status-banner {
  margin-bottom: 12px;
  padding: 8px 11px;
  font-size: 12px;
  color: var(--text-secondary);
  background-color: var(--bg-page);
  border: 1px solid var(--border-color);
  border-radius: 4px;
}
.error-banner {
  margin-bottom: 12px;
  padding: 8px 11px;
  font-size: 12px;
  color: var(--alert-text);
  background-color: var(--alert-bg);
  border: 1px solid var(--alert-border);
  border-radius: 4px;
}
.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--border-color);
  border-radius: 4px;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
th {
  text-align: left;
  padding: 8px 11px;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  color: var(--text-secondary);
  background-color: var(--bg-page);
  border-bottom: 1px solid var(--border-color);
}
td {
  padding: 9px 11px;
  color: var(--text-primary);
  border-bottom: 1px solid var(--border-color);
  vertical-align: top;
}
tr:last-child td {
  border-bottom: 0;
}
.td-secondary {
  color: var(--text-secondary);
}
.empty-state {
  padding: 14px;
  font-size: 13px;
  color: var(--text-muted);
  text-align: center;
  background-color: var(--bg-page);
  border: 1px solid var(--border-color);
  border-radius: 4px;
}
.kb-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.kb-item {
  padding: 11px 13px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background-color: var(--bg-surface);
}
.kb-item-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}
.kb-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.kb-meta {
  font-size: 11px;
  color: var(--text-muted);
}
.kb-summary {
  margin: 4px 0 0 0;
  font-size: 12.5px;
  color: var(--text-secondary);
}
.file-meta-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 11px;
  font-size: 12px;
  color: var(--text-secondary);
  background-color: var(--bg-subtle);
  border: 1px solid var(--border-color);
  border-bottom: 0;
  border-radius: 4px 4px 0 0;
}
.file-viewer {
  margin: 0;
  padding: 12px;
  max-height: 360px;
  overflow: auto;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-primary);
  background-color: var(--bg-page);
  border: 1px solid var(--border-color);
  border-radius: 0 0 4px 4px;
  white-space: pre-wrap;
  word-break: break-word;
}
.meta-grid {
  display: grid;
  grid-template-columns: 135px 1fr;
  row-gap: 7px;
  column-gap: 12px;
  font-size: 12.5px;
}
.meta-key {
  color: var(--text-muted);
  font-weight: 500;
}
.meta-val {
  color: var(--text-primary);
}
.nav-link-active {
  color: var(--accent);
}
.session-pill {
  display: inline-block;
  padding: 3px 9px;
  font-size: 12px;
  color: var(--text-secondary);
  background-color: var(--bg-subtle);
  border: 1px solid var(--border-color);
  border-radius: 4px;
}
.btn-secondary {
  display: inline-block;
  padding: 5px 12px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-primary);
  background-color: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: 4px;
}
.btn-secondary:hover {
  border-color: var(--accent);
  color: var(--accent);
  text-decoration: none;
}
.auth-shell {
  max-width: 440px;
  margin: 36px auto;
}
.field-group {
  margin-bottom: 14px;
}
.field-label {
  display: block;
  margin-bottom: 5px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-primary);
}
.field-group .input-text {
  width: 100%;
}
.btn-full {
  width: 100%;
  padding: 9px 14px;
}
.auth-footer-note {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border-color);
  font-size: 12px;
  color: var(--text-muted);
}
.session-banner {
  margin-bottom: 20px;
  padding: 12px 16px;
  font-size: 13px;
  color: var(--text-primary);
  background-color: var(--bg-surface);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.session-banner-meta {
  font-size: 12px;
  color: var(--text-muted);
}
"""


def init_db(db_path: str) -> None:
    """Create and seed the local SQLite database idempotently."""
    parent_dir = os.path.dirname(os.path.abspath(db_path))
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_directory (
                id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                department TEXT NOT NULL,
                email TEXT NOT NULL,
                is_public INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS system_accounts (
                id INTEGER PRIMARY KEY,
                account_name TEXT NOT NULL,
                role_level TEXT NOT NULL,
                access_note TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS knowledge_articles (
                doc_code TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                summary TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS portal_users (
                username TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                department TEXT NOT NULL,
                password_hash TEXT NOT NULL
            )
            """
        )

        cur.executemany(
            """
            INSERT OR REPLACE INTO staff_directory
            (id, full_name, department, email, is_public)
            VALUES (?, ?, ?, ?, ?)
            """,
            STAFF_SEED,
        )
        cur.executemany(
            """
            INSERT OR REPLACE INTO system_accounts
            (id, account_name, role_level, access_note)
            VALUES (?, ?, ?, ?)
            """,
            SYSTEM_ACCOUNTS_SEED,
        )
        cur.executemany(
            """
            INSERT OR REPLACE INTO knowledge_articles
            (doc_code, title, category, updated_at, summary)
            VALUES (?, ?, ?, ?, ?)
            """,
            KNOWLEDGE_SEED,
        )
        cur.executemany(
            """
            INSERT OR REPLACE INTO portal_users
            (username, display_name, department, password_hash)
            VALUES (?, ?, ?, ?)
            """,
            PORTAL_USERS_SEED,
        )
        conn.commit()
    finally:
        conn.close()


def query_staff(raw_id: str | None) -> tuple[list[tuple[Any, ...]], str | None, str | None]:
    """Lookup staff records.

    Intentionally uses string concatenation without parameterization when `raw_id`
    is supplied to demonstrate SQL Injection (`' OR` boolean bypass & `UNION SELECT`).
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        if raw_id is None or raw_id == "":
            cur.execute(
                "SELECT id, full_name, department, email "
                "FROM staff_directory WHERE is_public = 1 ORDER BY id ASC"
            )
            return cur.fetchall(), None, None

        # VULNERABLE BY DESIGN: direct string interpolation into SQL query
        executed_sql = (
            "SELECT id, full_name, department, email "
            f"FROM staff_directory WHERE is_public = 1 AND id = '{raw_id}'"
        )
        cur.execute(executed_sql)
        return cur.fetchall(), executed_sql, None
    except sqlite3.Error as exc:
        return [], None, f"SQLite query error: {exc}"
    finally:
        conn.close()


def search_knowledge(raw_query: str | None) -> list[tuple[str, str, str, str, str]]:
    """Search internal knowledge articles."""
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        if not raw_query:
            cur.execute(
                "SELECT doc_code, title, category, updated_at, summary "
                "FROM knowledge_articles ORDER BY doc_code ASC"
            )
            return cur.fetchall()

        pattern = f"%{raw_query}%"
        cur.execute(
            "SELECT doc_code, title, category, updated_at, summary "
            "FROM knowledge_articles "
            "WHERE title LIKE ? OR category LIKE ? OR summary LIKE ? OR doc_code LIKE ? "
            "ORDER BY doc_code ASC",
            (pattern, pattern, pattern, pattern),
        )
        return cur.fetchall()
    finally:
        conn.close()


def read_note_file(raw_filename: str | None) -> tuple[str, str | None, str | None]:
    """Read an operational note file from disk.

    Intentionally omits `os.path.basename` / `realpath` confinement checks to
    demonstrate Path Traversal / Local File Inclusion (`../`).
    """
    selected = raw_filename if (raw_filename is not None and raw_filename != "") else DEFAULT_NOTE_FILES[0]
    # VULNERABLE BY DESIGN: unsanitized relative path join allowing ../ traversal
    target_path = os.path.join(NOTES_DIR, selected)
    try:
        with open(target_path, "r", encoding="utf-8", errors="replace") as handle:
            content = handle.read(16384)
        return selected, content, None
    except OSError as exc:
        return selected, None, f"File read error ({exc.strerror or exc}): {selected}"


def authenticate_user(username: str, password: str) -> dict[str, str] | None:
    """Validate credentials against portal_users using parameterized SQLite."""
    if not username or not password:
        return None
    candidate_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT username, display_name, department, password_hash "
            "FROM portal_users WHERE username = ?",
            (username,),
        )
        row = cur.fetchone()
        if not row:
            return None
        if hmac.compare_digest(row[3], candidate_hash):
            return {
                "username": str(row[0]),
                "display_name": str(row[1]),
                "department": str(row[2]),
            }
        return None
    finally:
        conn.close()


def create_session(user_info: dict[str, str]) -> str:
    """Create a bounded in-memory session token."""
    if len(SESSIONS) >= MAX_SESSIONS:
        oldest_key = next(iter(SESSIONS))
        SESSIONS.pop(oldest_key, None)
    token = secrets.token_hex(24)
    SESSIONS[token] = user_info
    return token


def render_topbar(active_nav: str, session_user: dict[str, str] | None) -> str:
    """Render the clean corporate top-bar header and menu."""
    if session_user:
        overview_cls = "nav-item nav-item-active" if active_nav == "overview" else "nav-item"
        staff_cls = "nav-item nav-item-active" if active_nav == "user" else "nav-item"
        kb_cls = "nav-item nav-item-active" if active_nav == "search" else "nav-item"
        notes_cls = "nav-item nav-item-active" if active_nav == "view" else "nav-item"

        nav_html = (
            "<nav class=\"main-nav\" aria-label=\"Primary\">"
            f"<a class=\"{overview_cls}\" href=\"/\">Overview</a>"
            f"<a class=\"{staff_cls}\" href=\"/user\">Staff Directory</a>"
            f"<a class=\"{kb_cls}\" href=\"/search\">Knowledge Base</a>"
            f"<a class=\"{notes_cls}\" href=\"/view\">Operational Notes</a>"
            "</nav>"
        )
        auth_controls = (
            f"<span class=\"session-pill mono\">{html.escape(session_user['username'])}</span>"
            "<a class=\"btn-secondary\" href=\"/logout\">Sign Out</a>"
        )
        home_href = "/"
    else:
        nav_html = ""
        auth_controls = ""
        home_href = "/login"

    return f"""  <header class="topbar">
    <div class="topbar-inner">
      <div class="topbar-left">
        <div class="brand-group">
          <h1 class="brand-title"><a href="{home_href}">Internal Staff &amp; Knowledge Portal</a></h1>
          <span class="brand-subtitle">Corporate Infrastructure &amp; Operations</span>
        </div>
        {nav_html}
      </div>
      <div class="topbar-meta">
        {auth_controls}
        <span class="zone-badge mono">VNet 30 DMZ</span>
      </div>
    </div>
  </header>"""


def render_login(
    *,
    username_val: str = "",
    error_message: str | None = None,
    session_user: dict[str, str] | None = None,
) -> str:
    """Render the clean corporate Staff Sign In page (/login)."""
    topbar_html = render_topbar("login", session_user)
    error_html = (
        f"<div class=\"error-banner\" role=\"alert\">{html.escape(error_message)}</div>"
        if error_message
        else ""
    )
    active_notice = ""
    if session_user:
        active_notice = (
            f"<div class=\"status-banner\">"
            f"Currently signed in as <strong>{html.escape(session_user['display_name'])}</strong> "
            f"(<span class=\"mono\">{html.escape(session_user['username'])}</span>). "
            f"<a href=\"/logout\">Sign out</a> to switch accounts."
            f"</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Staff Sign In &mdash; Internal Staff &amp; Knowledge Portal</title>
  <style>{CSS_STYLES}</style>
</head>
<body>
{topbar_html}

  <main class="container">
    <div class="auth-shell">
      <section class="panel" id="module-login">
        <div class="panel-header">
          <h2 class="panel-title">Staff Portal Sign In</h2>
          <span class="panel-endpoint mono">POST /login</span>
        </div>
        <div class="panel-body">
          <p class="panel-desc">Sign in with your corporate directory account to start an operator session.</p>
          {active_notice}
          {error_html}
          <form method="POST" action="/login">
            <div class="field-group">
              <label class="field-label" for="username">Username</label>
              <input class="input-text mono" id="username" type="text" name="username" value="{html.escape(username_val, quote=True)}" autocomplete="username" placeholder="e.g. operator" required>
            </div>
            <div class="field-group">
              <label class="field-label" for="password">Password</label>
              <input class="input-text" id="password" type="password" name="password" autocomplete="current-password" placeholder="Enter your password" required>
            </div>
            <button class="btn-primary btn-full" type="submit">Sign In</button>
          </form>
          <div class="auth-footer-note">
            Access attempts are logged by Nginx and forwarded to the Security Operations SIEM.
          </div>
        </div>
      </section>
    </div>
  </main>
</body>
</html>
"""


def render_portal(
    *,
    active_module: str,
    user_id_param: str | None,
    search_q_param: str | None,
    file_param: str | None,
    session_user: dict[str, str] | None = None,
) -> str:
    """Render either the full Overview dashboard or a single dedicated module view."""
    show_all = active_module == "overview"
    staff_section_html = ""
    search_section_html = ""
    notes_section_html = ""

    if show_all or active_module == "user":
        staff_rows, executed_sql, sql_error = query_staff(user_id_param)
        user_input_val = html.escape(user_id_param or "", quote=True)
        if staff_rows:
            row_items = []
            for row in staff_rows:
                c0 = html.escape(str(row[0]))
                c1 = html.escape(str(row[1]))
                c2 = html.escape(str(row[2]))
                c3 = html.escape(str(row[3]))
                row_items.append(
                    f"<tr>"
                    f"<td class=\"mono\">{c0}</td>"
                    f"<td><strong>{c1}</strong></td>"
                    f"<td class=\"td-secondary\">{c2}</td>"
                    f"<td class=\"mono td-secondary\">{c3}</td>"
                    f"</tr>"
                )
            staff_table_html = (
                "<div class=\"table-wrap\">"
                "<table>"
                "<thead><tr><th>ID</th><th>Full Name</th><th>Department</th><th>Email / Reference</th></tr></thead>"
                f"<tbody>{''.join(row_items)}</tbody>"
                "</table>"
                "</div>"
            )
        else:
            staff_table_html = (
                "<div class=\"empty-state\">No public staff record matched the requested identifier.</div>"
            )

        staff_feedback = ""
        if sql_error:
            staff_feedback = f"<div class=\"error-banner mono\">{html.escape(sql_error)}</div>"
        elif user_id_param is not None and user_id_param != "":
            staff_feedback = (
                f"<div class=\"status-banner\">"
                f"Directory filter: <span class=\"mono\">{html.escape(user_id_param)}</span> "
                f"&mdash; {len(staff_rows)} record(s) returned."
                f"</div>"
            )
            if executed_sql:
                staff_feedback += f"<!-- query_executed: {html.escape(executed_sql)} -->"

        staff_section_html = f"""        <section class="panel" id="module-staff">
          <div class="panel-header">
            <h2 class="panel-title">Staff Directory</h2>
            <span class="panel-endpoint mono">GET /user?id=...</span>
          </div>
          <div class="panel-body">
            <p class="panel-desc">Lookup internal personnel contact assignments and operational divisions by employee ID.</p>
            <form class="form-row" method="GET" action="/user">
              <input class="input-text mono" type="text" name="id" value="{user_input_val}" placeholder="Enter Staff ID (e.g. 101)">
              <button class="btn-primary" type="submit">Lookup ID</button>
            </form>
            <div class="quick-bar">
              <span>Quick select:</span>
              <a class="quick-chip mono" href="/user?id=101">101</a>
              <a class="quick-chip mono" href="/user?id=102">102</a>
              <a class="quick-chip mono" href="/user?id=103">103</a>
              <a class="quick-chip mono" href="/user?id=104">104</a>
              <a class="quick-chip" href="/user">Show All Public</a>
            </div>
            {staff_feedback}
            {staff_table_html}
          </div>
        </section>"""

    if show_all or active_module == "search":
        kb_rows = search_knowledge(search_q_param)
        search_input_val = html.escape(search_q_param or "", quote=True)
        # VULNERABLE BY DESIGN: search_q_param echoed without HTML escaping
        search_feedback = ""
        if search_q_param is not None and search_q_param != "":
            search_feedback = (
                f"<div class=\"status-banner\" id=\"search-results-banner\">"
                f"Showing results for keyword: <strong>{search_q_param}</strong> "
                f"({len(kb_rows)} matching document(s))"
                f"</div>"
            )

        if kb_rows:
            kb_cards = []
            for doc_code, title, category, updated_at, summary in kb_rows:
                kb_cards.append(
                    f"<div class=\"kb-item\">"
                    f"<div class=\"kb-item-top\">"
                    f"<span class=\"kb-title\">{html.escape(title)}</span>"
                    f"<span class=\"kb-meta mono\">{html.escape(doc_code)} | {html.escape(updated_at)}</span>"
                    f"</div>"
                    f"<div class=\"kb-meta\">Category: {html.escape(category)}</div>"
                    f"<p class=\"kb-summary\">{html.escape(summary)}</p>"
                    f"</div>"
                )
            kb_html = f"<div class=\"kb-list\">{''.join(kb_cards)}</div>"
        else:
            kb_html = "<div class=\"empty-state\">No documents matched your search filter.</div>"

        search_section_html = f"""        <section class="panel" id="module-search">
          <div class="panel-header">
            <h2 class="panel-title">Knowledge Base Search</h2>
            <span class="panel-endpoint mono">GET /search?q=...</span>
          </div>
          <div class="panel-body">
            <p class="panel-desc">Search standard operating procedures, PKI policies, and escalation runbooks.</p>
            <form class="form-row" method="GET" action="/search">
              <input class="input-text" type="text" name="q" value="{search_input_val}" placeholder="Filter by keyword (e.g. Step-CA, Restic, SIEM)">
              <button class="btn-primary" type="submit">Search</button>
            </form>
            <div class="quick-bar">
              <span>Topics:</span>
              <a class="quick-chip" href="/search?q=DMZ">DMZ</a>
              <a class="quick-chip" href="/search?q=Step-CA">Step-CA</a>
              <a class="quick-chip" href="/search?q=Restic">Restic</a>
              <a class="quick-chip" href="/search?q=SIEM">SIEM</a>
              <a class="quick-chip" href="/search">Reset</a>
            </div>
            {search_feedback}
            {kb_html}
          </div>
        </section>"""

    if show_all or active_module == "view":
        selected_file, file_content, file_error = read_note_file(file_param)
        file_input_val = html.escape(selected_file, quote=True)
        note_chips = "".join(
            f"<a class=\"quick-chip mono\" href=\"/view?file={ fname }\">{ fname }</a>"
            for fname in DEFAULT_NOTE_FILES
        )
        if file_error:
            viewer_html = f"<div class=\"error-banner mono\">{html.escape(file_error)}</div>"
        else:
            escaped_content = html.escape(file_content or "")
            viewer_html = (
                f"<div class=\"file-meta-bar\">"
                f"<span>Document: <strong class=\"mono\">{html.escape(selected_file)}</strong></span>"
                f"<span class=\"mono\">UTF-8 Plain Text</span>"
                f"</div>"
                f"<pre class=\"file-viewer mono\" id=\"note-content\">{escaped_content}</pre>"
            )

        notes_section_html = f"""        <section class="panel" id="module-notes">
          <div class="panel-header">
            <h2 class="panel-title">Operational Note Preview</h2>
            <span class="panel-endpoint mono">GET /view?file=...</span>
          </div>
          <div class="panel-body">
            <p class="panel-desc">Inspect plain-text operational bulletins and maintenance advisories stored on this node.</p>
            <form class="form-row" method="GET" action="/view">
              <input class="input-text mono" type="text" name="file" value="{file_input_val}" placeholder="Filename (e.g. sop-onboarding.txt)">
              <button class="btn-primary" type="submit">Open Note</button>
            </form>
            <div class="quick-bar">
              <span>Bulletins:</span>
              {note_chips}
            </div>
            {viewer_html}
          </div>
        </section>"""

    env_section_html = f"""        <section class="panel" id="module-environment">
          <div class="panel-header">
            <h2 class="panel-title">Service Environment</h2>
            <span class="panel-endpoint mono">CT 301</span>
          </div>
          <div class="panel-body">
            <div class="meta-grid">
              <div class="meta-key">Workload Node</div>
              <div class="meta-val mono">dmz-web-01 (10.10.30.20)</div>
              <div class="meta-key">Ingress Gateway</div>
              <div class="meta-val mono">https://app.lab.internal</div>
              <div class="meta-key">Upstream Stack</div>
              <div class="meta-val mono">Nginx :80 -&gt; Python HTTP :8080</div>
              <div class="meta-key">Local Datastore</div>
              <div class="meta-val mono">SQLite 3 ({html.escape(os.path.basename(DB_PATH))})</div>
              <div class="meta-key">Telemetry Sink</div>
              <div class="meta-val">Promtail / Loki &amp; Wazuh Agent</div>
            </div>
          </div>
        </section>"""

    page_titles = {
        "overview": "Internal Staff &amp; Knowledge Portal",
        "user": "Staff Directory &mdash; Internal Staff &amp; Knowledge Portal",
        "search": "Knowledge Base &mdash; Internal Staff &amp; Knowledge Portal",
        "view": "Operational Notes &mdash; Internal Staff &amp; Knowledge Portal",
    }
    page_title = page_titles.get(active_module, page_titles["overview"])

    topbar_html = render_topbar(active_module, session_user)
    session_banner_html = ""
    if session_user:
        session_banner_html = (
            f"<div class=\"session-banner\">"
            f"<span>Signed in as <strong>{html.escape(session_user['display_name'])}</strong> "
            f"&middot; {html.escape(session_user['department'])}</span>"
            f"<span class=\"session-banner-meta mono\">Node: dmz-web-01 (10.10.30.20)</span>"
            f"</div>"
        )

    if show_all:
        main_content_html = f"""    {session_banner_html}
    <div class="workspace-grid">
      <div class="column-stack">
{staff_section_html}
{search_section_html}
      </div>
      <div class="column-stack">
{notes_section_html}
{env_section_html}
      </div>
    </div>"""
    else:
        active_panel = {
            "user": staff_section_html,
            "search": search_section_html,
            "view": notes_section_html,
        }.get(active_module, staff_section_html)
        main_content_html = f"""    <div class="single-module-wrap">
      {session_banner_html}
{active_panel}
    </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{page_title}</title>
  <style>{CSS_STYLES}</style>
</head>
<body>
{topbar_html}

  <main class="container">
{main_content_html}
  </main>
</body>
</html>
"""


class PortalRequestHandler(BaseHTTPRequestHandler):
    """HTTP GET/POST handler for the corporate intranet portal."""

    server_version = "DMZPortal/1.0"

    def _client_ip(self) -> str:
        return self.headers.get("X-Forwarded-For", self.client_address[0])

    def _current_session_token(self) -> str | None:
        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except Exception:
            return None
        morsel = cookie.get("portal_session")
        return morsel.value if morsel else None

    def _current_user(self) -> dict[str, str] | None:
        token = self._current_session_token()
        if not token:
            return None
        return SESSIONS.get(token)

    def log_message(self, fmt: str, *args: Any) -> None:
        """Emit concise structured access lines to systemd journal."""
        sys_msg = fmt % args
        print(f"[dmz-portal] client={self._client_ip()} {sys_msg}", flush=True)

    def _send_html(self, status_code: int, body: str) -> None:
        payload = body.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status_code: int, data: dict[str, Any]) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_redirect(self, location: str, set_cookie: str | None = None) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        route = parsed.path.rstrip("/") or "/"
        params = parse_qs(parsed.query, keep_blank_values=True)
        session_user = self._current_user()

        if route == "/healthz":
            self._send_json(200, {"status": "ok", "service": "dmz-portal", "node": "dmz-web-01"})
            return

        if route == "/login":
            if session_user:
                self._send_redirect("/")
                return
            self._send_html(200, render_login(session_user=None))
            return

        if route == "/logout":
            token = self._current_session_token()
            if token:
                SESSIONS.pop(token, None)
            self._send_redirect(
                "/login",
                set_cookie="portal_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0",
            )
            return

        # Enforce authentication for all portal dashboard routes
        if not session_user:
            self._send_redirect("/login")
            return

        if route == "/":
            body = render_portal(
                active_module="overview",
                user_id_param=None,
                search_q_param=None,
                file_param=None,
                session_user=session_user,
            )
            self._send_html(200, body)
            return

        if route == "/user":
            raw_id = params.get("id", [""])[0]
            body = render_portal(
                active_module="user",
                user_id_param=raw_id,
                search_q_param=None,
                file_param=None,
                session_user=session_user,
            )
            self._send_html(200, body)
            return

        if route == "/search":
            raw_q = params.get("q", [""])[0]
            body = render_portal(
                active_module="search",
                user_id_param=None,
                search_q_param=raw_q,
                file_param=None,
                session_user=session_user,
            )
            self._send_html(200, body)
            return

        if route == "/view":
            raw_file = params.get("file", [""])[0]
            body = render_portal(
                active_module="view",
                user_id_param=None,
                search_q_param=None,
                file_param=raw_file,
                session_user=session_user,
            )
            self._send_html(200, body)
            return

        self._send_html(
            404,
            render_portal(
                active_module="overview",
                user_id_param=None,
                search_q_param=None,
                file_param=None,
                session_user=session_user,
            ),
        )

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        route = parsed.path.rstrip("/") or "/"

        if route != "/login":
            self._send_html(
                404,
                render_portal(
                    active_module="overview",
                    user_id_param=None,
                    search_q_param=None,
                    file_param=None,
                    session_user=self._current_user(),
                ),
            )
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            content_length = 0
        read_len = max(0, min(content_length, 8192))
        raw_body = self.rfile.read(read_len).decode("utf-8", errors="replace")
        form = parse_qs(raw_body, keep_blank_values=True)

        username = form.get("username", [""])[0].strip()
        password = form.get("password", [""])[0]

        user_info = authenticate_user(username, password)
        if not user_info:
            print(
                f"[dmz-portal] auth_failed client={self._client_ip()} username={username!r}",
                flush=True,
            )
            self._send_html(
                401,
                render_login(
                    username_val=username,
                    error_message="Invalid username or password.",
                    session_user=self._current_user(),
                ),
            )
            return

        token = create_session(user_info)
        print(
            f"[dmz-portal] auth_success client={self._client_ip()} username={username!r}",
            flush=True,
        )
        self._send_redirect(
            "/",
            set_cookie=f"portal_session={token}; Path=/; HttpOnly; SameSite=Lax",
        )


def main() -> None:
    os.makedirs(NOTES_DIR, exist_ok=True)
    init_db(DB_PATH)
    server = ThreadingHTTPServer((HOST, PORT), PortalRequestHandler)
    print(
        f"[dmz-portal] Listening on http://{HOST}:{PORT} (db={DB_PATH}, notes={NOTES_DIR})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
