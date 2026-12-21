from __future__ import annotations

import sqlite3

from spl_sentinel.db import log_audit


class AuditLogger:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def log(self, action: str, detail: str) -> None:
        log_audit(self._conn, action, detail)

    def log_poll(self, set_id: str, found_new: bool) -> None:
        status = "new version found" if found_new else "no changes"
        self.log("POLL", f"{set_id}: {status}")

    def log_download(self, spl_id: str) -> None:
        self.log("DOWNLOAD", f"downloaded {spl_id}")

    def log_diff(self, report_id: str) -> None:
        self.log("DIFF", f"generated report {report_id}")

    def log_signoff(self, report_id: str, reviewer: str) -> None:
        self.log("SIGNOFF", f"report {report_id} signed off by {reviewer}")

    def log_watch(self, set_id: str, drug_name: str) -> None:
        self.log("WATCH", f"added {drug_name} ({set_id})")

    def log_unwatch(self, set_id: str) -> None:
        self.log("UNWATCH", f"removed {set_id}")
