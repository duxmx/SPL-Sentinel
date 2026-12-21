from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from spl_sentinel.cli import cli
from spl_sentinel.db import add_to_watchlist, init_db, save_version
from spl_sentinel.models import Drug, SPLVersion

from datetime import date


class TestCLI:
    def setup_method(self):
        self.runner = CliRunner()

    def test_version(self):
        result = self.runner.invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output

    def test_init_creates_db(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        result = self.runner.invoke(cli, ["init"])
        assert result.exit_code == 0
        assert "Database initialized" in result.output

    def test_list_empty(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        self.runner.invoke(cli, ["init"])
        result = self.runner.invoke(cli, ["list"])
        assert result.exit_code == 0
        assert "empty" in result.output.lower()

    def test_unwatch_missing(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        self.runner.invoke(cli, ["init"])
        result = self.runner.invoke(cli, ["unwatch", "nonexistent"])
        assert result.exit_code == 0
        assert "not found" in result.output.lower()

    def test_reports_empty(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        self.runner.invoke(cli, ["init"])
        result = self.runner.invoke(cli, ["reports"])
        assert result.exit_code == 0
        assert "No pending" in result.output

    def test_audit_empty(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        self.runner.invoke(cli, ["init"])
        result = self.runner.invoke(cli, ["audit"])
        assert result.exit_code == 0

    def test_review_missing_report(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        self.runner.invoke(cli, ["init"])
        result = self.runner.invoke(cli, ["review", "nonexistent-id"])
        assert result.exit_code != 0
        assert "not found" in result.output.lower()
