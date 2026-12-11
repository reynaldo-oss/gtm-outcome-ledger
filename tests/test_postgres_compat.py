"""PostgreSQL compatibility checks for the DDL and the ten queries.

Two layers, because they catch different things.

1. Grammar. `pglast` wraps libpg_query, the real PostgreSQL parser, so a file
   that parses here is syntactically valid PostgreSQL. This catches vendor
   syntax that DuckDB tolerates: GROUP BY ALL, QUALIFY, SELECT * EXCLUDE.

2. Type resolution, which the parser does NOT check. libpg_query builds a
   parse tree without resolving function overloads, so the two divergences
   that actually bite here would parse clean and fail (or silently return the
   wrong answer) at execution:

     - round(double precision, integer) does not exist in PostgreSQL. It
       exists in DuckDB. The fix is CAST(... AS NUMERIC) before rounding.
     - integer / integer truncates in PostgreSQL and returns a double in
       DuckDB. That one is worse, because it is silent.

   Neither is reachable by a parser, so they are asserted structurally below.

This is not a substitute for running the queries on a live server. It is the
strongest check available without one, and it is honest about the difference.
"""
import re
from pathlib import Path

import pytest

pglast = pytest.importorskip("pglast", reason="pip install pglast")

ROOT = Path(__file__).parent.parent
SQL_FILES = [ROOT / "schema.sql"] + sorted((ROOT / "queries").glob("*.sql"))


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", "", sql)
    return re.sub(r"/\*.*?\*/", "", sql, flags=re.S)


def _non_integer_columns() -> set:
    """Columns declared DOUBLE PRECISION / NUMERIC / DECIMAL / REAL.

    A division whose left operand references one of these is already
    non-integer arithmetic in PostgreSQL, so it cannot truncate.
    """
    schema = _strip_comments((ROOT / "schema.sql").read_text())
    pat = r"^\s*(\w+)\s+(?:DOUBLE\s+PRECISION|NUMERIC|DECIMAL|REAL|FLOAT)"
    return set(re.findall(pat, schema, re.I | re.M))


NON_INTEGER_COLUMNS = _non_integer_columns()


@pytest.mark.parametrize("path", SQL_FILES, ids=lambda p: p.name)
def test_parses_as_postgresql(path):
    """Every shipped .sql file is valid PostgreSQL syntax."""
    pglast.parse_sql(path.read_text())


@pytest.mark.parametrize("path", SQL_FILES, ids=lambda p: p.name)
def test_every_round_casts_to_numeric_first(path):
    """round(double precision, int) has no PostgreSQL overload.

    Parses fine, raises at execution. Every ROUND with a precision argument
    must wrap its first argument in CAST(... AS NUMERIC).
    """
    sql = _strip_comments(path.read_text())
    for m in re.finditer(r"\bROUND\s*\(", sql, re.I):
        # walk to the matching close paren
        i = m.end()
        depth, start = 1, i
        while i < len(sql) and depth:
            depth += (sql[i] == "(") - (sql[i] == ")")
            i += 1
        inner = sql[start : i - 1]
        if "," not in inner:
            continue  # single-arg round() is fine on either engine
        first_arg = inner.rsplit(",", 1)[0]
        assert re.search(r"CAST\s*\(", first_arg, re.I), (
            f"{path.name}: ROUND(...) with a precision argument whose first "
            f"argument is not CAST to NUMERIC. PostgreSQL has no "
            f"round(double precision, integer). Got: {first_arg.strip()[:90]}"
        )


@pytest.mark.parametrize("path", SQL_FILES, ids=lambda p: p.name)
def test_no_unguarded_integer_division(path):
    """int / int truncates in PostgreSQL and does not in DuckDB.

    The promotion has to happen INSIDE the division, on an operand. A CAST
    that encloses the whole expression does not help: PostgreSQL evaluates
    CAST(a / b AS NUMERIC) by dividing first, truncating, and casting the
    truncated result. That is the silent-wrong-answer case this guards.

    So the scan is depth-aware. Walking back from each `/` to the start of its
    own parenthesis group, it accepts a decimal literal or a CAST that both
    opens and closes before the slash, and rejects an enclosing CAST.
    """
    sql = _strip_comments(path.read_text())
    for m in re.finditer(r"/", sql):
        # walk backwards to the start of the enclosing parenthesis group
        i, depth = m.start() - 1, 0
        while i >= 0:
            if sql[i] == ")":
                depth += 1
            elif sql[i] == "(":
                if depth == 0:
                    break
                depth -= 1
            i -= 1
        operand = sql[i + 1 : m.start()]

        # a CAST that closed before the slash sits at this depth; an enclosing
        # CAST does not appear here at all, because we stopped at its paren.
        promoted = (
            re.search(r"\d+\.\d+", operand)
            or re.search(r"CAST\s*\(.*?\)", operand, re.I | re.S)
            or any(c in operand for c in NON_INTEGER_COLUMNS)
        )
        assert promoted, (
            f"{path.name}: the left operand of a division at offset {m.start()} "
            f"is not promoted to a non-integer type. PostgreSQL truncates "
            f"integer division, silently. Operand: {operand.strip()[-90:]!r}"
        )


def test_load_postgres_column_order_matches_schema():
    """\\copy with no column list loads in table order, so CSV headers must
    match the DDL column order exactly or the load silently misaligns."""
    schema = _strip_comments((ROOT / "schema.sql").read_text())
    data = ROOT / "data"
    if not (data / "person.csv").exists():
        pytest.skip("run seed.py first")

    for m in re.finditer(r"CREATE TABLE (\w+)\s*\((.*?)\n\);", schema, re.S):
        table, body = m.group(1), m.group(2)
        csv = data / f"{table}.csv"
        if not csv.exists():
            continue
        cols = [
            line.strip().split()[0]
            for line in body.splitlines()
            if line.strip()
            and not line.strip().startswith(("PRIMARY", "FOREIGN", "UNIQUE", "CHECK", ")"))
        ]
        header = csv.read_text().splitlines()[0].split(",")
        assert cols == header, (
            f"{table}: schema order {cols} != CSV header {header}. "
            f"\\copy would misalign columns."
        )
