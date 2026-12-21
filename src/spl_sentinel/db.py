from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from spl_sentinel.models import ChangeReport, Drug, SectionDiff, SPLVersion

SCHEMA_VERSION = 1

SCHEMA_SQL = """\
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS watchlist (
    set_id      TEXT PRIMARY KEY,
    drug_name   TEXT NOT NULL,
    ndc         TEXT,
    added_at    TEXT NOT NULL DEFAULT (datetime('now')),
    last_checked TEXT
);

CREATE TABLE IF NOT EXISTS spl_versions (
    spl_id          TEXT PRIMARY KEY,
    set_id          TEXT NOT NULL REFERENCES watchlist(set_id),
    version_number  INTEGER NOT NULL,
    published_date  TEXT NOT NULL,
    title           TEXT NOT NULL,
    xml_hash        TEXT NOT NULL,
    xml_content     TEXT NOT NULL,
    downloaded_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS change_reports (
    report_id       TEXT PRIMARY KEY,
    set_id          TEXT NOT NULL REFERENCES watchlist(set_id),
    old_spl_id      TEXT NOT NULL REFERENCES spl_versions(spl_id),
    new_spl_id      TEXT NOT NULL REFERENCES spl_versions(spl_id),
    diff_json       TEXT NOT NULL,
    report_markdown TEXT NOT NULL,
    generated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    signed_off      INTEGER NOT NULL DEFAULT 0,
    signed_off_by   TEXT,
    signed_off_at   TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now')),
    action      TEXT NOT NULL,
    detail      TEXT NOT NULL
);
"""


def init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_version'"
    )
    if cur.fetchone() is None:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            "INSERT INTO schema_version (version) VALUES (?)",
            (SCHEMA_VERSION,),
        )
        conn.commit()


# --- Watchlist CRUD ---


def add_to_watchlist(conn: sqlite3.Connection, drug: Drug) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO watchlist (set_id, drug_name, ndc) VALUES (?, ?, ?)",
        (drug.set_id, drug.name, drug.ndc),
    )
    conn.commit()


def get_watchlist(conn: sqlite3.Connection) -> list[Drug]:
    rows = conn.execute(
        "SELECT set_id, drug_name, ndc FROM watchlist ORDER BY added_at"
    ).fetchall()
    return [Drug(set_id=r["set_id"], name=r["drug_name"], ndc=r["ndc"]) for r in rows]


def remove_from_watchlist(conn: sqlite3.Connection, set_id: str) -> bool:
    cur = conn.execute("DELETE FROM watchlist WHERE set_id = ?", (set_id,))
    conn.commit()
    return cur.rowcount > 0


# --- SPL Versions ---


def save_version(conn: sqlite3.Connection, version: SPLVersion, xml: str) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO spl_versions
           (spl_id, set_id, version_number, published_date,
            title, xml_hash, xml_content)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            version.spl_id,
            version.set_id,
            version.version,
            version.published_date.isoformat(),
            version.title,
            version.xml_hash,
            xml,
        ),
    )
    conn.execute(
        "UPDATE watchlist SET last_checked = datetime('now') WHERE set_id = ?",
        (version.set_id,),
    )
    conn.commit()


def get_latest_stored_version(
    conn: sqlite3.Connection, set_id: str
) -> SPLVersion | None:
    row = conn.execute(
        """SELECT spl_id, set_id, version_number, published_date, title, xml_hash
           FROM spl_versions WHERE set_id = ? ORDER BY version_number DESC LIMIT 1""",
        (set_id,),
    ).fetchone()
    if row is None:
        return None
    return SPLVersion(
        spl_id=row["spl_id"],
        set_id=row["set_id"],
        version=row["version_number"],
        published_date=date.fromisoformat(row["published_date"]),
        title=row["title"],
        xml_hash=row["xml_hash"],
    )


def get_stored_xml(conn: sqlite3.Connection, spl_id: str) -> str | None:
    row = conn.execute(
        "SELECT xml_content FROM spl_versions WHERE spl_id = ?", (spl_id,)
    ).fetchone()
    return row["xml_content"] if row else None


# --- Change Reports ---


def _diffs_to_json(diffs: list[SectionDiff]) -> str:
    return json.dumps(
        [
            {
                "code": d.code,
                "title": d.title,
                "status": d.status,
                "old_text": d.old_text,
                "new_text": d.new_text,
                "unified_diff": d.unified_diff,
            }
            for d in diffs
        ]
    )


def _json_to_diffs(raw: str) -> list[SectionDiff]:
    return [SectionDiff(**item) for item in json.loads(raw)]


def save_report(
    conn: sqlite3.Connection,
    report: ChangeReport,
    markdown: str,
) -> None:
    conn.execute(
        """INSERT INTO change_reports
           (report_id, set_id, old_spl_id, new_spl_id,
            diff_json, report_markdown, generated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            report.id,
            report.drug.set_id,
            report.old_version.spl_id,
            report.new_version.spl_id,
            _diffs_to_json(report.diffs),
            markdown,
            report.generated_at.isoformat(),
        ),
    )
    conn.commit()


def get_pending_reports(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT cr.report_id, cr.set_id, w.drug_name, cr.generated_at,
                  cr.old_spl_id, cr.new_spl_id
           FROM change_reports cr
           JOIN watchlist w ON w.set_id = cr.set_id
           WHERE cr.signed_off = 0
           ORDER BY cr.generated_at DESC"""
    ).fetchall()
    return [dict(r) for r in rows]


def get_report_markdown(conn: sqlite3.Connection, report_id: str) -> str | None:
    row = conn.execute(
        "SELECT report_markdown FROM change_reports WHERE report_id = ?", (report_id,)
    ).fetchone()
    return row["report_markdown"] if row else None


def sign_off_report(conn: sqlite3.Connection, report_id: str, reviewer: str) -> bool:
    cur = conn.execute(
        """UPDATE change_reports
           SET signed_off = 1, signed_off_by = ?, signed_off_at = datetime('now')
           WHERE report_id = ? AND signed_off = 0""",
        (reviewer, report_id),
    )
    conn.commit()
    return cur.rowcount > 0


# --- Audit Log ---


def log_audit(conn: sqlite3.Connection, action: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO audit_log (action, detail) VALUES (?, ?)", (action, detail)
    )
    conn.commit()


def get_audit_log(
    conn: sqlite3.Connection, since: datetime | None = None
) -> list[dict]:
    if since:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE timestamp >= ?"
            " ORDER BY timestamp DESC, id DESC",
            (since.isoformat(),),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY timestamp DESC, id DESC"
        ).fetchall()
    return [dict(r) for r in rows]
