from __future__ import annotations

import sqlite3

import pytest
from click.testing import CliRunner

import spl_sentinel.cli as cli_module
from spl_sentinel.cli import cli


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

    @pytest.mark.parametrize("command", [["init"], ["list"], ["reports"], ["audit"]])
    def test_command_closes_its_database_connection(
        self, command, tmp_path, monkeypatch
    ):
        """Connections used to leak until interpreter exit, so the WAL was
        never checkpointed."""
        monkeypatch.chdir(tmp_path)
        self.runner.invoke(cli, ["init"])

        opened: list[sqlite3.Connection] = []
        real_init_db = cli_module.init_db

        def tracking_init_db(path):
            conn = real_init_db(path)
            opened.append(conn)
            return conn

        monkeypatch.setattr(cli_module, "init_db", tracking_init_db)

        result = self.runner.invoke(cli, command)
        assert result.exit_code == 0
        assert opened, "expected the command to open a database connection"

        for conn in opened:
            with pytest.raises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")
