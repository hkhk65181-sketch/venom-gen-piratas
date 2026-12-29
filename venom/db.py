"""Banco SQLite do Venom: memória, agendamentos, sorteios, staff e auditoria."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, user_id INTEGER,
    kind TEXT NOT NULL DEFAULT 'fato',
    text TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, channel_id INTEGER NOT NULL,
    author_id INTEGER, message TEXT NOT NULL,
    run_at REAL NOT NULL, done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS giveaways (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, channel_id INTEGER NOT NULL, message_id INTEGER,
    prize TEXT NOT NULL, winners INTEGER NOT NULL DEFAULT 1,
    ends_at REAL NOT NULL, host_id INTEGER,
    ended INTEGER NOT NULL DEFAULT 0, result TEXT
);
CREATE TABLE IF NOT EXISTS giveaway_entries (
    giveaway_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    PRIMARY KEY (giveaway_id, user_id)
);
CREATE TABLE IF NOT EXISTS staff_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, user_id INTEGER NOT NULL,
    answers TEXT NOT NULL, score REAL, reviewer_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pendente', created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS staff_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, user_id INTEGER NOT NULL, reviewer_id INTEGER,
    score REAL NOT NULL, note TEXT, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT,
    PRIMARY KEY (guild_id, key)
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, actor_id INTEGER, action TEXT NOT NULL,
    detail TEXT, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS bulk_ops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER, actor_id INTEGER, role_id INTEGER NOT NULL,
    member_ids TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
"""


class DB:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def _run(self, sql: str, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur

    # memória / aprendizagem estruturada
    def remember(self, guild_id, user_id, text, kind="fato", source="manual") -> int:
        cur = self._run(
            "INSERT INTO memories(guild_id,user_id,kind,text,source,created_at) VALUES(?,?,?,?,?,?)",
            (guild_id, user_id, kind, text, source, time.time()),
        )
        return cur.lastrowid

    def memories(self, guild_id, user_id=None, limit=50):
        if user_id:
            rows = self.conn.execute(
                "SELECT * FROM memories WHERE guild_id IS ? AND user_id=? ORDER BY id DESC LIMIT ?",
                (guild_id, user_id, limit),
            )
        else:
            rows = self.conn.execute(
                "SELECT * FROM memories WHERE guild_id IS ? ORDER BY id DESC LIMIT ?",
                (guild_id, limit),
            )
        return [dict(r) for r in rows]

    def forget(self, guild_id, memory_id) -> bool:
        cur = self._run("DELETE FROM memories WHERE guild_id IS ? AND id=?", (guild_id, memory_id))
        return cur.rowcount > 0

    # agendamentos
    def schedule(self, guild_id, channel_id, author_id, message, run_at) -> int:
        cur = self._run(
            "INSERT INTO schedules(guild_id,channel_id,author_id,message,run_at) VALUES(?,?,?,?,?)",
            (guild_id, channel_id, author_id, message, run_at),
        )
        return cur.lastrowid

    def due_schedules(self, now=None):
        rows = self.conn.execute(
            "SELECT * FROM schedules WHERE done=0 AND run_at<=? ORDER BY run_at",
            (now or time.time(),),
        )
        return [dict(r) for r in rows]

    def pending_schedules(self, guild_id):
        rows = self.conn.execute(
            "SELECT * FROM schedules WHERE done=0 AND guild_id IS ? ORDER BY run_at", (guild_id,)
        )
        return [dict(r) for r in rows]

    def mark_schedule_done(self, schedule_id):
        self._run("UPDATE schedules SET done=1 WHERE id=?", (schedule_id,))

    def cancel_schedule(self, guild_id, schedule_id) -> bool:
        cur = self._run(
            "UPDATE schedules SET done=1 WHERE guild_id IS ? AND id=? AND done=0",
            (guild_id, schedule_id),
        )
        return cur.rowcount > 0

    # sorteios
    def create_giveaway(self, guild_id, channel_id, prize, winners, ends_at, host_id) -> int:
        cur = self._run(
            "INSERT INTO giveaways(guild_id,channel_id,prize,winners,ends_at,host_id) VALUES(?,?,?,?,?,?)",
            (guild_id, channel_id, prize, winners, ends_at, host_id),
        )
        return cur.lastrowid

    def set_giveaway_message(self, giveaway_id, message_id):
        self._run("UPDATE giveaways SET message_id=? WHERE id=?", (message_id, giveaway_id))

    def enter_giveaway(self, giveaway_id, user_id) -> bool:
        cur = self._run(
            "INSERT OR IGNORE INTO giveaway_entries(giveaway_id,user_id) VALUES(?,?)",
            (giveaway_id, user_id),
        )
        return cur.rowcount > 0

    def giveaway_entries(self, giveaway_id) -> list[int]:
        rows = self.conn.execute(
            "SELECT user_id FROM giveaway_entries WHERE giveaway_id=?", (giveaway_id,)
        )
        return [r[0] for r in rows]

    def due_giveaways(self, now=None):
        rows = self.conn.execute(
            "SELECT * FROM giveaways WHERE ended=0 AND ends_at<=?", (now or time.time(),)
        )
        return [dict(r) for r in rows]

    def get_giveaway(self, giveaway_id):
        row = self.conn.execute("SELECT * FROM giveaways WHERE id=?", (giveaway_id,)).fetchone()
        return dict(row) if row else None

    def end_giveaway(self, giveaway_id, result: str):
        self._run("UPDATE giveaways SET ended=1, result=? WHERE id=?", (result, giveaway_id))

    # staff
    def add_application(self, guild_id, user_id, answers: dict, score) -> int:
        cur = self._run(
            "INSERT INTO staff_applications(guild_id,user_id,answers,score,created_at) VALUES(?,?,?,?,?)",
            (guild_id, user_id, json.dumps(answers, ensure_ascii=False), score, time.time()),
        )
        return cur.lastrowid

    def applications(self, guild_id, limit=20):
        rows = self.conn.execute(
            "SELECT * FROM staff_applications WHERE guild_id IS ? ORDER BY id DESC LIMIT ?",
            (guild_id, limit),
        )
        return [dict(r) for r in rows]

    def review_application(self, app_id, reviewer_id, score, status):
        self._run(
            "UPDATE staff_applications SET reviewer_id=?, score=?, status=? WHERE id=?",
            (reviewer_id, score, status, app_id),
        )

    def add_review(self, guild_id, user_id, reviewer_id, score, note):
        self._run(
            "INSERT INTO staff_reviews(guild_id,user_id,reviewer_id,score,note,created_at) VALUES(?,?,?,?,?,?)",
            (guild_id, user_id, reviewer_id, score, note, time.time()),
        )

    def reviews(self, guild_id, user_id):
        rows = self.conn.execute(
            "SELECT * FROM staff_reviews WHERE guild_id IS ? AND user_id=? ORDER BY id DESC",
            (guild_id, user_id),
        )
        return [dict(r) for r in rows]

    # configurações por servidor
    def set_setting(self, guild_id, key, value):
        self._run(
            "INSERT INTO guild_settings(guild_id,key,value) VALUES(?,?,?) "
            "ON CONFLICT(guild_id,key) DO UPDATE SET value=excluded.value",
            (guild_id, key, json.dumps(value, ensure_ascii=False)),
        )

    def get_setting(self, guild_id, key, default=None):
        row = self.conn.execute(
            "SELECT value FROM guild_settings WHERE guild_id=? AND key=?", (guild_id, key)
        ).fetchone()
        if not row or row[0] is None:
            return default
        try:
            return json.loads(row[0])
        except (ValueError, TypeError):
            return row[0]

    # auditoria e operações em massa
    def audit(self, guild_id, actor_id, action, detail=""):
        self._run(
            "INSERT INTO audit(guild_id,actor_id,action,detail,created_at) VALUES(?,?,?,?,?)",
            (guild_id, actor_id, action, detail, time.time()),
        )

    def recent_audit(self, guild_id, limit=20):
        rows = self.conn.execute(
            "SELECT * FROM audit WHERE guild_id IS ? ORDER BY id DESC LIMIT ?", (guild_id, limit)
        )
        return [dict(r) for r in rows]

    def record_bulk_op(self, guild_id, actor_id, role_id, member_ids) -> int:
        cur = self._run(
            "INSERT INTO bulk_ops(guild_id,actor_id,role_id,member_ids,created_at) VALUES(?,?,?,?,?)",
            (guild_id, actor_id, role_id, json.dumps(member_ids), time.time()),
        )
        return cur.lastrowid

    def last_bulk_op(self, guild_id, actor_id):
        row = self.conn.execute(
            "SELECT * FROM bulk_ops WHERE guild_id IS ? AND actor_id=? AND undone=0 ORDER BY id DESC LIMIT 1",
            (guild_id, actor_id),
        ).fetchone()
        return dict(row) if row else None

    def mark_bulk_undone(self, op_id):
        self._run("UPDATE bulk_ops SET undone=1 WHERE id=?", (op_id,))
