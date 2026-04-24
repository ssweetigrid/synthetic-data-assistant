"""
PostgreSQL database layer using psycopg2.

psycopg2 is loaded lazily so the Streamlit app can start when the binary
extension fails (e.g. Python 3.14 + missing libpq on macOS).
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any

# ─── Connection config ────────────────────────────────────────────────────────
DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", "5432")),
    "dbname": os.getenv("POSTGRES_DB", "dataassistant"),
    "user": os.getenv("POSTGRES_USER", "postgres"),
    "password": os.getenv("POSTGRES_PASSWORD", "postgres"),
}

_driver: tuple[Any, Any, Any] | None = None
_driver_failed: bool = False
_driver_error: str = ""


def _ensure_driver() -> bool:
    global _driver, _driver_failed, _driver_error
    if _driver_failed:
        return False
    if _driver is not None:
        return True
    try:
        import psycopg2
        import psycopg2.extras
        from psycopg2 import sql as pgsql_sql

        _driver = (psycopg2, psycopg2.extras, pgsql_sql)
        return True
    except ImportError as e:
        _driver_failed = True
        _driver_error = str(e)
        return False


def _require_driver() -> tuple[Any, Any, Any]:
    if not _ensure_driver():
        raise RuntimeError(
            "PostgreSQL driver (psycopg2) could not be loaded.\n"
            f"Reason: {_driver_error}\n"
            "On macOS with Homebrew Postgres: `brew install libpq` then reinstall psycopg2-binary, "
            "or use Python 3.12 from python.org."
        )
    assert _driver is not None
    return _driver


@contextmanager
def get_conn():
    psycopg2, _, _ = _require_driver()
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _pg_type(value: Any) -> str:
    if isinstance(value, bool):
        return "BOOLEAN"
    if isinstance(value, int):
        return "INTEGER"
    if isinstance(value, float):
        return "NUMERIC"
    return "TEXT"


def _infer_columns(rows: list[dict]) -> dict[str, str]:
    col_types: dict[str, str] = {}
    if not rows:
        return col_types
    for row in rows:
        for col, val in row.items():
            if col not in col_types and val is not None:
                col_types[col] = _pg_type(val)
    for col in rows[0].keys():
        col_types.setdefault(col, "TEXT")
    return col_types


def store_table(table_name: str, columns: list[str], rows: list[dict]) -> int:
    if not rows:
        return 0

    # Match typical DDL (unquoted lower snake_case) so LLM SQL like "FROM Restaurants" maps to restaurants.
    table_name = table_name.strip().lower()

    _, extras, pgsql_sql = _require_driver()
    col_types = _infer_columns(rows)

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            pgsql_sql.SQL("DROP TABLE IF EXISTS {}").format(
                pgsql_sql.Identifier(table_name)
            )
        )
        col_defs = pgsql_sql.SQL(", ").join(
            pgsql_sql.SQL("{} {}").format(
                pgsql_sql.Identifier(c), pgsql_sql.SQL(col_types.get(c, "TEXT"))
            )
            for c in columns
        )
        cur.execute(
            pgsql_sql.SQL("CREATE TABLE {} ({})").format(
                pgsql_sql.Identifier(table_name), col_defs
            )
        )
        insert_query = pgsql_sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            pgsql_sql.Identifier(table_name),
            pgsql_sql.SQL(", ").join(map(pgsql_sql.Identifier, columns)),
            pgsql_sql.SQL(", ").join(pgsql_sql.Placeholder() * len(columns)),
        )
        values = [tuple(str(row.get(c, "")) for c in columns) for row in rows]
        extras.execute_batch(cur, insert_query, values, page_size=200)

    return len(rows)


def list_tables() -> list[str]:
    _require_driver()
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT tablename FROM pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename
        """)
        raw = [row[0] for row in cur.fetchall()]

        # Collapse case-only duplicates (e.g., Menu + menu) and prefer lowercase names.
        canonical: dict[str, str] = {}
        for name in raw:
            key = name.lower()
            if key not in canonical or name == key:
                canonical[key] = name

        return sorted(canonical.values(), key=str.lower)


def query_table(table_name: str, limit: int = 100) -> tuple[list[str], list[dict]]:
    _, extras, pgsql_sql = _require_driver()
    with get_conn() as conn:
        cur = conn.cursor(cursor_factory=extras.RealDictCursor)
        cur.execute(
            pgsql_sql.SQL("SELECT * FROM {} LIMIT %s").format(
                pgsql_sql.Identifier(table_name)
            ),
            (limit,),
        )
        rows = [dict(r) for r in cur.fetchall()]
        columns = [desc[0] for desc in cur.description] if cur.description else []
    return columns, rows


def run_sql(query: str) -> tuple[list[str], list[dict]]:
    _, extras, _ = _require_driver()
    with get_conn() as conn:
        cur = conn.cursor(cursor_factory=extras.RealDictCursor)
        cur.execute(query)
        rows = [dict(r) for r in cur.fetchall()]
        columns = [desc[0] for desc in cur.description] if cur.description else []
    return columns, rows


def table_schema_summary() -> str:
    _, _, pgsql_sql = _require_driver()
    tables = list_tables()
    if not tables:
        return "No tables found in the database."

    lines = []
    with get_conn() as conn:
        cur = conn.cursor()
        for tname in tables:
            cur.execute("""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = %s
                ORDER BY ordinal_position
            """, (tname,))
            cols = cur.fetchall()
            col_str = ", ".join(f"{c} ({t})" for c, t in cols)
            cur.execute(
                pgsql_sql.SQL("SELECT COUNT(*) FROM {}").format(
                    pgsql_sql.Identifier(tname)
                )
            )
            count = cur.fetchone()[0]
            lines.append(f"Table `{tname}` ({count} rows): {col_str}")

    return "\n".join(lines)


def ping() -> bool:
    """Return True if PostgreSQL is reachable."""
    if not _ensure_driver():
        return False
    try:
        with get_conn() as conn:
            conn.cursor().execute("SELECT 1")
        return True
    except Exception:
        return False
