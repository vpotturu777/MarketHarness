"""One local transaction per run. Only the deterministic baseline runs here."""

from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3

from .core import Snapshot, decide


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY NOT NULL,
    request TEXT NOT NULL,
    decision TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fills (
    run_id TEXT PRIMARY KEY NOT NULL REFERENCES runs(id),
    units INTEGER NOT NULL CHECK (units = 1),
    cash_delta_ticks INTEGER NOT NULL CHECK (cash_delta_ticks BETWEEN -9999 AND -1)
);
"""


def _read(db: sqlite3.Connection, run_id: str) -> dict:
    row = db.execute(
        """SELECT request, decision, units, cash_delta_ticks
           FROM runs LEFT JOIN fills ON runs.id = fills.run_id WHERE runs.id = ?""",
        (run_id,),
    ).fetchone()
    if row is None:
        raise KeyError(run_id)
    request, decision, units, delta = row
    return {
        "run_id": run_id,
        "request": json.loads(request),
        "decision": json.loads(decision),
        "fill": None if units is None else {"units": units, "cash_delta_ticks": delta},
    }


def inspect(path: Path, run_id: str) -> dict:
    if not path.is_file():
        raise KeyError(run_id)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return _read(db, run_id)


def run(path: Path, run_id: str, snapshot: Snapshot) -> dict:
    if not run_id.strip():
        raise ValueError("Run ID cannot be empty")
    request = json.dumps({"policy": "latest-v1", "snapshot": asdict(snapshot)}, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA synchronous = FULL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT request FROM runs WHERE id = ?", (run_id,)).fetchone()
        if prior:
            if prior[0] != request:
                raise ValueError("Run ID already used with different inputs")
        else:
            # This computation is pure and bounded. Never hold this lock across remote calls.
            decision = decide(snapshot)
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?)",
                (run_id, request, json.dumps(asdict(decision))),
            )
            if decision.paper == "fill":
                db.execute("INSERT INTO fills VALUES (?, 1, ?)", (run_id, -snapshot.ask_ticks))
        receipt = _read(db, run_id)
        db.commit()
        return receipt
