from __future__ import annotations

from spl_sentinel.diff import SPLDiffer
from spl_sentinel.parser import SPLParser


class TestSPLDiffer:
    def setup_method(self):
        self.parser = SPLParser()
        self.differ = SPLDiffer()

    def test_detect_changed_sections(self, metformin_v1_xml, metformin_v2_xml):
        old = self.parser.parse(metformin_v1_xml)
        new = self.parser.parse(metformin_v2_xml)
        diffs = self.differ.compare(old, new)

        changed = [d for d in diffs if d.status == "changed"]
        assert len(changed) >= 2

        changed_codes = {d.code for d in changed}
        assert "34067-9" in changed_codes
        assert "34084-4" in changed_codes

    def test_detect_added_section(self, metformin_v1_xml, metformin_v2_xml):
        old = self.parser.parse(metformin_v1_xml)
        new = self.parser.parse(metformin_v2_xml)
        diffs = self.differ.compare(old, new)

        added = [d for d in diffs if d.status == "added"]
        assert len(added) == 1
        assert added[0].code == "34073-7"

    def test_detect_unchanged_section(self, metformin_v1_xml, metformin_v2_xml):
        old = self.parser.parse(metformin_v1_xml)
        new = self.parser.parse(metformin_v2_xml)
        diffs = self.differ.compare(old, new)

        unchanged = [d for d in diffs if d.status == "unchanged"]
        assert any(d.code == "34070-3" for d in unchanged)

    def test_detect_removed_section(self, metformin_v1_xml):
        old = self.parser.parse(metformin_v1_xml)
        new = [s for s in old if s.code != "34084-4"]
        diffs = self.differ.compare(old, new)

        removed = [d for d in diffs if d.status == "removed"]
        assert len(removed) == 1
        assert removed[0].code == "34084-4"

    def test_unified_diff_generated(self, metformin_v1_xml, metformin_v2_xml):
        old = self.parser.parse(metformin_v1_xml)
        new = self.parser.parse(metformin_v2_xml)
        diffs = self.differ.compare(old, new)

        changed = [d for d in diffs if d.status == "changed"]
        for d in changed:
            assert d.unified_diff is not None
            assert len(d.unified_diff) > 0

    def test_identical_documents(self, metformin_v1_xml):
        sections = self.parser.parse(metformin_v1_xml)
        diffs = self.differ.compare(sections, sections)
        assert all(d.status == "unchanged" for d in diffs)

    def test_empty_sections(self):
        diffs = self.differ.compare([], [])
        assert diffs == []
