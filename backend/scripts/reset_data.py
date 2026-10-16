"""Data reset utility script.

Deletes all rows from every table except alembic_version using
TRUNCATE ... RESTART IDENTITY CASCADE, keeping schema and tables intact.
Prints the database host and the row count per table, then requires typing "RESET"
to proceed. Also deletes generated report files in REPORTS_DIR.
"""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, inspect, text

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from config import get_database_url, load_root_env

load_root_env()  # the single root .env; real environment variables win


def get_reports_dir() -> Path:
    default_dir = backend_dir / "output" / "reports"
    return Path(os.environ.get("REPORTS_DIR", str(default_dir))).resolve()


def get_tables_and_counts(engine) -> dict[str, int]:
    """Inspects tables in public schema and retrieves row counts (excluding alembic_version)."""
    inspector = inspect(engine)
    table_names = [t for t in inspector.get_table_names() if t != "alembic_version"]
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for t in table_names:
            try:
                cnt = conn.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar()
                counts[t] = cnt if cnt is not None else 0
            except Exception:
                counts[t] = -1
    return counts


def main() -> None:
    db_url = get_database_url()
    host = db_url.host or "localhost"
    engine = create_engine(db_url)

    print("=" * 60)
    print("ATTAINX DATABASE DATA RESET UTILITY")
    print("=" * 60)
    print(f"Database Host : {host}")
    print(f"Database Name : {db_url.database}")
    print("-" * 60)
    print("Current Row Counts:")

    counts = get_tables_and_counts(engine)
    if not counts:
        print("  No application tables found.")
    else:
        for table_name in sorted(counts.keys()):
            cnt = counts[table_name]
            count_str = f"{cnt} rows" if cnt >= 0 else "error reading count"
            print(f"  {table_name:<35} : {count_str}")

    print("-" * 60)
    print("WARNING: This will delete ALL rows from the tables listed above")
    print("and remove all generated report files.")
    print("Table schemas, columns, constraints, and alembic_version will be PRESERVED.")
    print("-" * 60)

    try:
        confirmation = input('Type "RESET" to proceed with data deletion: ').strip()
    except (KeyboardInterrupt, EOFError):
        print("\nAborted. No changes made.")
        sys.exit(0)

    if confirmation != "RESET":
        print(f"\nInput was '{confirmation}'. Reset aborted. No changes made.")
        sys.exit(0)

    print("\nExecuting TRUNCATE ... RESTART IDENTITY CASCADE...")
    if counts:
        table_list = ", ".join(f'"{t}"' for t in counts.keys())
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE;"))
        print("Database tables truncated successfully.")
    else:
        print("No tables to truncate.")

    # Delete generated report files in REPORTS_DIR
    reports_dir = get_reports_dir()
    print(f"\nCleaning reports directory: {reports_dir}")
    deleted_reports = 0
    if reports_dir.exists():
        for item in reports_dir.iterdir():
            if item.is_file():
                try:
                    item.unlink()
                    deleted_reports += 1
                except Exception as exc:
                    print(f"  Warning: could not delete {item.name}: {exc}")
    print(f"Deleted {deleted_reports} report file(s).")
    print("\nData reset complete.")


if __name__ == "__main__":
    main()
