from __future__ import annotations

import uuid
from datetime import date, datetime

from spl_sentinel.db import (
    add_to_watchlist,
    get_audit_log,
    get_latest_stored_version,
    get_pending_reports,
    get_report_markdown,
    get_stored_xml,
    get_watchlist,
    log_audit,
    remove_from_watchlist,
    save_report,
    save_version,
    sign_off_report,
)
from spl_sentinel.models import ChangeReport, Drug, SectionDiff, SPLVersion


def _make_drug(set_id="test-set-1", name="Test Drug"):
    return Drug(set_id=set_id, name=name)


def _make_version(set_id="test-set-1", version=1):
    return SPLVersion(
        spl_id=f"spl-{set_id}-v{version}",
        set_id=set_id,
        version=version,
        published_date=date(2024, 1, 1),
        title="Test Drug Label",
        xml_hash="abc123",
    )


class TestWatchlist:
    def test_add_and_get(self, tmp_db):
        drug = _make_drug()
        add_to_watchlist(tmp_db, drug)
        drugs = get_watchlist(tmp_db)
        assert len(drugs) == 1
        assert drugs[0].set_id == "test-set-1"
        assert drugs[0].name == "Test Drug"

    def test_add_duplicate_ignored(self, tmp_db):
        drug = _make_drug()
        add_to_watchlist(tmp_db, drug)
        add_to_watchlist(tmp_db, drug)
        assert len(get_watchlist(tmp_db)) == 1

    def test_remove(self, tmp_db):
        drug = _make_drug()
        add_to_watchlist(tmp_db, drug)
        assert remove_from_watchlist(tmp_db, "test-set-1")
        assert len(get_watchlist(tmp_db)) == 0

    def test_remove_nonexistent(self, tmp_db):
        assert not remove_from_watchlist(tmp_db, "nonexistent")

    def test_empty_watchlist(self, tmp_db):
        assert get_watchlist(tmp_db) == []


class TestSPLVersions:
    def test_save_and_retrieve(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        version = _make_version()
        save_version(tmp_db, version, "<xml>content</xml>")

        stored = get_latest_stored_version(tmp_db, "test-set-1")
        assert stored is not None
        assert stored.version == 1
        assert stored.spl_id == "spl-test-set-1-v1"

    def test_latest_version_ordering(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        save_version(tmp_db, _make_version(version=1), "<xml>v1</xml>")
        save_version(tmp_db, _make_version(version=2), "<xml>v2</xml>")

        stored = get_latest_stored_version(tmp_db, "test-set-1")
        assert stored.version == 2

    def test_get_stored_xml(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        save_version(tmp_db, _make_version(), "<xml>content</xml>")

        xml = get_stored_xml(tmp_db, "spl-test-set-1-v1")
        assert xml == "<xml>content</xml>"

    def test_get_stored_xml_missing(self, tmp_db):
        assert get_stored_xml(tmp_db, "nonexistent") is None

    def test_no_stored_version(self, tmp_db):
        assert get_latest_stored_version(tmp_db, "nonexistent") is None


class TestReports:
    def _make_report(self):
        drug = _make_drug()
        return ChangeReport(
            id=str(uuid.uuid4()),
            drug=drug,
            old_version=_make_version(version=1),
            new_version=_make_version(version=2),
            diffs=[
                SectionDiff(
                    code="34067-9",
                    title="Indications",
                    status="changed",
                    old_text="old text",
                    new_text="new text",
                    unified_diff="@@ -1 +1 @@\n-old text\n+new text",
                )
            ],
            generated_at=datetime(2024, 1, 15, 12, 0, 0),
        )

    def test_save_and_list_pending(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        save_version(tmp_db, _make_version(version=1), "<xml/>")
        save_version(tmp_db, _make_version(version=2), "<xml/>")

        report = self._make_report()
        save_report(tmp_db, report, "# Report markdown")

        pending = get_pending_reports(tmp_db)
        assert len(pending) == 1
        assert pending[0]["report_id"] == report.id

    def test_get_report_markdown(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        save_version(tmp_db, _make_version(version=1), "<xml/>")
        save_version(tmp_db, _make_version(version=2), "<xml/>")

        report = self._make_report()
        save_report(tmp_db, report, "# Report content")

        md = get_report_markdown(tmp_db, report.id)
        assert md == "# Report content"

    def test_sign_off(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        save_version(tmp_db, _make_version(version=1), "<xml/>")
        save_version(tmp_db, _make_version(version=2), "<xml/>")

        report = self._make_report()
        save_report(tmp_db, report, "# Report")

        assert sign_off_report(tmp_db, report.id, "reviewer@test.com")
        pending = get_pending_reports(tmp_db)
        assert len(pending) == 0

    def test_sign_off_already_signed(self, tmp_db):
        add_to_watchlist(tmp_db, _make_drug())
        save_version(tmp_db, _make_version(version=1), "<xml/>")
        save_version(tmp_db, _make_version(version=2), "<xml/>")

        report = self._make_report()
        save_report(tmp_db, report, "# Report")

        sign_off_report(tmp_db, report.id, "first@test.com")
        assert not sign_off_report(tmp_db, report.id, "second@test.com")


class TestAuditLog:
    def test_log_and_retrieve(self, tmp_db):
        log_audit(tmp_db, "TEST", "test detail")
        entries = get_audit_log(tmp_db)
        assert len(entries) == 1
        assert entries[0]["action"] == "TEST"
        assert entries[0]["detail"] == "test detail"

    def test_log_ordering(self, tmp_db):
        log_audit(tmp_db, "FIRST", "first")
        log_audit(tmp_db, "SECOND", "second")
        entries = get_audit_log(tmp_db)
        assert entries[0]["action"] == "SECOND"
        assert entries[1]["action"] == "FIRST"
