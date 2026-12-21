from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from spl_sentinel.dailymed import DailyMedClient, DailyMedError, _parse_dailymed_date


def _mock_response(body: str | bytes, status: int = 200):
    if isinstance(body, str):
        body = body.encode()
    resp = MagicMock()
    resp.read.return_value = body
    resp.status = status
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    return resp


class TestParseDailyMedDate:
    def test_mon_dd_yyyy(self):
        d = _parse_dailymed_date("Dec 17, 2026")
        assert d.year == 2026
        assert d.month == 12
        assert d.day == 17

    def test_iso_format(self):
        d = _parse_dailymed_date("2024-01-15")
        assert d.year == 2024
        assert d.month == 1
        assert d.day == 15

    def test_invalid_raises(self):
        with pytest.raises(ValueError, match="unrecognized"):
            _parse_dailymed_date("not-a-date")


class TestDailyMedClient:
    def setup_method(self):
        self.client = DailyMedClient(timeout=5)
        self.client._last_request = 0

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_search_drugs(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            json.dumps(
                {"data": [{"setid": "abc-123", "title": "Metformin HCl"}]}
            )
        )
        results = self.client.search_drugs("metformin")
        assert len(results) == 1
        assert results[0]["setid"] == "abc-123"

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_search_drugs_empty(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            json.dumps({"data": []})
        )
        results = self.client.search_drugs("nonexistent")
        assert results == []

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_get_spl_history(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            json.dumps(
                {
                    "data": {
                        "spl": {
                            "title": "Metformin HCl",
                            "setid": "abc-123",
                        },
                        "history": [
                            {
                                "spl_version": 1,
                                "published_date": "Jan 01, 2024",
                            },
                            {
                                "spl_version": 2,
                                "published_date": "Jun 01, 2024",
                            },
                        ],
                    }
                }
            )
        )
        versions = self.client.get_spl_history("abc-123")
        assert len(versions) == 2
        assert versions[0].version == 1
        assert versions[1].version == 2
        assert versions[0].title == "Metformin HCl"

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_get_spl_xml(self, mock_urlopen):
        xml_content = '<?xml version="1.0"?><document/>'
        mock_urlopen.return_value = _mock_response(xml_content)
        result = self.client.get_spl_xml("abc-123")
        assert result == xml_content

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_http_error_raises(self, mock_urlopen):
        import urllib.error

        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="http://test",
            code=404,
            msg="Not Found",
            hdrs=None,
            fp=None,
        )
        with pytest.raises(DailyMedError, match="404"):
            self.client.search_drugs("test")

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_get_latest_version(self, mock_urlopen):
        history_resp = _mock_response(
            json.dumps(
                {
                    "data": {
                        "spl": {"title": "v1", "setid": "abc-123"},
                        "history": [
                            {
                                "spl_version": 1,
                                "published_date": "Jan 01, 2024",
                            }
                        ],
                    }
                }
            )
        )
        xml_resp = _mock_response("<document/>")
        mock_urlopen.side_effect = [history_resp, xml_resp]

        latest = self.client.get_latest_version("abc-123")
        assert latest is not None
        assert latest.version == 1
        assert latest.xml_hash != ""

    @patch("spl_sentinel.dailymed.urllib.request.urlopen")
    def test_get_labels_since(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            json.dumps(
                {"data": [{"setid": "new-1", "title": "New Drug"}]}
            )
        )
        from datetime import date

        results = self.client.get_labels_since(date(2024, 1, 1))
        assert len(results) == 1
