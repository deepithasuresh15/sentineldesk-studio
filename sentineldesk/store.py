"""SQLite persistence for the local synthetic incident-response workspace."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Dict, Optional

from .fixtures import create_scenario, initial_events, iso, now_utc, SCENARIOS
from .rules import correlate, explain_event, FAMILIES

TRANSITIONS = {
    "open": {"investigating"},
    "investigating": {"contained", "resolved"},
    "contained": {"investigating", "resolved"},
    "resolved": {"investigating"},
}
SEVERITIES = ("critical", "high", "medium", "low")
SCHEMA = """
CREATE TABLE IF NOT EXISTS demo_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
 id TEXT PRIMARY KEY, timestamp TEXT NOT NULL, asset TEXT NOT NULL,
 actor TEXT NOT NULL, event_type TEXT NOT NULL, source TEXT NOT NULL, message TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp);
CREATE TABLE IF NOT EXISTS incidents (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, asset TEXT NOT NULL, family TEXT NOT NULL,
 first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, score INTEGER NOT NULL,
 severity TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', reasons TEXT NOT NULL,
 correlation TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS incident_events (
 incident_id TEXT NOT NULL REFERENCES incidents(id), event_id TEXT NOT NULL REFERENCES events(id),
 PRIMARY KEY(incident_id,event_id)
);
CREATE TABLE IF NOT EXISTS incident_history (
 id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL REFERENCES incidents(id),
 timestamp TEXT NOT NULL, action TEXT NOT NULL, previous_status TEXT,
 new_status TEXT NOT NULL, note TEXT NOT NULL
);
"""


class Store:
    def __init__(self, filename):
        self.path = Path(filename).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)
        self.seed()

    @contextmanager
    def connect(self):
        db = sqlite3.connect(str(self.path), timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def add_events(db, events):
        db.executemany(
            "INSERT INTO events(id,timestamp,asset,actor,event_type,source,message) VALUES(:id,:timestamp,:asset,:actor,:event_type,:source,:message)",
            events,
        )

    @staticmethod
    def sync(db):
        events = [dict(r) for r in db.execute("SELECT * FROM events ORDER BY timestamp,id")]
        for item in correlate(events):
            existing = db.execute("SELECT id FROM incidents WHERE id=?", (item["id"],)).fetchone()
            db.execute(
                """INSERT INTO incidents(id,title,asset,family,first_seen,last_seen,score,severity,reasons,correlation)
                VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title, last_seen=excluded.last_seen,
                score=excluded.score,severity=excluded.severity,reasons=excluded.reasons,correlation=excluded.correlation""",
                (item["id"], item["title"], item["asset"], item["family"], item["first_seen"], item["last_seen"],
                 item["score"], item["severity"], json.dumps(item["reasons"]), item["correlation"]),
            )
            if not existing:
                db.execute(
                    "INSERT INTO incident_history(incident_id,timestamp,action,previous_status,new_status,note) VALUES(?,?,?,?,?,?)",
                    (item["id"], item["last_seen"], "correlated", None, "open", "Synthetic alerts correlated by asset, family and time window."),
                )
            db.executemany("INSERT OR IGNORE INTO incident_events(incident_id,event_id) VALUES(?,?)",
                           [(item["id"], event_id) for event_id in item["event_ids"]])

    def seed(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT value FROM demo_meta WHERE key='seeded'").fetchone():
                return
            if db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
                self.add_events(db, initial_events())
                self.sync(db)
                # Clearly labelled example lifecycle states for the synthetic seed only.
                for family, state in (("cloud", "investigating"), ("data", "contained"), ("email", "resolved")):
                    r = db.execute("SELECT id,last_seen FROM incidents WHERE family=?", (family,)).fetchone()
                    if r:
                        db.execute("UPDATE incidents SET status=? WHERE id=?", (state, r["id"]))
                        db.execute(
                            "INSERT INTO incident_history(incident_id,timestamp,action,previous_status,new_status,note) VALUES(?,?,?,?,?,?)",
                            (r["id"], r["last_seen"], "demo_seed", "open", state, "Example demo lifecycle state; no external action performed."),
                        )
            db.execute("INSERT INTO demo_meta(key,value) VALUES('seeded','1')")

    def add_scenario(self, name):
        if name not in SCENARIOS:
            raise ValueError("Unknown synthetic scenario")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            events = create_scenario(name)
            self.add_events(db, events)
            self.sync(db)
        return {"added": len(events), "scenario": name, "asset": events[0]["asset"], "synthetic": True}

    def incidents(self, severity_filter="", status_filter="", query=""):
        with self.connect() as db:
            rows = db.execute(
                """SELECT i.*, (SELECT COUNT(*) FROM incident_events ie WHERE ie.incident_id=i.id) AS event_count
                FROM incidents i ORDER BY CASE i.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
                i.last_seen DESC"""
            ).fetchall()
        items = [self.incident_row(row) for row in rows]
        q = query.lower().strip()
        return [
            row for row in items if
            (not severity_filter or row["severity"] == severity_filter)
            and (not status_filter or row["status"] == status_filter)
            and (not q or q in " ".join(str(row[k]) for k in ("id", "title", "asset", "family", "status")).lower())
        ]

    @staticmethod
    def incident_row(row):
        result = dict(row)
        result["reasons"] = json.loads(result["reasons"])
        result["allowed_statuses"] = sorted(TRANSITIONS[result["status"]])
        return result

    def incident(self, incident_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM incidents WHERE id=?", (incident_id,)).fetchone()
            if row is None:
                return None
            events = db.execute(
                "SELECT e.* FROM incident_events ie JOIN events e ON e.id=ie.event_id WHERE ie.incident_id=? ORDER BY e.timestamp,e.id",
                (incident_id,),
            ).fetchall()
            history = db.execute(
                "SELECT timestamp,action,previous_status,new_status,note FROM incident_history WHERE incident_id=? ORDER BY id DESC",
                (incident_id,),
            ).fetchall()
        result = self.incident_row(row)
        result["events"] = [explain_event(dict(e)) for e in events]
        result["event_count"] = len(events)
        result["history"] = [dict(r) for r in history]
        return result

    def events(self, family="", source="", query="", limit=200):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM events ORDER BY timestamp DESC,id DESC").fetchall()
        q = query.strip().lower()
        items = [explain_event(dict(row)) for row in rows]
        return [
            e for e in items if (not family or e["family"] == family)
            and (not source or e["source"] == source)
            and (not q or q in " ".join(str(e[k]) for k in ("asset", "actor", "source", "message", "signal")).lower())
        ][:limit]

    def transition(self, incident_id, status, note):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM incidents WHERE id=?", (incident_id,)).fetchone()
            if row is None:
                raise KeyError(incident_id)
            old = row["status"]
            if status != old and status not in TRANSITIONS[old]:
                raise ValueError(f"Invalid demo transition from {old} to {status}.")
            if status == old and not note.strip():
                raise ValueError("Provide a demo note or select a new status.")
            db.execute("UPDATE incidents SET status=? WHERE id=?", (status, incident_id))
            db.execute(
                "INSERT INTO incident_history(incident_id,timestamp,action,previous_status,new_status,note) VALUES(?,?,?,?,?,?)",
                (incident_id, iso(now_utc()), "manual_demo_update", old, status, note.strip() or "Demo status updated manually; no external action executed."),
            )
        return self.incident(incident_id)

    def dashboard(self):
        incidents = self.incidents()
        with self.connect() as db:
            total_events = db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            day_rows = db.execute("SELECT substr(timestamp,1,10) AS day, COUNT(*) AS count FROM events GROUP BY substr(timestamp,1,10)").fetchall()
            source_rows = db.execute("SELECT source,COUNT(*) AS count FROM events GROUP BY source ORDER BY count DESC,source").fetchall()
            latest = db.execute("SELECT MAX(timestamp) FROM events").fetchone()[0]
        days = {r["day"]: r["count"] for r in day_rows}
        today = now_utc().date()
        trend = [{"day": (today - timedelta(days=i)).isoformat(), "count": days.get((today - timedelta(days=i)).isoformat(), 0)}
                 for i in reversed(range(7))]
        return {
            "synthetic": True, "total_events": total_events, "total_incidents": len(incidents),
            "active_incidents": sum(i["status"] != "resolved" for i in incidents),
            "critical_incidents": sum(i["severity"] == "critical" and i["status"] != "resolved" for i in incidents),
            "investigating": sum(i["status"] == "investigating" for i in incidents),
            "resolved": sum(i["status"] == "resolved" for i in incidents),
            "severity": [{"label": s, "count": sum(i["severity"] == s for i in incidents)} for s in SEVERITIES],
            "trend": trend, "sources": [dict(r) for r in source_rows], "latest_event": latest,
            "incidents": incidents,
        }
