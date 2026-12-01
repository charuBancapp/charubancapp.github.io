"""Generate partitioned synthetic events and reconcile two local query engines."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import duckdb
import numpy as np
import polars as pl


def write_partitions(root, rows, days, seed):
    rng = np.random.default_rng(seed)
    for offset in range(days):
        day = (date(2026, 1, 1) + timedelta(days=offset)).isoformat()
        partition = root / f"day={day}"
        partition.mkdir()
        expected = rng.integers(100, 100000, size=rows)
        breaks = rng.random(rows) < .025
        adjustment = np.where(breaks, rng.integers(1, 500, size=rows), 0)
        pl.DataFrame({
            "rail": rng.choice(["ACH", "CARD", "RTP"], rows),
            "expected_minor": expected, "posted_minor": expected - adjustment,
        }).write_parquet(partition / "events.parquet")


def analytics(root, rows, days, seed):
    write_partitions(root, rows, days, seed)
    files = sorted(part.as_posix() for part in root.glob("day=*/*.parquet"))
    first_day = (date(2026, 1, 1) + timedelta(days=days // 2)).isoformat()
    start = perf_counter()
    with duckdb.connect() as db:
        cursor = db.execute("""
            SELECT rail, count(*) AS events,
                   count(*) FILTER (WHERE expected_minor <> posted_minor) AS breaks,
                   sum(expected_minor - posted_minor) AS gap_minor
              FROM read_parquet(?, hive_partitioning=true)
             WHERE day >= CAST(? AS DATE)
             GROUP BY rail ORDER BY rail
        """, [files, first_day])
        sql = [dict(zip(("rail", "events", "breaks", "gap_minor"), row)) for row in cursor.fetchall()]
    sql_seconds = perf_counter() - start
    start = perf_counter()
    lazy = (
        pl.scan_parquet(files, hive_partitioning=True, hive_schema={"day": pl.Date})
        .filter(pl.col("day") >= date.fromisoformat(first_day))
        .group_by("rail")
        .agg(
            pl.len().alias("events"),
            (pl.col("expected_minor") != pl.col("posted_minor")).sum().alias("breaks"),
            (pl.col("expected_minor") - pl.col("posted_minor")).sum().alias("gap_minor"),
        )
        .sort("rail")
    )
    frame = lazy.collect(engine="streaming").to_dicts()
    frame_seconds = perf_counter() - start
    if sql != frame or sum(row["events"] for row in sql) != rows * (days - days // 2):
        raise RuntimeError("Reconciliation totals failed the cross-engine check")
    return {
        "synthetic": True, "seed": seed, "rows_generated": rows * days, "partitions": days,
        "first_selected_day": first_day, "files_mib": round(sum(
            part.stat().st_size for part in root.glob("day=*/*.parquet")
        ) / 1024 ** 2, 2),
        "duckdb_seconds": round(sql_seconds, 3), "polars_seconds": round(frame_seconds, 3),
        "engines_agree": True, "rails": sql,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows-per-day", type=int, default=50000)
    parser.add_argument("--days", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 2 <= args.days <= 365 or not 1 <= args.rows_per_day <= 1000000:
        parser.error("Provide 2–365 days and 1–1,000,000 rows per day")
    with TemporaryDirectory(prefix="fictional-settlement-") as temp:
        result = json.dumps(analytics(Path(temp), args.rows_per_day, args.days, args.seed), indent=2)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)
