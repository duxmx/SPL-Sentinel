from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal


@dataclass
class Drug:
    set_id: str
    name: str
    ndc: str | None = None


@dataclass
class SPLVersion:
    spl_id: str
    set_id: str
    version: int
    published_date: date
    title: str
    xml_hash: str


@dataclass
class Section:
    code: str
    title: str
    text: str
    raw_xml: str


@dataclass
class SectionDiff:
    code: str
    title: str
    status: Literal["added", "removed", "changed", "unchanged"]
    old_text: str | None = None
    new_text: str | None = None
    unified_diff: str | None = None


@dataclass
class ChangeReport:
    id: str
    drug: Drug
    old_version: SPLVersion
    new_version: SPLVersion
    diffs: list[SectionDiff]
    generated_at: datetime
    signed_off: bool = False
    signed_off_by: str | None = None
    signed_off_at: datetime | None = None
