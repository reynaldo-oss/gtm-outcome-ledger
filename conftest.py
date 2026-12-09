import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import build  # noqa: E402

QUERIES = Path(__file__).parent / "queries"


@pytest.fixture(scope="session")
def con():
    """One in-memory database for the whole run. The seed is fixed, so every
    assertion below is a known answer, not a range."""
    return build.build(":memory:")


@pytest.fixture(scope="session")
def q(con):
    def run(sql):
        con.execute(sql)
        cols = [d[0] for d in con.description]
        return [dict(zip(cols, r)) for r in con.fetchall()]
    return run


@pytest.fixture(scope="session")
def query_file(q):
    def run(prefix):
        matches = sorted(QUERIES.glob(f"{prefix}*.sql"))
        assert len(matches) == 1, f"expected one query for {prefix!r}, got {matches}"
        return q(matches[0].read_text())
    return run
