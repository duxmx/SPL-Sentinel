# Change Control Log

**Project:** SPL-Sentinel

I use this log to track every intentional change to the system against the requirements spec.

| CCL# | Date | Description | Spec Ref | Change | Approved By |
|---|---|---|---|---|---|
| CCL-001 | 2026-12-20 | Initial implementation: I built the project scaffolding, all core modules, CLI, tests, and quality system docs. | SRS-001 (all FRs) | [#1](https://github.com/duxmx/SPL-Sentinel/pull/1) | — |
| CCL-002 | 2026-12-21 | Hardening: I added the MIT license, an end-to-end integration test, and coverage plus format checks in CI. | SRS-001 (verification) | [#2](https://github.com/duxmx/SPL-Sentinel/pull/2) | — |
| CCL-003 | 2026-12-21 | DailyMed client correction: I removed the `Accept: application/xml` header that triggered HTTP 406, reworked history parsing for the API's nested `data.spl` / `data.history[]` shape, and added support for its `Mon DD, YYYY` dates. | SRS-001 (FRs covering DailyMed retrieval) | [#3](https://github.com/duxmx/SPL-Sentinel/pull/3) | — |
| CCL-004 | 2026-12-21 | CLI presentation: I colorized command output, restored a green CI pipeline, and extended `ruff check` to the test suite. | SRS-001 (CLI output FRs) | [#4](https://github.com/duxmx/SPL-Sentinel/pull/4) | — |
| CCL-005 | 2026-12-21 | Documentation evidence: I replaced hand-drawn demo images with recordings captured from the real CLI, and fixed the column alignment and timestamp formatting those recordings exposed. | SRS-001 (CLI output FRs) | [#5](https://github.com/duxmx/SPL-Sentinel/pull/5) | — |
| CCL-006 | 2026-12-21 | Defect correction: section diffing keyed only on the LOINC code, so repeated codes collapsed and all but the last occurrence were dropped from comparison. Sections are now keyed by code, title and occurrence; regression tests added. Also closed leaked database connections and corrected the requirement count quoted in the README. | SRS-001 (diff engine FRs) | [#6](https://github.com/duxmx/SPL-Sentinel/pull/6) | — |
