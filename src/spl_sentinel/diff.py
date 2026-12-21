from __future__ import annotations

import difflib
from collections import Counter

from spl_sentinel.models import Section, SectionDiff

SectionKey = tuple[str, str, int]


class SPLDiffer:
    @staticmethod
    def _index(sections: list[Section]) -> list[tuple[SectionKey, Section]]:
        """Pair each section with a key that survives repeated LOINC codes.

        SPL flattens subsections, so codes such as 42229-5 recur throughout a
        label. Keying on the code alone collapses them onto one another and
        silently drops every occurrence but the last, so the title and the
        occurrence number are part of the key.
        """
        counts: Counter[tuple[str, str]] = Counter()
        indexed: list[tuple[SectionKey, Section]] = []
        for section in sections:
            if not section.code and not section.title:
                continue
            base = (section.code, section.title)
            counts[base] += 1
            indexed.append(((section.code, section.title, counts[base]), section))
        return indexed

    def compare(self, old: list[Section], new: list[Section]) -> list[SectionDiff]:
        old_indexed = self._index(old)
        new_indexed = self._index(new)
        old_map = dict(old_indexed)
        new_map = dict(new_indexed)

        keys = [key for key, _ in old_indexed]
        keys += [key for key, _ in new_indexed if key not in old_map]

        diffs: list[SectionDiff] = []
        for key in keys:
            code = key[0]
            old_sec = old_map.get(key)
            new_sec = new_map.get(key)

            if old_sec and not new_sec:
                diffs.append(
                    SectionDiff(
                        code=code,
                        title=old_sec.title,
                        status="removed",
                        old_text=old_sec.text,
                        new_text=None,
                        unified_diff=None,
                    )
                )
            elif new_sec and not old_sec:
                diffs.append(
                    SectionDiff(
                        code=code,
                        title=new_sec.title,
                        status="added",
                        old_text=None,
                        new_text=new_sec.text,
                        unified_diff=None,
                    )
                )
            elif old_sec and new_sec:
                if old_sec.text == new_sec.text:
                    diffs.append(
                        SectionDiff(
                            code=code,
                            title=new_sec.title,
                            status="unchanged",
                            old_text=old_sec.text,
                            new_text=new_sec.text,
                            unified_diff=None,
                        )
                    )
                else:
                    diff_text = self._diff_text(
                        old_sec.text, new_sec.text, new_sec.title
                    )
                    diffs.append(
                        SectionDiff(
                            code=code,
                            title=new_sec.title,
                            status="changed",
                            old_text=old_sec.text,
                            new_text=new_sec.text,
                            unified_diff=diff_text,
                        )
                    )

        return diffs

    def _diff_text(self, old_text: str, new_text: str, title: str) -> str:
        old_lines = old_text.splitlines(keepends=True)
        new_lines = new_text.splitlines(keepends=True)
        diff = difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"old/{title}",
            tofile=f"new/{title}",
            lineterm="",
        )
        return "\n".join(diff)
