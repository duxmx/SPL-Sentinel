from __future__ import annotations

import difflib

from spl_sentinel.models import Section, SectionDiff


class SPLDiffer:
    def compare(self, old: list[Section], new: list[Section]) -> list[SectionDiff]:
        old_map = {s.code: s for s in old if s.code}
        new_map = {s.code: s for s in new if s.code}

        all_codes = list(
            dict.fromkeys(
                [s.code for s in old if s.code] + [s.code for s in new if s.code]
            )
        )

        diffs: list[SectionDiff] = []
        for code in all_codes:
            old_sec = old_map.get(code)
            new_sec = new_map.get(code)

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
