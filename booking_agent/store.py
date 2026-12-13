"""Local SQLite inventory, atomic booking and turn-by-turn call records."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Literal, cast
from uuid import uuid4
from zoneinfo import ZoneInfo

from .flow import GREETING, TERMINAL, Event, Slot, State, step
from .schema import BookingRecord, CallRecord, Channel, Speaker, TurnRecord

IST = ZoneInfo("Asia/Kolkata")


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class OutdatedTurn(Exception):
    pass


class CallClosed(Exception):
    pass


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS slots (
                    id TEXT PRIMARY KEY, number INTEGER NOT NULL UNIQUE,
                    starts_at TEXT NOT NULL, label TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS calls (
                    id TEXT PRIMARY KEY, state TEXT NOT NULL, selected_slot_id TEXT REFERENCES slots(id),
                    silent_turns INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY, call_id TEXT NOT NULL REFERENCES calls(id),
                    speaker TEXT NOT NULL, text TEXT NOT NULL, channel TEXT NOT NULL, at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS turns_call_order ON turns(call_id, id);
                CREATE TABLE IF NOT EXISTS bookings (
                    id TEXT PRIMARY KEY, slot_id TEXT NOT NULL UNIQUE REFERENCES slots(id),
                    call_id TEXT NOT NULL UNIQUE REFERENCES calls(id), created_at TEXT NOT NULL
                );
            """)
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM slots LIMIT 1").fetchone() is None:
                self.seed(db)

    def ready(self) -> bool:
        try:
            with self.connection() as db:
                return db.execute("SELECT 1 FROM slots LIMIT 1").fetchone() is not None
        except sqlite3.Error:
            return False

    @staticmethod
    def seed(db: sqlite3.Connection) -> None:
        today = datetime.now(IST).date()
        for i in range(1, 7):
            day = today + timedelta(days=(i + 1) // 2)
            start = datetime.combine(day, time(10, 30) if i % 2 else time(14, 0), IST)
            label = f"{start:%A, %B} {start.day} at {start:%I:%M %p} IST"
            db.execute("INSERT INTO slots VALUES (?, ?, ?, ?)", (f"slot-{i}", i, start.isoformat(), label))

    @staticmethod
    def available(db: sqlite3.Connection) -> list[Slot]:
        now = datetime.now(IST).isoformat(timespec="seconds")
        return [
            Slot(**dict(row))
            for row in db.execute(
                """
            SELECT s.* FROM slots s LEFT JOIN bookings b ON b.slot_id = s.id
            WHERE b.id IS NULL AND s.starts_at > ? ORDER BY s.number
        """,
                (now,),
            )
        ]

    @staticmethod
    def add_turn(
        db: sqlite3.Connection, call_id: str, speaker: Speaker, text: str, channel: Channel | Literal["system"], at: str
    ) -> None:
        db.execute(
            "INSERT INTO turns (call_id,speaker,text,channel,at) VALUES (?,?,?,?,?)",
            (call_id, speaker, text, channel, at),
        )

    def create_call(self) -> CallRecord:
        with self.connection() as db:
            call_id, now = uuid4().hex, timestamp()
            greeting = (
                GREETING
                if self.available(db)
                else "Welcome to Studio Desk. There are no open slots right now. Say end call to finish."
            )
            db.execute(
                "INSERT INTO calls (id,state,created_at,updated_at) VALUES (?,?,?,?)", (call_id, State.CHOOSE, now, now)
            )
            self.add_turn(db, call_id, "agent", greeting, "system", now)
            return self.snapshot(db, call_id)

    def get_call(self, call_id: str) -> CallRecord:
        with self.connection() as db:
            db.execute("BEGIN")
            return self.snapshot(db, call_id)

    def apply_turn(self, call_id: str, revision: int, event: Event, text: str, channel: Channel) -> CallRecord:
        with self.connection() as db:
            # Lock before checking availability, so two confirmations never take the same slot.
            db.execute("BEGIN IMMEDIATE")
            call = db.execute("SELECT * FROM calls WHERE id = ?", (call_id,)).fetchone()
            if call is None:
                raise KeyError(call_id)
            if call["revision"] != revision:
                raise OutdatedTurn
            state = State(call["state"])
            if state in TERMINAL:
                raise CallClosed
            outcome = step(state, call["selected_slot_id"], call["silent_turns"], event, text, self.available(db))
            now = timestamp()
            reply = outcome.reply
            if outcome.book_slot_id:
                ref = f"SD-{uuid4().hex[:12].upper()}"
                db.execute("INSERT INTO bookings VALUES (?,?,?,?)", (ref, outcome.book_slot_id, call_id, now))
                reply = f"{reply} Your reference is {ref}."
            self.add_turn(db, call_id, "caller", "[Silence]" if event == "silence" else text, channel, now)
            self.add_turn(db, call_id, "agent", reply, "system", now)
            db.execute(
                """UPDATE calls SET state=?, selected_slot_id=?, silent_turns=?, updated_at=?,
                          revision = revision + 1 WHERE id=?""",
                (outcome.state, outcome.selected_slot_id, outcome.silent_turns, now, call_id),
            )
            return self.snapshot(db, call_id)

    def snapshot(self, db: sqlite3.Connection, call_id: str) -> CallRecord:
        call = db.execute("SELECT * FROM calls WHERE id = ?", (call_id,)).fetchone()
        if call is None:
            raise KeyError(call_id)
        booking = db.execute(
            """SELECT b.id, b.slot_id, b.created_at, s.starts_at, s.label
                              FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.call_id=?""",
            (call_id,),
        ).fetchone()
        turns = db.execute("SELECT speaker,text,channel,at FROM turns WHERE call_id=? ORDER BY id", (call_id,))
        return {
            "call_id": call_id,
            "state": State(call["state"]),
            "selected_slot_id": call["selected_slot_id"],
            "revision": call["revision"],
            "created_at": call["created_at"],
            "updated_at": call["updated_at"],
            "booking": cast(BookingRecord, dict(booking)) if booking else None,
            "available_slots": [
                {"id": s.id, "number": s.number, "starts_at": s.starts_at, "label": s.label} for s in self.available(db)
            ],
            "transcript": [cast(TurnRecord, dict(turn)) for turn in turns],
        }
