from __future__ import annotations

import uuid
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import click

from spl_sentinel.audit import AuditLogger
from spl_sentinel.config import load_config
from spl_sentinel.dailymed import DailyMedClient, DailyMedError
from spl_sentinel.db import (
    add_to_watchlist,
    get_audit_log,
    get_latest_stored_version,
    get_pending_reports,
    get_report_markdown,
    get_stored_xml,
    get_watchlist,
    init_db,
    remove_from_watchlist,
    save_report,
    save_version,
    sign_off_report,
)
from spl_sentinel.diff import SPLDiffer
from spl_sentinel.models import ChangeReport, Drug
from spl_sentinel.parser import SPLParser
from spl_sentinel.report import ReportGenerator


def _fit(text: str, width: int) -> str:
    """Pad or ellipsize text so table columns stay aligned."""
    text = text or ""
    if len(text) > width:
        return text[: width - 1] + "\u2026"
    return f"{text:<{width}}"


def _fmt_timestamp(raw: str) -> str:
    """Render a stored ISO timestamp as 'YYYY-MM-DD HH:MM'."""
    try:
        return datetime.fromisoformat(raw).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return raw


_ACTION_COLORS = {
    "WATCH": "green",
    "UNWATCH": "red",
    "POLL": "blue",
    "DOWNLOAD": "cyan",
    "DIFF": "magenta",
    "SIGNOFF": "green",
}


def _get_context() -> tuple:
    cfg = load_config()
    db_path = Path(cfg.database.path)
    conn = init_db(db_path)

    # Hand the connection's lifetime to Click, which closes the context when
    # the command returns or raises. Without this each invocation leaked it
    # until interpreter exit, leaving the WAL un-checkpointed.
    ctx = click.get_current_context(silent=True)
    if ctx is not None:
        ctx.call_on_close(conn.close)

    audit = AuditLogger(conn)
    client = DailyMedClient(
        base_url=cfg.dailymed.base_url,
        timeout=cfg.dailymed.request_timeout,
    )
    return cfg, conn, audit, client


@click.group()
@click.version_option(package_name="spl-sentinel")
def cli() -> None:
    """SPL-Sentinel: Monitor FDA drug label changes."""


@cli.command()
def init() -> None:
    """Initialize the database and create a default config."""
    cfg = load_config()
    db_path = Path(cfg.database.path)
    with closing(init_db(db_path)):
        click.secho(f"Database initialized at {db_path}", fg="green")

    config_path = Path("sentinel.toml")
    if not config_path.exists():
        import shutil

        example = Path(__file__).parent.parent.parent / "sentinel.toml.example"
        if example.exists():
            shutil.copy(example, config_path)
            click.secho(f"Config created at {config_path}", fg="green")


@cli.command()
@click.argument("name")
@click.option(
    "--baseline-version",
    type=int,
    default=None,
    help="Store this archived version as the baseline instead of the current "
    "one, so the next check diffs against it.",
)
def watch(name: str, baseline_version: int | None) -> None:
    """Add a drug to the watchlist by searching DailyMed."""
    cfg, conn, audit, client = _get_context()

    click.echo(f"Searching DailyMed for '{name}'...")
    try:
        results = client.search_drugs(name)
    except DailyMedError as e:
        raise click.ClickException(str(e))

    if not results:
        raise click.ClickException(f"No results found for '{name}'")

    for i, r in enumerate(results[:10], 1):
        title = r.get("title", "Unknown")
        set_id = r.get("setid", "")
        num = click.style(f"{i:>3}.", fg="cyan")
        click.echo(f"{num} {title} {click.style(f'[{set_id}]', dim=True)}")

    choice = click.prompt("Select a drug", type=int, default=1)
    if choice < 1 or choice > min(len(results), 10):
        raise click.ClickException("Invalid selection")

    selected = results[choice - 1]
    set_id = selected["setid"]
    drug_name = selected.get("title", name)

    drug = Drug(set_id=set_id, name=drug_name)
    add_to_watchlist(conn, drug)
    audit.log_watch(set_id, drug_name)

    click.secho(f"Added '{drug_name}' to watchlist.", fg="green")
    click.echo("Downloading baseline version...")

    try:
        history = client.get_spl_history(set_id)
        if not history:
            click.secho("No versions published for this label.", fg="yellow")
            return

        baseline = history[-1]
        if baseline_version is not None:
            matches = [v for v in history if v.version == baseline_version]
            if not matches:
                available = ", ".join(str(v.version) for v in history)
                raise click.ClickException(
                    f"Version {baseline_version} not in this label's history "
                    f"(available: {available})"
                )
            baseline = matches[0]

        xml = client.get_spl_xml(
            set_id, version=None if baseline is history[-1] else baseline.version
        )
        baseline.xml_hash = sha256(xml.encode()).hexdigest()
        save_version(conn, baseline, xml)
        audit.log_download(baseline.spl_id)
        click.secho(f"Baseline version {baseline.version} stored.", fg="green")
    except DailyMedError as e:
        click.secho(f"Warning: could not download baseline: {e}", fg="yellow", err=True)


@cli.command()
@click.argument("set_id")
def unwatch(set_id: str) -> None:
    """Remove a drug from the watchlist by set_id."""
    cfg, conn, audit, _ = _get_context()

    if remove_from_watchlist(conn, set_id):
        audit.log_unwatch(set_id)
        click.secho(f"Removed {set_id} from watchlist.", fg="green")
    else:
        click.secho(f"Set ID {set_id} not found in watchlist.", fg="yellow")


@cli.command("list")
def list_drugs() -> None:
    """Show the current watchlist."""
    cfg, conn, _, _ = _get_context()
    drugs = get_watchlist(conn)

    if not drugs:
        click.echo("Watchlist is empty. Use 'sentinel watch <name>' to add a drug.")
        return

    click.secho(f"{'Drug Name':<52} {'Set ID':<38} {'NDC'}", bold=True)
    click.secho("-" * 100, dim=True)
    for d in drugs:
        set_id = click.style(_fit(d.set_id, 38), fg="cyan")
        click.echo(f"{_fit(d.name, 52)} {set_id} {d.ndc or ''}")


@cli.command()
def check() -> None:
    """Poll all watchlist drugs for new versions."""
    cfg, conn, audit, client = _get_context()
    drugs = get_watchlist(conn)

    if not drugs:
        click.echo("Watchlist is empty.")
        return

    parser = SPLParser()
    differ = SPLDiffer()
    reporter = ReportGenerator()
    output_dir = Path(cfg.reports.output_dir)

    for drug in drugs:
        click.secho(f"Checking {drug.name}...", bold=True)
        try:
            latest_remote = client.get_latest_version(drug.set_id)
        except DailyMedError as e:
            click.secho(f"  Error: {e}", fg="red", err=True)
            audit.log_poll(drug.set_id, found_new=False)
            continue

        if latest_remote is None:
            click.secho("  No versions found on DailyMed.", fg="yellow")
            audit.log_poll(drug.set_id, found_new=False)
            continue

        stored = get_latest_stored_version(conn, drug.set_id)

        if stored and stored.version >= latest_remote.version:
            click.secho(f"  Up to date (version {stored.version}).", dim=True)
            audit.log_poll(drug.set_id, found_new=False)
            continue

        click.secho(
            f"  New version {latest_remote.version} found!", fg="yellow", bold=True
        )
        audit.log_poll(drug.set_id, found_new=True)

        xml_new = client.get_spl_xml(drug.set_id)
        latest_remote.xml_hash = sha256(xml_new.encode()).hexdigest()
        save_version(conn, latest_remote, xml_new)
        audit.log_download(latest_remote.spl_id)

        if stored:
            xml_old = get_stored_xml(conn, stored.spl_id)
            if xml_old:
                old_sections = parser.parse(xml_old)
                new_sections = parser.parse(xml_new)
                diffs = differ.compare(old_sections, new_sections)

                report = ChangeReport(
                    id=str(uuid.uuid4()),
                    drug=drug,
                    old_version=stored,
                    new_version=latest_remote,
                    diffs=diffs,
                    generated_at=datetime.utcnow(),
                )
                markdown = reporter.generate_markdown(report)
                save_report(conn, report, markdown)
                reporter.save(report, markdown, output_dir)
                audit.log_diff(report.id)
                click.secho(f"  Report generated: {report.id}", fg="green")
        else:
            click.secho(
                "  No previous version to compare — stored as baseline.", dim=True
            )


@cli.command()
def reports() -> None:
    """List pending (unsigned) change reports."""
    cfg, conn, _, _ = _get_context()
    pending = get_pending_reports(conn)

    if not pending:
        click.echo("No pending reports.")
        return

    click.secho(f"{'Report ID':<38} {'Drug':<38} {'Generated'}", bold=True)
    click.secho("-" * 100, dim=True)
    for r in pending:
        report_id = click.style(_fit(r["report_id"], 38), fg="cyan")
        generated = click.style(_fmt_timestamp(r["generated_at"]), dim=True)
        click.echo(f"{report_id} {_fit(r['drug_name'], 38)} {generated}")


@cli.command()
@click.argument("report_id")
def review(report_id: str) -> None:
    """Display a report and optionally sign it off."""
    cfg, conn, audit, _ = _get_context()

    markdown = get_report_markdown(conn, report_id)
    if markdown is None:
        raise click.ClickException(f"Report {report_id} not found.")

    click.echo_via_pager(markdown)

    reviewer = cfg.audit.reviewer_name or click.prompt("Reviewer name")
    if click.confirm("Sign off on this report?"):
        if sign_off_report(conn, report_id, reviewer):
            audit.log_signoff(report_id, reviewer)
            click.secho("Report signed off.", fg="green", bold=True)
        else:
            click.secho("Report was already signed off.", fg="yellow")


@cli.command("audit")
def show_audit() -> None:
    """Show the audit trail."""
    cfg, conn, _, _ = _get_context()
    entries = get_audit_log(conn)

    if not entries:
        click.echo("No audit entries.")
        return

    click.secho(f"{'Timestamp':<22} {'Action':<12} {'Detail'}", bold=True)
    click.secho("-" * 80, dim=True)
    for e in entries:
        timestamp = click.style(f"{e['timestamp']:<22}", dim=True)
        action = click.style(
            f"{e['action']:<12}", fg=_ACTION_COLORS.get(e["action"], "white")
        )
        click.echo(f"{timestamp} {action} {e['detail']}")
