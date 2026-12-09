#!/usr/bin/env python3
"""
Build the ledger database from schema.sql + data/*.csv.

    python3 build.py              # -> ledger.duckdb
    python3 build.py --query 03   # build, then run one query and print it
"""
import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).parent
DB = ROOT / "ledger.duckdb"
# Load order matters: parents before children.
TABLES = ["company", "source", "rep", "campaign", "person", "crm_person",
          "ledger", "touch", "reply", "meeting", "opportunity",
          "enrichment_event", "gate_block"]


def build(db_path=DB):
    if not (ROOT / "data" / "person.csv").exists():
        sys.exit("No data/. Run `python3 seed.py` first.")
    if db_path != ":memory:" and Path(db_path).exists():
        Path(db_path).unlink()

    con = duckdb.connect(str(db_path))
    con.execute((ROOT / "schema.sql").read_text())
    for t in TABLES:
        csv = ROOT / "data" / f"{t}.csv"
        con.execute(
            f"INSERT INTO {t} SELECT * FROM read_csv(?, header=true, "
            f"nullstr='', sample_size=-1)", [str(csv)]
        )
    return con


def run(con, number):
    matches = sorted(ROOT.joinpath("queries").glob(f"{number}*.sql"))
    if not matches:
        sys.exit(f"No query matching {number!r}")
    sql = matches[0].read_text()
    print(f"\n--- {matches[0].name} ---")
    con.sql(sql).show()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", help="query number, e.g. 03, or 'all'")
    args = ap.parse_args()

    con = build()
    n = con.execute("SELECT count(*) FROM ledger").fetchall()[0][0]
    print(f"built {DB.name}: {n:,} ledger rows")

    if args.query == "all":
        for q in sorted(ROOT.joinpath("queries").glob("*.sql")):
            run(con, q.name[:2])
    elif args.query:
        run(con, args.query)


if __name__ == "__main__":
    main()
