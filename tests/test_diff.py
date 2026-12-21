from __future__ import annotations

from spl_sentinel.diff import SPLDiffer
from spl_sentinel.models import Section
from spl_sentinel.parser import SPLParser


def _section(code: str, title: str, text: str) -> Section:
    return Section(code=code, title=title, text=text, raw_xml=f"<text>{text}</text>")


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


class TestRepeatedSectionCodes:
    """SPL documents repeat codes like 42229-5 across unrelated subsections.

    Keying only on the LOINC code collapsed them, so every occurrence but the
    last was dropped and its edits never surfaced.
    """

    def setup_method(self):
        self.differ = SPLDiffer()

    def test_edit_to_first_of_repeated_code_is_detected(self):
        old = [
            _section("42229-5", "", "alpha body"),
            _section("42229-5", "", "beta body"),
        ]
        new = [
            _section("42229-5", "", "alpha body revised"),
            _section("42229-5", "", "beta body"),
        ]
        diffs = self.differ.compare(old, new)

        changed = [d for d in diffs if d.status == "changed"]
        assert len(changed) == 1
        assert changed[0].old_text == "alpha body"
        assert changed[0].new_text == "alpha body revised"

    def test_every_occurrence_is_reported(self):
        old = [_section("42229-5", "", f"body {i}") for i in range(3)]
        diffs = self.differ.compare(old, list(old))

        assert len(diffs) == 3
        assert all(d.status == "unchanged" for d in diffs)

    def test_repeated_code_matches_on_title_before_position(self):
        old = [
            _section("42229-5", "Storage", "store below 25C"),
            _section("42229-5", "Disposal", "discard unused"),
        ]
        new = [
            _section("42229-5", "Disposal", "discard unused"),
            _section("42229-5", "Storage", "store below 30C"),
        ]
        diffs = self.differ.compare(old, new)

        by_title = {d.title: d for d in diffs}
        assert by_title["Storage"].status == "changed"
        assert by_title["Disposal"].status == "unchanged"

    def test_added_and_removed_occurrences_are_counted(self):
        old = [_section("42229-5", "", f"body {i}") for i in range(3)]
        new = [_section("42229-5", "", f"body {i}") for i in range(5)]
        diffs = self.differ.compare(old, new)

        assert len([d for d in diffs if d.status == "added"]) == 2
        assert len([d for d in diffs if d.status == "unchanged"]) == 3

    def test_section_without_code_is_still_compared(self):
        old = [_section("", "Untitled Addendum", "original")]
        new = [_section("", "Untitled Addendum", "amended")]
        diffs = self.differ.compare(old, new)

        assert len(diffs) == 1
        assert diffs[0].status == "changed"
