from __future__ import annotations

import uuid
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
from spl_sentinel.models import ChangeReport, Drug, SPLVersion
from spl_sentinel.parser import SPLParser
from spl_sentinel.report import ReportGenerator


def _get_context() -> tuple:
    cfg = load_config()
    db_path = Path(cfg.database.path)
    conn = init_db(db_path)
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
    init_db(db_path)
    click.echo(f"Database initialized at {db_path}")

    config_path = Path("sentinel.toml")
    if not config_path.exists():
        import shutil
        example = Path(__file__).parent.parent.parent / "sentinel.toml.example"
        if example.exists():
            shutil.copy(example, config_path)
            click.echo(f"Config created at {config_path}")


@cli.command()
@click.argument("name")
def watch(name: str) -> None:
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
        click.echo(f"  {i}. {title} [{set_id}]")

    choice = click.prompt("Select a drug", type=int, default=1)
    if choice < 1 or choice > min(len(results), 10):
        raise click.ClickException("Invalid selection")

    selected = results[choice - 1]
    set_id = selected["setid"]
    drug_name = selected.get("title", name)

    drug = Drug(set_id=set_id, name=drug_name)
    add_to_watchlist(conn, drug)
    audit.log_watch(set_id, drug_name)

    click.echo(f"Added '{drug_name}' to watchlist.")
    click.echo("Downloading baseline version...")

    try:
        xml = client.get_spl_xml(set_id)
        history = client.get_spl_history(set_id)
        if history:
            latest = history[-1]
            latest.xml_hash = sha256(xml.encode()).hexdigest()
            save_version(conn, latest, xml)
            audit.log_download(latest.spl_id)
            click.echo(f"Baseline version {latest.version} stored.")
    except DailyMedError as e:
        click.echo(f"Warning: could not download baseline: {e}", err=True)


@cli.command()
@click.argument("set_id")
def unwatch(set_id: str) -> None:
    """Remove a drug from the watchlist by set_id."""
    cfg, conn, audit, _ = _get_context()

    if remove_from_watchlist(conn, set_id):
        audit.log_unwatch(set_id)
        click.echo(f"Removed {set_id} from watchlist.")
    else:
        click.echo(f"Set ID {set_id} not found in watchlist.")


@cli.command("list")
def list_drugs() -> None:
    """Show the current watchlist."""
    cfg, conn, _, _ = _get_context()
    drugs = get_watchlist(conn)

    if not drugs:
        click.echo("Watchlist is empty. Use 'sentinel watch <name>' to add a drug.")
        return

    click.echo(f"{'Drug Name':<40} {'Set ID':<40} {'NDC'}")
    click.echo("-" * 90)
    for d in drugs:
        click.echo(f"{d.name:<40} {d.set_id:<40} {d.ndc or ''}")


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
        click.echo(f"Checking {drug.name}...")
        try:
            latest_remote = client.get_latest_version(drug.set_id)
        except DailyMedError as e:
            click.echo(f"  Error: {e}", err=True)
            audit.log_poll(drug.set_id, found_new=False)
            continue

        if latest_remote is None:
            click.echo("  No versions found on DailyMed.")
            audit.log_poll(drug.set_id, found_new=False)
            continue

        stored = get_latest_stored_version(conn, drug.set_id)

        if stored and stored.version >= latest_remote.version:
            click.echo(f"  Up to date (version {stored.version}).")
            audit.log_poll(drug.set_id, found_new=False)
            continue

        click.echo(f"  New version {latest_remote.version} found!")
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
                click.echo(f"  Report generated: {report.id}")
        else:
            click.echo("  No previous version to compare — stored as baseline.")


@cli.command()
def reports() -> None:
    """List pending (unsigned) change reports."""
    cfg, conn, _, _ = _get_context()
    pending = get_pending_reports(conn)

    if not pending:
        click.echo("No pending reports.")
        return

    click.echo(f"{'Report ID':<38} {'Drug':<30} {'Generated'}")
    click.echo("-" * 90)
    for r in pending:
        click.echo(f"{r['report_id']:<38} {r['drug_name']:<30} {r['generated_at']}")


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
            click.echo("Report signed off.")
        else:
            click.echo("Report was already signed off.")


@cli.command("audit")
def show_audit() -> None:
    """Show the audit trail."""
    cfg, conn, _, _ = _get_context()
    entries = get_audit_log(conn)

    if not entries:
        click.echo("No audit entries.")
        return

    click.echo(f"{'Timestamp':<22} {'Action':<12} {'Detail'}")
    click.echo("-" * 80)
    for e in entries:
        click.echo(f"{e['timestamp']:<22} {e['action']:<12} {e['detail']}")
