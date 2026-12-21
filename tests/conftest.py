"""Test database: a disposable PostgreSQL database `finsight_test` is created (dropped first if present), loaded with the tiny fixture."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import psycopg
import pytest

from finsight import db, load

FIXTURE = Path(__file__).parent / "fixtures"
AS_OF = date(2026, 1, 16)
TEST_DB = "finsight_test"


@pytest.fixture(scope="session")
def admin_url():
    return db.url("postgres")


@pytest.fixture(scope="session")
def test_url(admin_url):
    try:
        admin = psycopg.connect(admin_url, autocommit=True)
    except psycopg.OperationalError as e:  # pragma: no cover
        pytest.skip(f"PostgreSQL not reachable: {e}")
    admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {TEST_DB}")
    yield db.url(TEST_DB)
    admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
    admin.close()


@pytest.fixture(scope="session")
def loaded(test_url):
    info = load.load_and_build(test_url, FIXTURE, AS_OF)
    return info


@pytest.fixture()
def conn(test_url, loaded):
    with psycopg.connect(test_url) as c:
        yield c


@pytest.fixture()
def q(conn):
    def run(sql, params=None):
        return conn.execute(sql, params).fetchall()
    return run
