from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime
from hashlib import sha256

from spl_sentinel.models import SPLVersion

# A label's SPL XML unpacks to a few hundred KB; this only guards against a
# hostile or corrupt archive, since the download is third-party input.
MAX_ARCHIVE_MEMBER_BYTES = 64 * 1024 * 1024


class DailyMedError(Exception):
    pass


def _parse_dailymed_date(raw: str) -> date:
    for fmt in ("%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognized date format: {raw}")


class DailyMedClient:
    BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
    ARCHIVE_URL = "https://dailymed.nlm.nih.gov/dailymed/getFile.cfm"

    def __init__(
        self,
        base_url: str | None = None,
        timeout: int = 30,
        archive_url: str | None = None,
    ) -> None:
        self._base_url = (base_url or self.BASE_URL).rstrip("/")
        self._archive_url = archive_url or self.ARCHIVE_URL
        self._timeout = timeout
        self._last_request: float = 0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)

    def _get_json(self, path: str, params: dict[str, str] | None = None) -> dict:
        url = f"{self._base_url}/{path}"
        if params:
            parts = (f"{k}={urllib.request.quote(str(v))}" for k, v in params.items())
            query = "&".join(parts)
            url = f"{url}?{query}"

        self._throttle()
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                self._last_request = time.monotonic()
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            raise DailyMedError(f"HTTP {e.code} from {url}") from e
        except urllib.error.URLError as e:
            raise DailyMedError(f"connection error: {e.reason}") from e

    def _get_xml(self, path: str) -> str:
        url = f"{self._base_url}/{path}"

        self._throttle()
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                self._last_request = time.monotonic()
                return resp.read().decode()
        except urllib.error.HTTPError as e:
            raise DailyMedError(f"HTTP {e.code} from {url}") from e
        except urllib.error.URLError as e:
            raise DailyMedError(f"connection error: {e.reason}") from e

    def search_drugs(self, name: str) -> list[dict]:
        data = self._get_json("spls.json", {"drug_name": name, "pagesize": "100"})
        return data.get("data", [])

    def get_spl_history(self, set_id: str) -> list[SPLVersion]:
        data = self._get_json(f"spls/{set_id}/history.json")
        inner = data.get("data", {})
        spl_info = inner.get("spl", {})
        title = spl_info.get("title", "")
        history_items = inner.get("history", [])

        versions = []
        for item in history_items:
            ver_num = int(item.get("spl_version", 0))
            pub_date = _parse_dailymed_date(item["published_date"])
            versions.append(
                SPLVersion(
                    spl_id=f"{set_id}-v{ver_num}",
                    set_id=set_id,
                    version=ver_num,
                    published_date=pub_date,
                    title=title,
                    xml_hash="",
                )
            )
        return sorted(versions, key=lambda v: v.version)

    def _get_archived_xml(self, set_id: str, version: int) -> str:
        """Fetch a superseded version's XML from the archive endpoint.

        The REST service only ever serves a label's current version and
        ignores a `version` parameter, so historical XML has to come from the
        download endpoint, which returns the whole submission as a ZIP.
        """
        query = urllib.parse.urlencode(
            {"type": "zip", "setid": set_id, "version": int(version)}
        )
        url = f"{self._archive_url}?{query}"

        self._throttle()
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                self._last_request = time.monotonic()
                payload = resp.read()
        except urllib.error.HTTPError as e:
            raise DailyMedError(f"HTTP {e.code} from {url}") from e
        except urllib.error.URLError as e:
            raise DailyMedError(f"connection error: {e.reason}") from e

        try:
            archive = zipfile.ZipFile(io.BytesIO(payload))
            members = [n for n in archive.namelist() if n.lower().endswith(".xml")]
            if not members:
                raise DailyMedError(
                    f"no SPL XML in archive for {set_id} version {version}"
                )
            member = archive.getinfo(members[0])
            if member.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                raise DailyMedError(
                    f"archived SPL for {set_id} version {version} is implausibly "
                    f"large ({member.file_size} bytes)"
                )
            return archive.read(member).decode("utf-8")
        except zipfile.BadZipFile as e:
            raise DailyMedError(
                f"archive for {set_id} version {version} is not a valid ZIP"
            ) from e

    def get_spl_xml(self, set_id: str, version: int | None = None) -> str:
        """Return a label's XML: the current version, or an archived one."""
        if version is None:
            return self._get_xml(f"spls/{set_id}.xml")
        return self._get_archived_xml(set_id, version)

    def get_latest_version(self, set_id: str) -> SPLVersion | None:
        history = self.get_spl_history(set_id)
        if not history:
            return None
        latest = history[-1]
        xml = self.get_spl_xml(set_id)
        latest.xml_hash = sha256(xml.encode()).hexdigest()
        return latest

    def get_labels_since(self, since: date) -> list[dict]:
        data = self._get_json(
            "spls.json",
            {
                "published_date": since.isoformat(),
                "published_date_comparison": "gt",
                "pagesize": "100",
            },
        )
        return data.get("data", [])
