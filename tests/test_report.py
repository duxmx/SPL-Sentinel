from __future__ import annotations

import uuid
from datetime import date, datetime

from spl_sentinel.models import ChangeReport, Drug, SectionDiff, SPLVersion
from spl_sentinel.report import ReportGenerator


def _make_report(diffs=None):
    drug = Drug(set_id="test-set", name="Metformin")
    if diffs is None:
        diffs = [
            SectionDiff(
                code="34067-9",
                title="Indications",
                status="changed",
                old_text="old indication text",
                new_text="new indication text",
                unified_diff="@@ -1 +1 @@\n-old indication text\n+new indication text",
            ),
            SectionDiff(
                code="34070-3",
                title="Contraindications",
                status="unchanged",
                old_text="same text",
                new_text="same text",
            ),
            SectionDiff(
                code="34073-7",
                title="Drug Interactions",
                status="added",
                new_text="new interaction info",
            ),
        ]
    return ChangeReport(
        id=str(uuid.uuid4()),
        drug=drug,
        old_version=SPLVersion(
            spl_id="spl-v1",
            set_id="test-set",
            version=1,
            published_date=date(2024, 1, 1),
            title="Label v1",
            xml_hash="aaa",
        ),
        new_version=SPLVersion(
            spl_id="spl-v2",
            set_id="test-set",
            version=2,
            published_date=date(2024, 6, 1),
            title="Label v2",
            xml_hash="bbb",
        ),
        diffs=diffs,
        generated_at=datetime(2024, 6, 15, 10, 0, 0),
    )


class TestReportGenerator:
    def setup_method(self):
        self.gen = ReportGenerator()

    def test_contains_drug_name(self):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        assert "Metformin" in md

    def test_contains_version_info(self):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        assert "2024-01-01" in md
        assert "2024-06-01" in md

    def test_summary_counts(self):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        assert "**Changed:** 1 section(s)" in md
        assert "**Added:** 1 section(s)" in md
        assert "**Unchanged:** 1 section(s)" in md

    def test_contains_diff(self):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        assert "```diff" in md
        assert "-old indication text" in md
        assert "+new indication text" in md

    def test_contains_added_section(self):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        assert "Drug Interactions" in md
        assert "new interaction info" in md

    def test_pending_signoff(self):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        assert "Pending review" in md

    def test_signed_off_report(self):
        report = _make_report()
        report.signed_off = True
        report.signed_off_by = "Dr. Smith"
        report.signed_off_at = datetime(2024, 6, 16, 9, 0, 0)
        md = self.gen.generate_markdown(report)
        assert "Dr. Smith" in md

    def test_save_to_file(self, tmp_path):
        report = _make_report()
        md = self.gen.generate_markdown(report)
        path = self.gen.save(report, md, tmp_path)
        assert path.exists()
        assert path.read_text(encoding="utf-8") == md
        assert "metformin" in str(path)
