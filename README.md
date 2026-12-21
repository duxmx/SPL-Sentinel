# SPL-Sentinel

I built SPL-Sentinel to monitor FDA DailyMed for new versions of drug labels (SPL XML), compare them section-by-section, and generate reviewable change reports with a full audit trail. I designed it as a mini quality system with specs, change control, tests, and human sign-off — the kind of rigor I'd want in a regulated environment. All data is public FDA data; this is for educational use.

## What It Does

I watch specific drugs on DailyMed. When a new label version drops, I pull the XML, parse out every section by LOINC code, diff it against the previous version, and generate a Markdown report showing exactly what changed. Every action gets logged to an audit trail, and reports require explicit sign-off before they're considered reviewed.

## Quick Start

```bash
pip install -e .
sentinel init
sentinel watch "metformin"
sentinel check
sentinel reports
sentinel review <report-id>
sentinel audit
```

## Commands

| Command | What I Use It For |
|---|---|
| `sentinel init` | Set up the database and config file |
| `sentinel watch <name>` | Search DailyMed and add a drug to my watchlist |
| `sentinel unwatch <set_id>` | Remove a drug from the watchlist |
| `sentinel list` | See what I'm currently monitoring |
| `sentinel check` | Poll all watched drugs for new versions and generate diffs |
| `sentinel reports` | List pending reports that need my review |
| `sentinel review <id>` | Read a report and sign off on it |
| `sentinel audit` | View the full audit trail |

## Architecture

I kept dependencies minimal — just `click` for the CLI, everything else is stdlib:

- **models.py** — Core dataclasses: Drug, SPLVersion, Section, SectionDiff, ChangeReport
- **config.py** — Loads `sentinel.toml` with sensible defaults
- **db.py** — SQLite with WAL mode, foreign keys, schema versioning
- **audit.py** — Typed audit logger for POLL, DOWNLOAD, DIFF, SIGNOFF, WATCH, UNWATCH
- **dailymed.py** — DailyMed v2 REST client with rate limiting
- **parser.py** — HL7 v3 SPL XML parser with LOINC section mapping
- **diff.py** — Section-level comparison engine producing unified diffs
- **report.py** — Markdown report generator with sign-off tracking
- **cli.py** — Click CLI wiring everything together

## Testing

I wrote 52 tests covering every module — database CRUD, XML parsing, diffing, report generation, API client (mocked HTTP), and CLI integration:

```bash
pip install pytest pytest-cov ruff
pytest tests/ -v
ruff check src/
```

## Quality System

I maintain lightweight quality artifacts in `docs/`:

- **SRS-001** — Software requirements spec with traceability to test cases
- **CCL** — Change control log tracking every intentional change

## Configuration

Copy `sentinel.toml.example` to `sentinel.toml` and adjust as needed:

```toml
[database]
path = "sentinel.db"

[dailymed]
base_url = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
request_timeout = 30
poll_interval = 86400

[reports]
output_dir = "reports"
format = "markdown"

[audit]
reviewer_name = ""
```

## License

MIT
