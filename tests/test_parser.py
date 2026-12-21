from __future__ import annotations

from spl_sentinel.parser import SPLParser


class TestSPLParser:
    def setup_method(self):
        self.parser = SPLParser()

    def test_parse_sections(self, metformin_v1_xml):
        sections = self.parser.parse(metformin_v1_xml)
        assert len(sections) == 4
        codes = [s.code for s in sections]
        assert "34067-9" in codes
        assert "34068-7" in codes
        assert "34070-3" in codes
        assert "34084-4" in codes

    def test_section_titles(self, metformin_v1_xml):
        sections = self.parser.parse(metformin_v1_xml)
        titles = {s.code: s.title for s in sections}
        assert titles["34067-9"] == "INDICATIONS AND USAGE"
        assert titles["34068-7"] == "DOSAGE AND ADMINISTRATION"

    def test_section_text_cleaned(self, metformin_v1_xml):
        sections = self.parser.parse(metformin_v1_xml)
        indications = next(s for s in sections if s.code == "34067-9")
        assert "Metformin hydrochloride" in indications.text
        assert "<paragraph>" not in indications.text

    def test_v2_has_new_section(self, metformin_v2_xml):
        sections = self.parser.parse(metformin_v2_xml)
        codes = [s.code for s in sections]
        assert "34073-7" in codes

    def test_v2_has_five_sections(self, metformin_v2_xml):
        sections = self.parser.parse(metformin_v2_xml)
        assert len(sections) == 5

    def test_empty_document(self):
        xml = '<?xml version="1.0"?><document xmlns="urn:hl7-org:v3"></document>'
        sections = self.parser.parse(xml)
        assert sections == []

    def test_raw_xml_preserved(self, metformin_v1_xml):
        sections = self.parser.parse(metformin_v1_xml)
        for s in sections:
            assert len(s.raw_xml) > 0
