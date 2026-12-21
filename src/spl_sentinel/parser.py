from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from spl_sentinel.models import Section

NS = {"hl7": "urn:hl7-org:v3"}

LOINC_MAP: dict[str, str] = {
    "34066-1": "Boxed Warning",
    "34067-9": "Indications and Usage",
    "34068-7": "Dosage and Administration",
    "34070-3": "Contraindications",
    "34071-1": "Warnings",
    "43685-7": "Warnings and Precautions",
    "34084-4": "Adverse Reactions",
    "34073-7": "Drug Interactions",
    "34088-5": "Overdosage",
    "34089-3": "Description",
    "34090-1": "Clinical Pharmacology",
    "34092-7": "Clinical Studies",
    "34069-5": "How Supplied/Storage and Handling",
    "42231-1": "Medication Guide",
    "34093-5": "References",
    "34091-9": "Animal Pharmacology",
    "42230-3": "SPL Unclassified Section",
    "51945-4": "Package Label Principal Display Panel",
    "34076-0": "Information for Patients",
    "43684-0": "Use in Specific Populations",
    "34083-6": "Carcinogenesis and Mutagenesis and Impairment of Fertility",
    "34074-5": "Drug and Laboratory Test Interactions",
    "42232-9": "Precautions",
}


class SPLParser:
    def parse(self, xml_content: str) -> list[Section]:
        root = ET.fromstring(xml_content)
        return self._extract_sections(root)

    def _extract_sections(self, root: ET.Element) -> list[Section]:
        sections: list[Section] = []
        body = root.find(".//hl7:component/hl7:structuredBody", NS)
        if body is None:
            return sections

        for component in body.findall("hl7:component", NS):
            section_el = component.find("hl7:section", NS)
            if section_el is not None:
                self._process_section(section_el, sections)

        return sections

    def _process_section(
        self, section_el: ET.Element, sections: list[Section]
    ) -> None:
        code_el = section_el.find("hl7:code", NS)
        code = code_el.get("code", "") if code_el is not None else ""

        title_el = section_el.find("hl7:title", NS)
        title = self._get_element_text(title_el) if title_el is not None else ""
        if not title:
            title = LOINC_MAP.get(code, code)

        text_el = section_el.find("hl7:text", NS)
        text = self._clean_text(text_el) if text_el is not None else ""
        raw_xml = ET.tostring(section_el, encoding="unicode")

        if code or title:
            sections.append(Section(code=code, title=title, text=text, raw_xml=raw_xml))

        for sub_component in section_el.findall("hl7:component", NS):
            sub_section = sub_component.find("hl7:section", NS)
            if sub_section is not None:
                self._process_section(sub_section, sections)

    def _get_element_text(self, el: ET.Element) -> str:
        return "".join(el.itertext()).strip()

    def _clean_text(self, text_el: ET.Element) -> str:
        raw = "".join(text_el.itertext())
        text = re.sub(r"\s+", " ", raw).strip()
        return text
