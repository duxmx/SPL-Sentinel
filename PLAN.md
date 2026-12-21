# SPL-Sentinel — Architecture Plan

## Context

SPL-Sentinel is a Python bot that monitors FDA DailyMed for new versions of drug labels (SPL XML), compares versions section-by-section, and generates reviewable change reports with an audit trail. It's built as a mini quality system with specs, change control, tests, and human sign-off. Public data, educational use only.

### DailyMed API (confirmed via research)

**Base URL:** `https://dailymed.nlm.nih.gov/dailymed/services/v2/`  
**Auth:** None required. HTTPS only. GET only.  
**Pagination:** `pagesize` (max 100), `page` (1-based). Response metadata includes `total_elements`, `total_pages`, `next_page_url`.  
**Rate limits:** Undocumented; use conservative pacing (~1 req/sec), cache results, exponential backoff on 429/5xx.

**Key endpoints:**
| Endpoint | Purpose |
|---|---|
| `GET /spls.json?drug_name={name}` | Search labels by drug name |
| `GET /spls.json?published_date={YYYY-MM-DD}&published_date_comparison=gt` | Find labels published after a date |
| `GET /spls/{SETID}.xml` | Download full SPL XML (latest version) |
| `GET /spls/{SETID}/history.json` | Version history (version numbers + published dates) |
| `GET /spls/{SETID}/ndcs.json` | NDC codes for a setId |

**Data model:**
- **setId** — stable across all versions of the same label (our primary key for monitoring)
- **Document ID** (`<id>` in XML) — unique per version/submission
- **versionNumber** — incrementing integer per new submission
- **NDC** — identifies specific product/packaging (one setId → many NDCs)

### SPL XML Structure

HL7 v3 CDA-derived XML. Namespace: `urn:hl7-org:v3`.  
Path to sections: `document > component > structuredBody > component > section`.  
Each `<section>` has: `<code>` (LOINC), `<title>`, `<text>` (HTML-like content with `<paragraph>`, `<list>`, `<table>`, `<content styleCode="bold">`, etc.).  
Subsections nest as `section > component > section`.

**Key LOINC section codes:**
`34067-9` Indications, `34068-7` Dosage & Administration, `34070-3` Contraindications, `43685-7` Warnings & Precautions, `34084-4` Adverse Reactions, `34073-7` Drug Interactions, `34088-5` Overdosage, `34089-3` Description, `34090-1` Clinical Pharmacology, `34092-7` Clinical Studies, `34069-5` How Supplied, `34066-1` Boxed Warning, `42231-1` Medication Guide, and ~150 others.

---

## 1. Project Structure

```
SPL-Sentinel/
├── pyproject.toml              # Project metadata, dependencies, scripts
├── README.md                   # Project overview
├── LICENSE                     # MIT
├── .gitignore
├── sentinel.toml.example       # Example configuration
│
├── src/
│   └── spl_sentinel/
│       ├── __init__.py         # Package version
│       ├── __main__.py         # python -m spl_sentinel entry point
│       ├── cli.py              # Click CLI commands
│       ├── config.py           # Load/validate TOML config
│       ├── db.py               # SQLite schema, migrations, connection
│       ├── dailymed.py         # DailyMed REST API client
│       ├── parser.py           # SPL XML → structured Python objects
│       ├── diff.py             # Section-by-section comparison engine
│       ├── report.py           # Markdown/HTML change report generation
│       ├── audit.py            # Audit trail logger
│       └── models.py           # Dataclasses for Drug, SPLVersion, Section, etc.
│
├── tests/
│   ├── conftest.py             # Shared fixtures (tmp DB, sample XML)
│   ├── fixtures/               # Sample SPL XML files for testing
│   │   ├── metformin_v1.xml
│   │   └── metformin_v2.xml
│   ├── test_dailymed.py        # API client tests (mocked HTTP)
│   ├── test_parser.py          # XML parsing tests
│   ├── test_diff.py            # Diff engine tests
│   ├── test_report.py          # Report generation tests
│   ├── test_db.py              # Database operation tests
│   └── test_cli.py             # CLI integration tests
│
├── docs/
│   ├── specs/
│   │   └── SRS-001.md          # Software Requirements Specification
│   └── change_control/
│       └── CCL.md              # Change Control Log
│
└── reports/                    # Generated reports (gitignored, local only)
```

## 2. Core Modules

### 2.1 `models.py` — Data Structures

```python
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
    xml_hash: str  # SHA-256 of raw XML

@dataclass
class Section:
    code: str       # LOINC code (e.g., "34067-9" = Indications)
    title: str      # Human-readable title
    text: str       # Cleaned text content (HTML tags stripped)
    raw_xml: str    # Original XML fragment

@dataclass
class SectionDiff:
    code: str
    title: str
    status: Literal["added", "removed", "changed", "unchanged"]
    old_text: str | None
    new_text: str | None
    unified_diff: str | None  # unified diff output

@dataclass
class ChangeReport:
    id: str                     # UUID
    drug: Drug
    old_version: SPLVersion
    new_version: SPLVersion
    diffs: list[SectionDiff]
    generated_at: datetime
    signed_off: bool = False
    signed_off_by: str | None = None
    signed_off_at: datetime | None = None
```

### 2.2 `dailymed.py` — DailyMed API Client

```python
class DailyMedClient:
    BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"

    def search_drugs(self, name: str) -> list[dict]
        # GET /v2/spls.json?drug_name={name}

    def get_spl_history(self, set_id: str) -> list[SPLVersion]
        # GET /v2/spls/{set_id}/history.json → version list

    def get_spl_xml(self, set_id: str) -> str
        # GET /v2/spls/{set_id}.xml → raw SPL XML (latest)

    def download_version_zip(self, set_id: str, version: int) -> bytes
        # GET /dailymed/getFile.cfm?type=zip&setid={set_id}&version={version}
        # For fetching specific historical versions

    def get_latest_version(self, set_id: str) -> SPLVersion
        # get_spl_history → sort by version number → return latest
```

**Dependencies:** `urllib.request` (stdlib) or `httpx` (external, for async future). Start with `urllib.request` to keep deps minimal.

### 2.3 `parser.py` — SPL XML Parser

```python
class SPLParser:
    LOINC_MAP: dict[str, str]  # code → human-readable name

    def parse(self, xml_content: str) -> list[Section]
        # Parse XML → extract all <section> elements
        # Map <code> to LOINC name, extract <text>, clean HTML

    def _extract_sections(self, root: Element) -> list[Section]
        # Walk <component>/<structuredBody>/<component>/<section>

    def _clean_text(self, text_element: Element) -> str
        # Strip HTML-like tags, normalize whitespace
```

**Dependencies:** `xml.etree.ElementTree` (stdlib)

### 2.4 `diff.py` — Section Diff Engine

```python
class SPLDiffer:
    def compare(self, old: list[Section], new: list[Section]) -> list[SectionDiff]
        # Match sections by LOINC code
        # Detect added/removed/changed/unchanged
        # Generate unified diffs for changed sections

    def _diff_text(self, old_text: str, new_text: str) -> str
        # difflib.unified_diff on cleaned text
```

**Dependencies:** `difflib` (stdlib)

### 2.5 `report.py` — Report Generator

```python
class ReportGenerator:
    def generate_markdown(self, report: ChangeReport) -> str
        # Structured Markdown with:
        # - Header (drug name, versions, dates)
        # - Summary (sections changed/added/removed counts)
        # - Per-section diffs with before/after
        # - Sign-off block

    def generate_html(self, report: ChangeReport) -> str
        # HTML version with side-by-side diff styling
        # (optional, phase 2)

    def save(self, report: ChangeReport, output_dir: Path) -> Path
        # Write to reports/{drug_name}/{report_id}.md
```

### 2.6 `db.py` — SQLite Database

```python
def init_db(db_path: Path) -> Connection
def migrate(conn: Connection) -> None

# CRUD operations
def add_to_watchlist(conn, drug: Drug) -> None
def get_watchlist(conn) -> list[Drug]
def remove_from_watchlist(conn, set_id: str) -> None

def save_version(conn, version: SPLVersion, xml: str) -> None
def get_latest_stored_version(conn, set_id: str) -> SPLVersion | None
def get_stored_xml(conn, spl_id: str) -> str | None

def save_report(conn, report: ChangeReport) -> None
def get_pending_reports(conn) -> list[ChangeReport]
def sign_off_report(conn, report_id: str, reviewer: str) -> None

def log_audit(conn, action: str, detail: str) -> None
def get_audit_log(conn, since: datetime | None = None) -> list[dict]
```

### 2.7 `audit.py` — Audit Trail

```python
class AuditLogger:
    def __init__(self, conn: Connection)

    def log(self, action: str, detail: str) -> None
        # Insert into audit_log with UTC timestamp

    # Predefined actions:
    def log_poll(self, set_id: str, found_new: bool) -> None
    def log_download(self, spl_id: str) -> None
    def log_diff(self, report_id: str) -> None
    def log_signoff(self, report_id: str, reviewer: str) -> None
```

### 2.8 `cli.py` — Command Line Interface

```python
@click.group()
def cli(): ...

@cli.command()
def init()
    # Initialize DB and config file

@cli.command()
@click.argument("name")
def watch(name)
    # Search DailyMed, pick drug, add to watchlist

@cli.command()
@click.argument("set_id")
def unwatch(set_id)
    # Remove from watchlist

@cli.command()
def list()
    # Show watchlist with last-checked dates

@cli.command()
def check()
    # Poll all watchlist drugs, download new versions, generate diffs

@cli.command()
def reports()
    # List pending (unsigned) change reports

@cli.command()
@click.argument("report_id")
def review(report_id)
    # Display report, prompt for sign-off

@cli.command()
def audit()
    # Show audit trail
```

---

## 3. Database Schema

```sql
CREATE TABLE watchlist (
    set_id      TEXT PRIMARY KEY,
    drug_name   TEXT NOT NULL,
    ndc         TEXT,
    added_at    TEXT NOT NULL DEFAULT (datetime('now')),
    last_checked TEXT
);

CREATE TABLE spl_versions (
    spl_id          TEXT PRIMARY KEY,
    set_id          TEXT NOT NULL REFERENCES watchlist(set_id),
    version_number  INTEGER NOT NULL,
    published_date  TEXT NOT NULL,
    title           TEXT NOT NULL,
    xml_hash        TEXT NOT NULL,
    xml_content     TEXT NOT NULL,  -- full XML stored for reproducibility
    downloaded_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE change_reports (
    report_id       TEXT PRIMARY KEY,
    set_id          TEXT NOT NULL REFERENCES watchlist(set_id),
    old_spl_id      TEXT NOT NULL REFERENCES spl_versions(spl_id),
    new_spl_id      TEXT NOT NULL REFERENCES spl_versions(spl_id),
    diff_json       TEXT NOT NULL,  -- JSON serialized list[SectionDiff]
    report_markdown TEXT NOT NULL,
    generated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    signed_off      INTEGER NOT NULL DEFAULT 0,
    signed_off_by   TEXT,
    signed_off_at   TEXT
);

CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now')),
    action      TEXT NOT NULL,  -- POLL, DOWNLOAD, DIFF, SIGNOFF, WATCH, UNWATCH
    detail      TEXT NOT NULL
);
```

---

## 4. Workflow

```
1. User: `sentinel watch "metformin"`
   → Search DailyMed API for "metformin"
   → Show matching drugs, user picks one
   → Add set_id to watchlist
   → Download current version as baseline
   → Audit: WATCH

2. User: `sentinel check`  (or cron job)
   → For each drug in watchlist:
     a. Query DailyMed for latest version
     b. Compare against last stored version (by version number or xml_hash)
     c. If new version found:
        - Download XML
        - Parse old + new with SPLParser
        - Run SPLDiffer.compare()
        - Generate ChangeReport
        - Save report to DB + filesystem
        - Audit: POLL (found_new=true), DOWNLOAD, DIFF
     d. If no change:
        - Audit: POLL (found_new=false)
     e. Update last_checked timestamp

3. User: `sentinel reports`
   → List all unsigned reports with summary stats

4. User: `sentinel review {report_id}`
   → Display full Markdown report in terminal (via pager)
   → Prompt: "Sign off? [y/n]"
   → If yes: record sign-off with reviewer name + timestamp
   → Audit: SIGNOFF
```

---

## 5. Quality System Artifacts

### `docs/specs/SRS-001.md`
Software Requirements Specification covering:
- Functional requirements (FR-001 through FR-xxx) mapping to each feature
- Traceability to test cases
- Acceptance criteria

### `docs/change_control/CCL.md`
Change Control Log — a Markdown table tracking every intentional change:
| CCL# | Date | Description | Spec Ref | Approved By |
Entries added with each PR that changes behavior.

### Test Evidence
- pytest produces JUnit XML (`pytest --junitxml=reports/test-results.xml`)
- Coverage report (`pytest --cov=spl_sentinel`)
- Both gitignored but generated in CI

---

## 6. Configuration — `sentinel.toml`

```toml
[database]
path = "sentinel.db"            # SQLite file location

[dailymed]
base_url = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
request_timeout = 30            # seconds
poll_interval = 86400           # seconds between checks (default: daily)

[reports]
output_dir = "reports"          # where Markdown reports are written
format = "markdown"             # "markdown" or "html"

[audit]
reviewer_name = ""              # default reviewer for sign-offs
```

---

## 7. Dependencies

**Runtime (minimal):**
- `click` — CLI framework
- `tomli` — TOML parsing (stdlib in 3.11+ as `tomllib`)
- Everything else stdlib: `xml.etree.ElementTree`, `sqlite3`, `difflib`, `urllib.request`, `hashlib`, `json`, `uuid`, `dataclasses`, `pathlib`

**Dev:**
- `pytest`
- `pytest-cov`
- `responses` or `respx` — HTTP mocking for DailyMed tests
- `ruff` — linting/formatting

---

## 8. Build Order (Implementation Phases)

### Phase 1: Foundation
1. `pyproject.toml` + project scaffolding + `.gitignore`
2. `models.py` — all dataclasses
3. `config.py` — TOML loading
4. `db.py` — schema creation, all CRUD ops
5. `audit.py` — audit logger
6. Tests for db + audit

### Phase 2: Core Pipeline
7. `dailymed.py` — API client with real HTTP calls
8. `parser.py` — SPL XML parsing + LOINC section mapping
9. `diff.py` — section-level comparison
10. Tests for each (mocked HTTP for dailymed, fixture XML for parser/diff)

### Phase 3: Output + CLI
11. `report.py` — Markdown report generation
12. `cli.py` — all commands wired together
13. `__main__.py` — entry point
14. End-to-end integration tests

### Phase 4: Quality System
15. `docs/specs/SRS-001.md` — requirements spec
16. `docs/change_control/CCL.md` — initial change control entry
17. CI config (GitHub Actions) — test + lint on push

---

## 9. Verification

After each phase:
- `pytest` passes with no failures
- `ruff check src/` clean
- Manual smoke test:
  - `sentinel init` → creates DB
  - `sentinel watch "metformin"` → adds drug
  - `sentinel check` → detects current version, stores baseline
  - (wait for new version, or use fixtures to simulate)
  - `sentinel reports` → lists reports
  - `sentinel review <id>` → shows diff, sign-off works
  - `sentinel audit` → shows all logged actions
