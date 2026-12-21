from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CONFIG_NAME = "sentinel.toml"


@dataclass
class DatabaseConfig:
    path: str = "sentinel.db"


@dataclass
class DailyMedConfig:
    base_url: str = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
    request_timeout: int = 30
    poll_interval: int = 86400


@dataclass
class ReportsConfig:
    output_dir: str = "reports"
    format: str = "markdown"


@dataclass
class AuditConfig:
    reviewer_name: str = ""


@dataclass
class SentinelConfig:
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    dailymed: DailyMedConfig = field(default_factory=DailyMedConfig)
    reports: ReportsConfig = field(default_factory=ReportsConfig)
    audit: AuditConfig = field(default_factory=AuditConfig)


def load_config(path: Path | None = None) -> SentinelConfig:
    if path is None:
        path = Path(DEFAULT_CONFIG_NAME)

    if not path.exists():
        return SentinelConfig()

    with open(path, "rb") as f:
        raw = tomllib.load(f)

    cfg = SentinelConfig()

    if "database" in raw:
        cfg.database = DatabaseConfig(**raw["database"])
    if "dailymed" in raw:
        cfg.dailymed = DailyMedConfig(**raw["dailymed"])
    if "reports" in raw:
        cfg.reports = ReportsConfig(**raw["reports"])
    if "audit" in raw:
        cfg.audit = AuditConfig(**raw["audit"])

    return cfg
