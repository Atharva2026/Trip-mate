"""Persistence: PostgreSQL when DATABASE_URL is set, SQLite otherwise (dev and tests).

A plan's days, stops and legs are stored as one versioned JSON document
(``plans.doc`` plus ``plan_versions``) rather than normalised rows: every edit
and every applied fix creates a new version, and the engine always works on a
whole document. Rehearsals, breakpoints, fixes, travellers, share links,
check-ins and jobs get their own tables.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import secrets
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger("tripmate.store")

ROOT = Path(__file__).resolve().parents[2]

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT, password_hash TEXT,
        auth_provider TEXT NOT NULL DEFAULT 'password', created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS plans (
        id TEXT PRIMARY KEY, owner_id TEXT, title TEXT NOT NULL, destination TEXT, source_type TEXT NOT NULL,
        source_text TEXT, start_date TEXT, version INTEGER NOT NULL, status TEXT NOT NULL, error TEXT,
        doc TEXT, world TEXT, extras TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS plan_versions (
        plan_id TEXT NOT NULL, version INTEGER NOT NULL, doc TEXT NOT NULL, reason TEXT, created_at TEXT NOT NULL,
        PRIMARY KEY (plan_id, version))""",
    """CREATE TABLE IF NOT EXISTS travellers (
        id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, name TEXT NOT NULL, user_id TEXT, budget_cap REAL,
        must_dos TEXT, vetoes TEXT, badge TEXT, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS rehearsals (
        id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, plan_version INTEGER NOT NULL, score INTEGER NOT NULL,
        confidence REAL NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS breakpoints (
        id TEXT NOT NULL, rehearsal_id TEXT NOT NULL, rule_id TEXT NOT NULL, severity TEXT NOT NULL, stop_id TEXT,
        sim_time TEXT, message TEXT NOT NULL, evidence TEXT, PRIMARY KEY (rehearsal_id, id))""",
    """CREATE TABLE IF NOT EXISTS fixes (
        id TEXT PRIMARY KEY, rehearsal_id TEXT NOT NULL, breakpoint_id TEXT NOT NULL, operator TEXT NOT NULL,
        summary TEXT NOT NULL, diff TEXT, score_gain INTEGER, status TEXT NOT NULL, plan_doc TEXT, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS share_links (
        token TEXT PRIMARY KEY, plan_id TEXT NOT NULL, expires_at TEXT, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS live_checkins (
        id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, at TEXT NOT NULL)""",
    # Travel times measured on real trips. Deliberately no coordinates or times of day: just road type and minutes.
    """CREATE TABLE IF NOT EXISTS road_observations (
        id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, bucket TEXT NOT NULL, mode TEXT NOT NULL,
        routing_min REAL NOT NULL, net_min REAL NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, plan_id TEXT, kind TEXT NOT NULL, status TEXT NOT NULL, output_url TEXT,
        result TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS places (
        id TEXT PRIMARY KEY, osm_id TEXT, name TEXT NOT NULL, lat REAL, lon REAL, category TEXT,
        opening_hours TEXT, entry_fee REAL, facts TEXT, fetched_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_plans_owner ON plans(owner_id)",
    "CREATE INDEX IF NOT EXISTS idx_rehearsals_plan ON rehearsals(plan_id)",
    "CREATE INDEX IF NOT EXISTS idx_travellers_plan ON travellers(plan_id)",
]


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Store:
    def __init__(self) -> None:
        self.url = os.getenv("DATABASE_URL", "").strip()
        self.pg = self.url.startswith("postgres")
        self._lock = threading.RLock()
        if self.pg:
            from psycopg_pool import ConnectionPool

            url = self.url
            if "sslmode=" not in url and "localhost" not in url and "@db" not in url:
                url += ("&" if "?" in url else "?") + "sslmode=require"
            self.pool = ConnectionPool(url, min_size=1, max_size=8, kwargs={"autocommit": True}, open=True)
        else:
            path = os.getenv("TRIPMATE_DB_PATH") or str(ROOT / "data" / "tripmate-dev.db")
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL")
        for stmt in SCHEMA:
            self.execute(stmt)
        logger.info("store ready (%s)", "postgres" if self.pg else "sqlite")

    @contextmanager
    def _cursor(self) -> Iterator[Any]:
        if self.pg:
            with self.pool.connection() as conn, conn.cursor() as cur:
                yield cur
        else:
            with self._lock:
                cur = self.conn.cursor()
                try:
                    yield cur
                finally:
                    cur.close()

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.pg else sql

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self._cursor() as cur:
            cur.execute(self._sql(sql), params)

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._cursor() as cur:
            cur.execute(self._sql(sql), params)
            if cur.description is None:
                return []
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        if self.pg:
            self.pool.close()
        else:
            self.conn.close()

    # ---------------------------------------------------------------- users

    def create_user(self, email: str, password_hash: str | None, provider: str = "password", name: str | None = None) -> str:
        uid = new_id("usr")
        self.execute("INSERT INTO users (id, email, name, password_hash, auth_provider, created_at) VALUES (?,?,?,?,?,?)",
                     (uid, email, name, password_hash, provider, now()))
        return uid

    def user_by_email(self, email: str) -> dict | None:
        return self.one("SELECT * FROM users WHERE email = ?", (email,))

    # ---------------------------------------------------------------- plans

    def create_plan(self, *, title: str, source_type: str, source_text: str | None, owner_id: str | None,
                    status: str = "parsing", doc: dict | None = None, world: dict | None = None,
                    destination: str | None = None, start_date: str | None = None, plan_id: str | None = None) -> str:
        pid = plan_id or new_id("pln")
        t = now()
        self.execute(
            "INSERT INTO plans (id, owner_id, title, destination, source_type, source_text, start_date, version, status, doc, world, extras, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, owner_id, title, destination, source_type, source_text, start_date, 1, status,
             json.dumps(doc) if doc else None, json.dumps(world) if world else None, json.dumps({}), t, t),
        )
        if doc:
            self.execute("INSERT INTO plan_versions (plan_id, version, doc, reason, created_at) VALUES (?,?,?,?,?)",
                         (pid, 1, json.dumps(doc), "created", t))
        return pid

    def get_plan(self, pid: str) -> dict | None:
        row = self.one("SELECT * FROM plans WHERE id = ?", (pid,))
        if row:
            for k in ("doc", "world", "extras"):
                row[k] = json.loads(row[k]) if row.get(k) else None
        return row

    def save_plan_doc(self, pid: str, doc: dict, *, reason: str, world: dict | None = None, status: str = "ready",
                      bump: bool = True) -> int:
        row = self.one("SELECT version FROM plans WHERE id = ?", (pid,))
        if row is None:
            raise KeyError(pid)
        version = (row["version"] + 1) if bump and self.one("SELECT 1 AS x FROM plan_versions WHERE plan_id = ?", (pid,)) else row["version"]
        doc["version"] = version
        doc["id"] = pid
        t = now()
        self.execute(
            "UPDATE plans SET doc = ?, version = ?, status = ?, title = ?, destination = ?, start_date = ?, updated_at = ?"
            + (", world = ?" if world is not None else "") + " WHERE id = ?",
            (json.dumps(doc), version, status, doc.get("title") or "Untitled trip", doc.get("destination"),
             doc.get("start_date"), t, *((json.dumps(world),) if world is not None else ()), pid),
        )
        self.execute("DELETE FROM plan_versions WHERE plan_id = ? AND version = ?", (pid, version))
        self.execute("INSERT INTO plan_versions (plan_id, version, doc, reason, created_at) VALUES (?,?,?,?,?)",
                     (pid, version, json.dumps(doc), reason, t))
        return version

    def set_plan_status(self, pid: str, status: str, error: str | None = None) -> None:
        self.execute("UPDATE plans SET status = ?, error = ?, updated_at = ? WHERE id = ?", (status, error, now(), pid))

    def set_plan_extras(self, pid: str, extras: dict) -> None:
        self.execute("UPDATE plans SET extras = ?, updated_at = ? WHERE id = ?", (json.dumps(extras), now(), pid))

    def set_world(self, pid: str, world: dict) -> None:
        self.execute("UPDATE plans SET world = ? WHERE id = ?", (json.dumps(world), pid))

    def claim_plan(self, pid: str, owner_id: str) -> None:
        self.execute("UPDATE plans SET owner_id = ? WHERE id = ? AND owner_id IS NULL", (owner_id, pid))

    def list_plans(self, *, owner_id: str | None = None, ids: list[str] | None = None) -> list[dict]:
        if ids:
            marks = ",".join("?" for _ in ids)
            rows = self.query(f"SELECT id, title, destination, start_date, version, status, source_type, updated_at FROM plans WHERE id IN ({marks})", tuple(ids))
        elif owner_id:
            rows = self.query("SELECT id, title, destination, start_date, version, status, source_type, updated_at FROM plans WHERE owner_id = ? ORDER BY updated_at DESC", (owner_id,))
        else:
            return []
        for r in rows:
            latest = self.one("SELECT id, score, confidence FROM rehearsals WHERE plan_id = ? ORDER BY created_at DESC LIMIT 1", (r["id"],))
            r["latest_rehearsal"] = latest
        rows.sort(key=lambda r: r["updated_at"], reverse=True)
        return rows

    def delete_plan(self, pid: str) -> None:
        for table, col in (("plan_versions", "plan_id"), ("travellers", "plan_id"), ("share_links", "plan_id"),
                           ("live_checkins", "plan_id"), ("road_observations", "plan_id"), ("jobs", "plan_id"), ("plans", "id")):
            self.execute(f"DELETE FROM {table} WHERE {col} = ?", (pid,))

    # ----------------------------------------------------------- rehearsals

    def save_rehearsal(self, plan_id: str, result: dict) -> str:
        rid = new_id("reh")
        t = dt.datetime.now(dt.timezone.utc).isoformat()  # microseconds: several rehearsals can land in one second
        self.execute("INSERT INTO rehearsals (id, plan_id, plan_version, score, confidence, result, created_at) VALUES (?,?,?,?,?,?,?)",
                     (rid, plan_id, result["plan_version"], result["score"], result["confidence"], json.dumps(result), t))
        for b in result["breakpoints"]:
            self.execute("INSERT INTO breakpoints (id, rehearsal_id, rule_id, severity, stop_id, sim_time, message, evidence) VALUES (?,?,?,?,?,?,?,?)",
                         (b["id"], rid, b["rule_id"], b["severity"], b.get("stop_id"), b["sim_time"], b["message"], json.dumps(b["evidence"])))
        return rid

    def get_rehearsal(self, rid: str) -> dict | None:
        row = self.one("SELECT * FROM rehearsals WHERE id = ?", (rid,))
        if row:
            row["result"] = json.loads(row["result"])
        return row

    def latest_rehearsal(self, plan_id: str) -> dict | None:
        row = self.one("SELECT * FROM rehearsals WHERE plan_id = ? ORDER BY created_at DESC LIMIT 1", (plan_id,))
        if row:
            row["result"] = json.loads(row["result"])
        return row

    # ---------------------------------------------------------------- fixes

    def save_fix(self, *, fix_id: str, rehearsal_id: str, breakpoint_id: str, operator: str, summary: str,
                 diff: list, score_gain: int, plan_doc: dict) -> None:
        self.execute("DELETE FROM fixes WHERE id = ?", (fix_id,))
        self.execute("INSERT INTO fixes (id, rehearsal_id, breakpoint_id, operator, summary, diff, score_gain, status, plan_doc, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (fix_id, rehearsal_id, breakpoint_id, operator, summary, json.dumps(diff), score_gain, "proposed", json.dumps(plan_doc), now()))

    def get_fix(self, fix_id: str) -> dict | None:
        row = self.one("SELECT * FROM fixes WHERE id = ?", (fix_id,))
        if row:
            row["diff"] = json.loads(row["diff"]) if row["diff"] else []
            row["plan_doc"] = json.loads(row["plan_doc"]) if row["plan_doc"] else None
        return row

    def set_fix_status(self, fix_id: str, status: str) -> None:
        self.execute("UPDATE fixes SET status = ? WHERE id = ?", (status, fix_id))

    # ------------------------------------------------------- squad & sharing

    def create_share(self, plan_id: str, days_valid: int = 60) -> str:
        existing = self.one("SELECT token FROM share_links WHERE plan_id = ?", (plan_id,))
        if existing:
            return existing["token"]
        token = secrets.token_urlsafe(12)
        expires = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days_valid)).replace(microsecond=0).isoformat()
        self.execute("INSERT INTO share_links (token, plan_id, expires_at, created_at) VALUES (?,?,?,?)", (token, plan_id, expires, now()))
        return token

    def resolve_share(self, token: str) -> str | None:
        row = self.one("SELECT plan_id, expires_at FROM share_links WHERE token = ?", (token,))
        if not row:
            return None
        if row["expires_at"] and row["expires_at"] < now():
            return None
        return row["plan_id"]

    def add_traveller(self, plan_id: str, name: str, budget_cap: float | None, must_dos: list[str], vetoes: list[str], badge: dict) -> str:
        tid = new_id("trv")
        self.execute("INSERT INTO travellers (id, plan_id, name, user_id, budget_cap, must_dos, vetoes, badge, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                     (tid, plan_id, name, None, budget_cap, json.dumps(must_dos), json.dumps(vetoes), json.dumps(badge), now()))
        return tid

    def update_traveller_badge(self, tid: str, badge: dict) -> None:
        self.execute("UPDATE travellers SET badge = ? WHERE id = ?", (json.dumps(badge), tid))

    def travellers(self, plan_id: str) -> list[dict]:
        rows = self.query("SELECT * FROM travellers WHERE plan_id = ? ORDER BY created_at", (plan_id,))
        for r in rows:
            for k in ("must_dos", "vetoes", "badge"):
                r[k] = json.loads(r[k]) if r.get(k) else ([] if k != "badge" else None)
        return rows

    # ----------------------------------------------------------- live & jobs

    def add_checkin(self, plan_id: str, lat: float, lon: float, at: str) -> None:
        self.execute("INSERT INTO live_checkins (id, plan_id, lat, lon, at) VALUES (?,?,?,?,?)", (new_id("chk"), plan_id, lat, lon, at))

    def clear_checkins(self, plan_id: str) -> None:
        self.execute("DELETE FROM live_checkins WHERE plan_id = ?", (plan_id,))

    def checkins(self, plan_id: str) -> list[dict]:
        return self.query("SELECT lat, lon, at FROM live_checkins WHERE plan_id = ? ORDER BY at", (plan_id,))

    def set_observations(self, plan_id: str, rows: list[dict]) -> None:
        """Replace this plan's measured legs (sharing again never double-counts)."""
        self.execute("DELETE FROM road_observations WHERE plan_id = ?", (plan_id,))
        t = now()
        for r in rows:
            self.execute("INSERT INTO road_observations (id, plan_id, bucket, mode, routing_min, net_min, created_at) VALUES (?,?,?,?,?,?,?)",
                         (new_id("obs"), plan_id, r["bucket"], r["mode"], r["routing_min"], r["net_min"], t))

    def observations(self, plan_id: str | None = None) -> list[dict]:
        if plan_id:
            return self.query("SELECT plan_id, bucket, mode, routing_min, net_min FROM road_observations WHERE plan_id = ?", (plan_id,))
        return self.query("SELECT plan_id, bucket, mode, routing_min, net_min FROM road_observations")

    def create_job(self, plan_id: str | None, kind: str) -> str:
        jid = new_id("job")
        t = now()
        self.execute("INSERT INTO jobs (id, plan_id, kind, status, created_at, updated_at) VALUES (?,?,?,?,?,?)", (jid, plan_id, kind, "queued", t, t))
        return jid

    def update_job(self, jid: str, status: str, result: dict | None = None, output_url: str | None = None) -> None:
        self.execute("UPDATE jobs SET status = ?, result = ?, output_url = ?, updated_at = ? WHERE id = ?",
                     (status, json.dumps(result) if result is not None else None, output_url, now(), jid))

    def get_job(self, jid: str) -> dict | None:
        row = self.one("SELECT * FROM jobs WHERE id = ?", (jid,))
        if row and row.get("result"):
            row["result"] = json.loads(row["result"])
        return row

    # --------------------------------------------------------- place cache

    def cached_place(self, key: str) -> dict | None:
        row = self.one("SELECT * FROM places WHERE id = ?", (key,))
        if row and row.get("facts"):
            row["facts"] = json.loads(row["facts"])
        return row

    def cache_place(self, key: str, place: dict) -> None:
        self.execute("DELETE FROM places WHERE id = ?", (key,))
        self.execute("INSERT INTO places (id, osm_id, name, lat, lon, category, opening_hours, entry_fee, facts, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (key, place.get("osm_id"), place["name"], place.get("lat"), place.get("lon"), place.get("category"),
                      place.get("opening_hours"), place.get("entry_fee"), json.dumps(place.get("facts") or []), now()))


_store: Store | None = None


def get_store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def reset_store() -> None:
    global _store
    if _store is not None:
        _store.close()
    _store = None
