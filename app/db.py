"""Where audits live: each audit with its scores and stats, its pages, its issues, and the sites being watched."""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from kit import Store

MIGRATIONS = [
    """
    CREATE TABLE audits (id TEXT PRIMARY KEY, url TEXT NOT NULL, site TEXT NOT NULL, state TEXT NOT NULL,
        started REAL NOT NULL, ended REAL, max_pages INTEGER, pages INTEGER DEFAULT 0, score INTEGER, grade TEXT,
        scores TEXT, stats TEXT, message TEXT DEFAULT '', job TEXT DEFAULT '', source TEXT DEFAULT 'manual');
    CREATE INDEX audits_site ON audits(site, started);
    CREATE TABLE pages (audit TEXT NOT NULL REFERENCES audits(id) ON DELETE CASCADE, url TEXT NOT NULL,
        status INTEGER, depth INTEGER, ms INTEGER, bytes INTEGER, title TEXT, kind TEXT, final TEXT, error TEXT,
        redirects TEXT, PRIMARY KEY (audit, url));
    CREATE TABLE issues (audit TEXT NOT NULL REFERENCES audits(id) ON DELETE CASCADE, rule TEXT NOT NULL,
        category TEXT NOT NULL, severity TEXT NOT NULL, url TEXT NOT NULL, detail TEXT DEFAULT '');
    CREATE INDEX issues_audit ON issues(audit, category, severity);
    CREATE TABLE watches (site TEXT PRIMARY KEY, url TEXT NOT NULL, max_pages INTEGER, every_days REAL NOT NULL,
        next_at REAL NOT NULL, last_audit TEXT DEFAULT '', created REAL NOT NULL);
    """,
]
SEVERITY_ORDER = "CASE severity WHEN 'critical' THEN 0 WHEN 'error' THEN 1 WHEN 'warning' THEN 2 ELSE 3 END"


def _audit(row) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    out = dict(row)
    out["scores"] = json.loads(out.get("scores") or "{}")
    out["stats"] = json.loads(out.get("stats") or "{}")
    return out


class AuditDb:
    def __init__(self, path: Union[str, Path]):
        self.store = Store(path, MIGRATIONS)

    def create(self, audit_id: str, url: str, site: str, max_pages: int, source: str = "manual") -> None:
        self.store.run("INSERT INTO audits (id, url, site, state, started, max_pages, source) VALUES (?,?,?,?,?,?,?)",
                       (audit_id, url, site, "queued", time.time(), max_pages, source))

    def set_job(self, audit_id: str, job_id: str) -> None:
        self.store.run("UPDATE audits SET job=? WHERE id=?", (job_id, audit_id))

    def set_state(self, audit_id: str, state: str, message: str = "") -> None:
        ended = time.time() if state in ("done", "failed", "cancelled") else None
        self.store.run("UPDATE audits SET state=?, message=?, ended=COALESCE(?, ended) WHERE id=?",
                       (state, message, ended, audit_id))

    def finish(self, audit_id: str, state: str, score: int, grade: str, scores: Dict[str, int], stats: Dict[str, Any],
               pages: Sequence[Any], issues: Sequence[Tuple[str, str, str, str, str]], message: str = "") -> None:
        with self.store.tx() as db:
            db.execute("DELETE FROM pages WHERE audit=?", (audit_id,))
            db.execute("DELETE FROM issues WHERE audit=?", (audit_id,))
            db.executemany("INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                           [(audit_id, p.url, p.status, p.depth, p.ms, p.bytes, p.title, p.kind, p.final, p.error,
                             json.dumps(p.redirects)) for p in pages])
            db.executemany("INSERT INTO issues VALUES (?,?,?,?,?,?)", [(audit_id,) + tuple(i) for i in issues])
            db.execute("UPDATE audits SET state=?, ended=?, pages=?, score=?, grade=?, scores=?, stats=?, message=? WHERE id=?",
                       (state, time.time(), int(stats.get("pages", 0)), score, grade, json.dumps(scores),
                        json.dumps(stats, default=str), message, audit_id))

    def get(self, audit_id: str) -> Optional[Dict[str, Any]]:
        return _audit(self.store.one("SELECT * FROM audits WHERE id=?", (audit_id,)))

    def latest(self, site: str = "", done: bool = False) -> Optional[Dict[str, Any]]:
        sql, args = "SELECT * FROM audits WHERE 1=1", []
        if site:
            sql += " AND site=?"
            args.append(site)
        if done:
            sql += " AND state='done'"
        return _audit(self.store.one(sql + " ORDER BY started DESC LIMIT 1", args))

    def previous(self, audit: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return _audit(self.store.one("SELECT * FROM audits WHERE site=? AND state='done' AND started<? AND id<>? "
                                     "ORDER BY started DESC LIMIT 1", (audit["site"], audit["started"], audit["id"])))

    def list(self, site: str = "", limit: int = 20, offset: int = 0) -> Tuple[List[Dict[str, Any]], int]:
        where, args = ("WHERE site=?", [site]) if site else ("", [])
        total = self.store.value(f"SELECT COUNT(*) FROM audits {where}", args, 0)
        rows = self.store.rows(f"SELECT * FROM audits {where} ORDER BY started DESC LIMIT ? OFFSET ?", args + [limit, offset])
        return [_audit(r) for r in rows], total

    def running(self) -> List[Dict[str, Any]]:
        return [_audit(r) for r in self.store.rows("SELECT * FROM audits WHERE state IN ('queued','running') ORDER BY started")]

    def fail_unfinished(self) -> None:
        self.store.run("UPDATE audits SET state='failed', message='the module stopped while it ran', ended=? "
                       "WHERE state IN ('queued','running')", (time.time(),))

    def issues(self, audit_id: str, category: str = "", severity: str = "", page: str = "", rule: str = "",
               limit: int = 0, offset: int = 0) -> Tuple[List[Dict[str, Any]], int]:
        where, args = ["audit=?"], [audit_id]
        for column, value in (("category", category), ("severity", severity), ("rule", rule)):
            if value:
                where.append(f"{column}=?")
                args.append(value)
        if page:
            where.append("url LIKE ?")
            args.append(f"%{page}%")
        clause = " AND ".join(where)
        total = self.store.value(f"SELECT COUNT(*) FROM issues WHERE {clause}", args, 0)
        sql = f"SELECT rule, category, severity, url, detail FROM issues WHERE {clause} ORDER BY {SEVERITY_ORDER}, rule, url"
        if limit:
            sql += " LIMIT ? OFFSET ?"
            args = args + [limit, offset]
        return [dict(r) for r in self.store.rows(sql, args)], total

    def counts(self, audit_id: str) -> Dict[str, int]:
        rows = self.store.rows("SELECT severity, COUNT(*) AS n FROM issues WHERE audit=? GROUP BY severity", (audit_id,))
        return {r["severity"]: r["n"] for r in rows}

    def pages(self, audit_id: str) -> List[Dict[str, Any]]:
        rows = self.store.rows("SELECT * FROM pages WHERE audit=? ORDER BY depth, url", (audit_id,))
        out = []
        for r in rows:
            item = dict(r)
            item["redirects"] = json.loads(item.get("redirects") or "[]")
            out.append(item)
        return out

    def watch(self, site: str, url: str, max_pages: int, every_days: float, next_at: float) -> None:
        self.store.run("INSERT INTO watches (site, url, max_pages, every_days, next_at, created) VALUES (?,?,?,?,?,?) "
                       "ON CONFLICT(site) DO UPDATE SET url=excluded.url, max_pages=excluded.max_pages, "
                       "every_days=excluded.every_days, next_at=excluded.next_at",
                       (site, url, max_pages, every_days, next_at, time.time()))

    def unwatch(self, site: str) -> bool:
        return self.store.run("DELETE FROM watches WHERE site=?", (site,)).rowcount > 0

    def watches(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.store.rows("SELECT * FROM watches ORDER BY next_at")]

    def due(self, now: float) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.store.rows("SELECT * FROM watches WHERE next_at<=? ORDER BY next_at", (now,))]

    def watched(self, site: str, audit_id: str, next_at: float) -> None:
        self.store.run("UPDATE watches SET last_audit=?, next_at=? WHERE site=?", (audit_id, next_at, site))

    def close(self) -> None:
        self.store.close()
