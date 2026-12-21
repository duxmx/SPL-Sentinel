from __future__ import annotations

from pathlib import Path

from spl_sentinel.models import ChangeReport, SectionDiff


class ReportGenerator:
    def generate_markdown(self, report: ChangeReport) -> str:
        lines: list[str] = []

        lines.append(f"# Change Report: {report.drug.name}")
        lines.append("")
        lines.append(f"**Report ID:** {report.id}")
        lines.append(f"**Set ID:** {report.drug.set_id}")
        ts = report.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC")
        lines.append(f"**Generated:** {ts}")
        lines.append("")

        lines.append("## Version Comparison")
        lines.append("")
        old = report.old_version
        new = report.new_version
        lines.append("| | Old | New |")
        lines.append("|---|---|---|")
        lines.append(
            f"| **Version** | {old.version} | {new.version} |"
        )
        lines.append(
            f"| **Published** | {old.published_date}"
            f" | {new.published_date} |"
        )
        lines.append(
            f"| **SPL ID** | {old.spl_id} | {new.spl_id} |"
        )
        lines.append("")

        changed = [d for d in report.diffs if d.status == "changed"]
        added = [d for d in report.diffs if d.status == "added"]
        removed = [d for d in report.diffs if d.status == "removed"]
        unchanged = [d for d in report.diffs if d.status == "unchanged"]

        lines.append("## Summary")
        lines.append("")
        lines.append(f"- **Changed:** {len(changed)} section(s)")
        lines.append(f"- **Added:** {len(added)} section(s)")
        lines.append(f"- **Removed:** {len(removed)} section(s)")
        lines.append(f"- **Unchanged:** {len(unchanged)} section(s)")
        lines.append("")

        if changed:
            lines.append("## Changed Sections")
            lines.append("")
            for diff in changed:
                lines.append(self._format_diff(diff))

        if added:
            lines.append("## Added Sections")
            lines.append("")
            for diff in added:
                lines.append(f"### {diff.title} ({diff.code})")
                lines.append("")
                lines.append(diff.new_text or "")
                lines.append("")

        if removed:
            lines.append("## Removed Sections")
            lines.append("")
            for diff in removed:
                lines.append(f"### {diff.title} ({diff.code})")
                lines.append("")
                lines.append(diff.old_text or "")
                lines.append("")

        lines.append("---")
        lines.append("")
        lines.append("## Sign-Off")
        lines.append("")
        if report.signed_off:
            lines.append(f"**Reviewed by:** {report.signed_off_by}")
            lines.append(f"**Reviewed at:** {report.signed_off_at}")
        else:
            lines.append("**Status:** Pending review")
        lines.append("")

        return "\n".join(lines)

    def _format_diff(self, diff: SectionDiff) -> str:
        lines: list[str] = []
        lines.append(f"### {diff.title} ({diff.code})")
        lines.append("")
        if diff.unified_diff:
            lines.append("```diff")
            lines.append(diff.unified_diff)
            lines.append("```")
        lines.append("")
        return "\n".join(lines)

    def save(self, report: ChangeReport, markdown: str, output_dir: Path) -> Path:
        drug_dir = output_dir / report.drug.name.lower().replace(" ", "_")
        drug_dir.mkdir(parents=True, exist_ok=True)
        path = drug_dir / f"{report.id}.md"
        path.write_text(markdown, encoding="utf-8")
        return path
