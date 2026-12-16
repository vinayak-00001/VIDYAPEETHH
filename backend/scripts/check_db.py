"""Read-only database health and Alembic revision check script.

Reads DATABASE_URL from the environment, enforces sslmode=require, executes
SELECT 1, and prints the active Alembic revision(s) without printing the URL.
"""

import os
import sys

from sqlalchemy import create_engine, text


def main() -> int:
    raw_url = (os.getenv("DATABASE_URL") or "").strip()
    if not raw_url:
        print("ERROR: DATABASE_URL environment variable is not set.", file=sys.stderr)
        return 1

    try:
        engine = create_engine(
            raw_url,
            connect_args={"sslmode": "require"},
            pool_pre_ping=True,
        )
        with engine.connect() as conn:
            probe = conn.execute(text("SELECT 1")).scalar_one()
            if probe != 1:
                print("ERROR: Unexpected result from SELECT 1.", file=sys.stderr)
                return 1
            print("SELECT 1: ok")

            has_alembic = conn.execute(
                text(
                    "SELECT to_regclass('public.alembic_version') IS NOT NULL"
                )
            ).scalar_one()
            if not has_alembic:
                print("Alembic revision: none (alembic_version table not initialized)")
                return 0

            revs = [
                row[0]
                for row in conn.execute(
                    text("SELECT version_num FROM alembic_version ORDER BY version_num")
                ).fetchall()
            ]
            if revs:
                print(f"Alembic revision: {', '.join(revs)}")
            else:
                print("Alembic revision: none")
        return 0
    except Exception as exc:
        print(
            f"ERROR: Database connectivity check failed ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
