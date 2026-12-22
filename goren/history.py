"""Tarama geçmişi. Yalnızca bu bilgisayardaki SQLite dosyasında durur."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB_FILE = Path(__file__).parent.parent / "gecmis.db"
IGNORED = {"Özet", "Uyarı"}  # Her taramada değişen, karşılaştırması anlamsız satırlar.


def _connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_FILE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA secure_delete = ON")  # Silinen kayıtların üzerine yazılır.
    db.execute(
        "CREATE TABLE IF NOT EXISTS scans (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "created TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL, results TEXT NOT NULL)"
    )
    return db


def save(kind: str, value: str, results: list[dict]) -> int:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(_connect()) as db, db:
        return db.execute(
            "INSERT INTO scans (created, kind, value, results) VALUES (?, ?, ?, ?)",
            (now, kind, value, json.dumps(results, ensure_ascii=False)),
        ).lastrowid


def list_scans() -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 500").fetchall()
    return [
        {
            "id": r["id"], "created": r["created"], "kind": r["kind"], "value": r["value"],
            "count": sum(
                f["type"] not in IGNORED and f["status"] != "check"
                for m in json.loads(r["results"]) for f in m["findings"]
            ),
        }
        for r in rows
    ]  # fmt: skip


def _load(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "created": row["created"],
        "target": {"kind": row["kind"], "value": row["value"]},
        "results": json.loads(row["results"]),
    }


def diff(old: list[dict], new: list[dict]) -> dict:
    """İki taramada da hatasız çalışan modüllerin bulgularını karşılaştırır."""

    def items(results):
        return {
            r["module"]: {
                (f["type"], f["value"])
                for f in r["findings"]
                if f["type"] not in IGNORED and f["status"] != "check"
            }
            for r in results
            if not r["error"]
        }

    before, after = items(old), items(new)
    common = before.keys() & after.keys()
    pack = lambda pairs: [{"type": t, "value": v} for t, v in sorted(pairs)]  # noqa: E731
    return {
        "added": pack(set().union(*(after[m] - before[m] for m in common))),
        "removed": pack(set().union(*(before[m] - after[m] for m in common))),
    }


def get(scan_id: int) -> dict | None:
    with closing(_connect()) as db:
        row = db.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if row is None:
            return None
        previous = db.execute(
            "SELECT * FROM scans WHERE kind = ? AND value = ? AND id < ? ORDER BY id DESC LIMIT 1",
            (row["kind"], row["value"], scan_id),
        ).fetchone()
    scan = _load(row)
    scan["diff"] = None
    if previous:
        old = _load(previous)
        scan["diff"] = diff(old["results"], scan["results"]) | {"since": old["created"]}
    return scan


def delete(scan_id: int | None = None) -> None:
    """Bir taramayı, id verilmezse hepsini siler."""
    with closing(_connect()) as db, db:
        if scan_id is None:
            db.execute("DELETE FROM scans")
        else:
            db.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
