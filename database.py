import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

DB_PATH = Path("data/company_analyzer.db")


@contextmanager
def get_connection():
    """Open the database, save changes when done and always close it."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def create_tables():
    """Create the tables if they don't exist yet."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                ticker TEXT PRIMARY KEY,
                cik TEXT NOT NULL,
                name TEXT NOT NULL,
                sic TEXT,
                industry_description TEXT,
                industry TEXT NOT NULL,
                last_updated TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS financials (
                ticker TEXT NOT NULL,
                period_end TEXT NOT NULL,
                line_item TEXT NOT NULL,
                value REAL,
                PRIMARY KEY (ticker, period_end, line_item),
                FOREIGN KEY (ticker) REFERENCES companies (ticker)
            )
        """)


def save_company(ticker, cik, name, sic, industry_description, industry):
    """Add a company, or update it if it's already saved."""
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO companies
            (ticker, cik, name, sic, industry_description, industry, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (ticker, cik, name, sic, industry_description, industry, now),
        )


def save_financials(ticker, table):
    """Save a company's financials table, replacing any old data."""
    long_table = (
        table.reset_index()
        .melt(id_vars="period_end", var_name="line_item", value_name="value")
        .dropna(subset=["value"])
    )
    long_table.insert(0, "ticker", ticker)

    with get_connection() as conn:
        conn.execute("DELETE FROM financials WHERE ticker = ?", (ticker,))
        long_table.to_sql("financials", conn, if_exists="append", index=False)


def get_company(ticker):
    """Return a saved company as a dictionary, or None if it isn't saved."""
    with get_connection() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
    return dict(row) if row else None


def load_financials(ticker):
    """Load a company's financials and turn them back into a wide table."""
    with get_connection() as conn:
        long_table = pd.read_sql_query(
            """
            SELECT period_end, line_item, value
            FROM financials
            WHERE ticker = ?
            ORDER BY period_end
            """,
            conn,
            params=(ticker,),
        )

    if long_table.empty:
        return None

    table = long_table.pivot(index="period_end", columns="line_item", values="value")
    table.columns.name = None
    return table


def is_stale(company, max_age_days=7):
    """Return True if a company's data is older than max_age_days."""
    last_updated = datetime.fromisoformat(company["last_updated"])
    return datetime.now() - last_updated > timedelta(days=max_age_days)