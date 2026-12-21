# SPL-Sentinel

[![CI](https://github.com/duxmx/SPL-Sentinel/actions/workflows/ci.yml/badge.svg)](https://github.com/duxmx/SPL-Sentinel/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://docs.astral.sh/ruff/)

A CLI tool that monitors FDA DailyMed for drug label (SPL XML) changes, diffs them section-by-section, and produces reviewable Markdown reports with a full audit trail.

I built this as a mini quality system — specs, change control, automated tests, and human sign-off — the kind of rigor I'd want when tracking labeling changes in a regulated space. All data comes from the [FDA DailyMed public API](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm); this project is for educational use.

---

## Features

- **Drug watchlist** — search DailyMed by name and track specific products by SPL Set ID
- **Automatic polling** — detect new label versions and download the XML
- **Section-level diffing** — parse HL7 v3 SPL XML by LOINC code and produce unified diffs
- **Markdown reports** — generated per-drug, showing exactly what changed between versions
- **Sign-off workflow** — reports stay "pending" until explicitly reviewed
- **Audit trail** — every action (WATCH, POLL, DOWNLOAD, DIFF, SIGNOFF, UNWATCH) is logged with timestamps
- **Colorized output** — semantic color in the terminal, automatically stripped when piped or redirected
- **Zero external dependencies** at runtime beyond `click` — everything else is stdlib

---

## Demo

Watching a drug, detecting a new label version, and generating a change report:

<p align="center">
  <img src="docs/assets/demo.gif" alt="SPL-Sentinel CLI: init, watch, check, and reports" width="740">
</p>

### Reviewing a change report

`sentinel review` opens the generated Markdown report in a pager, then prompts for sign-off. Each changed section is shown as a unified diff keyed by its LOINC code:

<p align="center">
  <img src="docs/assets/screenshot-report.png" alt="A change report showing a unified diff of the Adverse Reactions section" width="660">
</p>

### Audit trail

Every action is recorded with a timestamp, so there's a defensible record of what was checked, when, and who signed off:

<p align="center">
  <img src="docs/assets/screenshot-audit.png" alt="The sentinel audit command showing a timestamped action log" width="724">
</p>

> The drug search results are live DailyMed data. The report contents shown above are illustrative sample text, not a verbatim FDA label excerpt.

---

## Installation

```bash
git clone https://github.com/duxmx/SPL-Sentinel.git
cd SPL-Sentinel
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

Requires **Python 3.11+**. The only runtime dependency is [`click`](https://click.palletsprojects.com/).

---

## Commands

| Command | Description |
|---|---|
| `sentinel init` | Create the SQLite database and default config |
| `sentinel watch <name>` | Search DailyMed and add a drug to the watchlist |
| `sentinel unwatch <set_id>` | Remove a drug from the watchlist |
| `sentinel list` | Show all watched drugs |
| `sentinel check` | Poll all watched drugs for new versions and generate diffs |
| `sentinel reports` | List reports pending review |
| `sentinel review <id>` | Display a report and optionally sign off |
| `sentinel audit` | View the full audit trail |

---

## Architecture

```
src/spl_sentinel/
├── cli.py          Click CLI — entry point, wires all modules together
├── config.py       Loads sentinel.toml with sensible defaults
├── dailymed.py     DailyMed v2 REST client (urllib, rate-limited)
├── db.py           SQLite with WAL mode, foreign keys, schema migrations
├── audit.py        Typed audit logger (POLL, DOWNLOAD, DIFF, SIGNOFF, …)
├── parser.py       HL7 v3 SPL XML parser with LOINC section mapping
├── diff.py         Section-level comparator producing unified diffs
├── report.py       Markdown report generator with sign-off tracking
└── models.py       Core dataclasses: Drug, SPLVersion, Section, SectionDiff, ChangeReport
```

### Data flow

```
DailyMed API  →  dailymed.py (fetch XML)
                      ↓
                 parser.py (extract sections by LOINC code)
                      ↓
                 diff.py (compare old ↔ new sections)
                      ↓
                 report.py (generate Markdown report)
                      ↓
                 db.py (store versions, reports, audit log)
```

---

## Testing

I maintain 56 tests covering every module — unit tests for each component, mocked HTTP for the API client, and a full end-to-end integration test:

```bash
# Run the test suite
pip install pytest pytest-cov ruff
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=spl_sentinel --cov-report=term-missing

# Lint and format check
ruff check src/ tests/
ruff format --check src/ tests/
```

```
tests/test_cli.py         7 tests — CLI command behavior via CliRunner
tests/test_dailymed.py   10 tests — API client with mocked HTTP responses
tests/test_db.py          15 tests — database CRUD, ordering, migrations
tests/test_diff.py         7 tests — section comparison and unified diffs
tests/test_integration.py  1 test  — full init → watch → check → review cycle
tests/test_parser.py       7 tests — HL7 v3 XML parsing and LOINC mapping
tests/test_report.py       8 tests — Markdown report structure and sign-off
```

CI runs on every push via GitHub Actions across Python 3.11, 3.12, and 3.13.

---

## Configuration

Create a `sentinel.toml` in your working directory to override defaults:

```toml
[database]
path = "sentinel.db"

[dailymed]
base_url = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
request_timeout = 30
poll_interval = 86400  # seconds between polls

[reports]
output_dir = "reports"
format = "markdown"

[audit]
reviewer_name = "Your Name"
```

All fields are optional — sensible defaults are used when the file is absent.

---

## Quality System

I maintain lightweight quality artifacts in [`docs/`](docs/):

| Document | Purpose |
|---|---|
| [SRS-001](docs/specs/SRS-001.md) | Software requirements spec — 30 functional requirements with test traceability |
| [CCL](docs/change_control/CCL.md) | Change control log — tracks every intentional design or scope change |

---

## Project Structure

```
SPL-Sentinel/
├── src/spl_sentinel/        # Application source (11 modules, ~1,100 LOC)
├── tests/                   # 56 tests across 7 test files
│   └── fixtures/            # Sample SPL XML for testing
├── docs/
│   ├── assets/              # Demo GIF and screenshots used in this README
│   ├── specs/               # Software requirements spec
│   └── change_control/      # Change control log
├── .github/workflows/       # CI pipeline (lint + test matrix)
├── pyproject.toml           # Build config (hatch), dependencies, tool settings
└── sentinel.toml            # Runtime config (user-created, gitignored)
```

---

## License

[MIT](LICENSE)
