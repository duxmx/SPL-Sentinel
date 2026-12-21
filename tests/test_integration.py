from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from spl_sentinel.cli import cli

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _mock_response(body: str | bytes, status: int = 200):
    if isinstance(body, str):
        body = body.encode()
    resp = MagicMock()
    resp.read.return_value = body
    resp.status = status
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    return resp


class TestEndToEnd:
    """Full workflow: init -> watch -> check -> reports -> review -> audit."""

    def test_full_cycle(self, tmp_path, monkeypatch):
        runner = CliRunner()
        v1_xml = (FIXTURES_DIR / "metformin_v1.xml").read_text(encoding="utf-8")
        v2_xml = (FIXTURES_DIR / "metformin_v2.xml").read_text(encoding="utf-8")

        monkeypatch.chdir(tmp_path)
        if True:
            # 1. Init
            result = runner.invoke(cli, ["init"])
            assert result.exit_code == 0
            assert "Database initialized" in result.output

            # 2. Watch — mock DailyMed search + XML download
            search_resp = _mock_response(
                json.dumps(
                    {
                        "data": [
                            {
                                "setid": "abc-123",
                                "title": "METFORMIN HYDROCHLORIDE tablet",
                            }
                        ]
                    }
                )
            )
            history_resp = _mock_response(
                json.dumps(
                    {
                        "data": [
                            {
                                "spl_id": "spl-v1",
                                "spl_version": "1",
                                "published_date": "2024-01-01",
                                "title": "METFORMIN v1",
                            }
                        ]
                    }
                )
            )
            xml_resp = _mock_response(v1_xml)

            with patch("spl_sentinel.dailymed.urllib.request.urlopen") as mock_urlopen:
                mock_urlopen.side_effect = [
                    search_resp,
                    xml_resp,
                    history_resp,
                    xml_resp,
                ]
                result = runner.invoke(cli, ["watch", "metformin"], input="1\n")
                assert result.exit_code == 0
                assert "Added" in result.output

            # 3. List
            result = runner.invoke(cli, ["list"])
            assert result.exit_code == 0
            assert "METFORMIN" in result.output

            # 4. Check — simulate new version found
            history_resp_v2 = _mock_response(
                json.dumps(
                    {
                        "data": [
                            {
                                "spl_id": "spl-v1",
                                "spl_version": "1",
                                "published_date": "2024-01-01",
                                "title": "METFORMIN v1",
                            },
                            {
                                "spl_id": "spl-v2",
                                "spl_version": "2",
                                "published_date": "2024-06-01",
                                "title": "METFORMIN v2",
                            },
                        ]
                    }
                )
            )
            xml_v2_resp = _mock_response(v2_xml)

            with patch("spl_sentinel.dailymed.urllib.request.urlopen") as mock_urlopen:
                mock_urlopen.side_effect = [
                    history_resp_v2,
                    xml_v2_resp,
                    xml_v2_resp,
                ]
                result = runner.invoke(cli, ["check"])
                assert result.exit_code == 0
                assert "New version" in result.output
                assert "Report generated" in result.output

            # 5. Reports — should show one pending
            result = runner.invoke(cli, ["reports"])
            assert result.exit_code == 0
            assert "METFORMIN" in result.output

            # Extract report ID from output
            lines = result.output.strip().split("\n")
            report_line = [l for l in lines if "METFORMIN" in l][0]
            report_id = report_line.split()[0]

            # 6. Review + sign off
            result = runner.invoke(
                cli,
                ["review", report_id],
                input="Reviewer\ny\n",
            )
            assert result.exit_code == 0
            assert "signed off" in result.output.lower()

            # 7. Reports — should be empty now
            result = runner.invoke(cli, ["reports"])
            assert result.exit_code == 0
            assert "No pending" in result.output

            # 8. Audit — should show full trail
            result = runner.invoke(cli, ["audit"])
            assert result.exit_code == 0
            assert "WATCH" in result.output
            assert "DOWNLOAD" in result.output
            assert "POLL" in result.output
            assert "DIFF" in result.output
            assert "SIGNOFF" in result.output
