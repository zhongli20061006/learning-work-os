"""S6-B accounting reconciliation on a migrated database copy.

Gate #3 (reserved_tokens) and gate #4 (price/cost) evidence. Point this at an
isolated copy or shadow database; it never opens the production database on its own.
"""

import argparse
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        default=str(ROOT / "data" / "control" / "s6-b-shadow-20261012" / "learning.db"),
        help="migrated database copy to inspect (opened read-only)",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "data" / "control" / "s6-c-evidence" / "s6-b-accounting-reconciliation.json"),
        help="where to write the JSON report",
    )
    args = parser.parse_args()

    shadow = Path(args.database).resolve()
    out_path = Path(args.out).resolve()
    if not shadow.is_file():
        print(f"FAIL database not found: {shadow}")
        return 2

    connection = sqlite3.connect(f"file:{shadow.as_posix()}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only = 1")
    report = {"database": str(shadow)}

    report["revision"] = connection.execute(
        "SELECT version_num FROM alembic_version"
    ).fetchone()[0]
    report["integrity_check"] = connection.execute("PRAGMA integrity_check").fetchone()[0]
    report["foreign_key_violations"] = len(
        connection.execute("PRAGMA foreign_key_check").fetchall()
    )

    budget_columns = [row[1] for row in connection.execute("PRAGMA table_info(budget)")]
    report["budget"] = []
    for row in connection.execute("SELECT * FROM budget ORDER BY day"):
        report["budget"].append(dict(zip(budget_columns, row)))

    usage_totals = connection.execute(
        """
        SELECT COUNT(*),
               SUM(CASE WHEN status = 'settled' THEN 1 ELSE 0 END),
               SUM(CASE WHEN status IN ('settled', 'released') THEN 0 ELSE 1 END),
               COALESCE(SUM(CASE WHEN status IN ('settled', 'released') THEN 0 ELSE reserved_tokens END), 0),
               COALESCE(SUM(CASE WHEN status = 'settled' THEN input_tokens + output_tokens ELSE 0 END), 0),
               SUM(CASE WHEN cost IS NULL THEN 1 ELSE 0 END),
               SUM(CASE WHEN price_date IS NULL THEN 1 ELSE 0 END),
               SUM(CASE WHEN price_snapshot IS NULL THEN 1 ELSE 0 END)
        FROM usage_record
        """
    ).fetchone()
    report["usage"] = {
        "rows": usage_totals[0],
        "settled_rows": usage_totals[1],
        "pending_rows": usage_totals[2],
        "pending_reserved_tokens": usage_totals[3],
        "settled_tokens": usage_totals[4],
        "rows_with_null_cost": usage_totals[5],
        "rows_with_null_price_date": usage_totals[6],
        "rows_with_null_price_snapshot": usage_totals[7],
    }

    provider_columns = [
        row[1] for row in connection.execute("PRAGMA table_info(provider_config)")
    ]
    provider_rows = [
        dict(zip(provider_columns, row)) for row in connection.execute("SELECT * FROM provider_config")
    ]
    report["provider_config"] = [
        {
            "provider": row["provider"],
            "model": row["model"],
            "input_price": row["input_price"],
            "cached_price": row["cached_price"],
            "output_price": row["output_price"],
            "price_date": row["price_date"],
            "daily_token_limit": row["daily_token_limit"],
            "run_token_limit": row["run_token_limit"],
        }
        for row in provider_rows
    ]

    report["per_day_settled"] = [
        {"day": row[0], "rows": row[1], "settled_tokens": row[2]}
        for row in connection.execute(
            """
            SELECT substr(created_at,1,10), COUNT(*), COALESCE(SUM(input_tokens+output_tokens),0)
            FROM usage_record WHERE status='settled' GROUP BY 1 ORDER BY 1
            """
        )
    ]

    report["budget_matches_settled"] = all(
        entry["used_tokens"]
        == next(
            (
                day["settled_tokens"]
                for day in report["per_day_settled"]
                if day["day"] == entry["day"]
            ),
            0,
        )
        for entry in report["budget"]
    )
    report["ledger_reserved_is_zero"] = all(entry["reserved_tokens"] == 0 for entry in report["budget"])
    report["no_pending_reservation"] = report["usage"]["pending_rows"] == 0 and (
        report["usage"]["pending_reserved_tokens"] == 0
    )
    report["cost_is_unknown_not_zero"] = (
        report["usage"]["rows_with_null_cost"] == report["usage"]["rows"]
    )

    connection.close()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)

    for key in (
        "revision",
        "integrity_check",
        "foreign_key_violations",
        "budget_matches_settled",
        "ledger_reserved_is_zero",
        "no_pending_reservation",
        "cost_is_unknown_not_zero",
    ):
        print(f"{key:28} = {report[key]}")
    print(f"{'usage':28} = {json.dumps(report['usage'], ensure_ascii=False)}")
    print(f"{'budget':28} = {json.dumps(report['budget'], ensure_ascii=False)}")
    print(f"{'provider_config':28} = {json.dumps(report['provider_config'], ensure_ascii=False)}")
    print(f"report                       = {out_path}")

    all_ok = (
        report["integrity_check"] == "ok"
        and report["foreign_key_violations"] == 0
        and report["budget_matches_settled"]
        and report["ledger_reserved_is_zero"]
        and report["no_pending_reservation"]
    )
    print(f"PASSED                       = {all_ok}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
