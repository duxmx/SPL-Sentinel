from __future__ import annotations

from pathlib import Path

import pytest

from spl_sentinel.db import init_db

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_db(tmp_path):
    db_path = tmp_path / "test.db"
    conn = init_db(db_path)
    yield conn
    conn.close()


@pytest.fixture
def metformin_v1_xml():
    return (FIXTURES_DIR / "metformin_v1.xml").read_text(encoding="utf-8")


@pytest.fixture
def metformin_v2_xml():
    return (FIXTURES_DIR / "metformin_v2.xml").read_text(encoding="utf-8")
