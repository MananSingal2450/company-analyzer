import sqlite3
from contextlib import contextmanager
from pathlib import Path
import json
from datetime import datetime, timedelta, timezone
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
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                report_key TEXT NOT NULL,
                model TEXT NOT NULL,
                text TEXT NOT NULL,
                passed INTEGER NOT NULL,
                figures_checked INTEGER,
                figures_verified INTEGER,
                errors TEXT,
                warnings TEXT,
                claims TEXT,
                attempts INTEGER,
                input_tokens INTEGER,
                output_tokens INTEGER,
                cost REAL NOT NULL,
                created_at TEXT NOT NULL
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

def save_report(ticker, report_key, model, result):
    """Save a generated report along with its validation and cost."""
    check = result["validation"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO reports (
                ticker, report_key, model, text, passed, figures_checked,
                figures_verified, errors, warnings, claims, attempts,
                input_tokens, output_tokens, cost, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticker,
                report_key,
                model,
                result["text"],
                int(check["passed"]),
                check["figures_checked"],
                check["figures_verified"],
                json.dumps(check["errors"]),
                json.dumps(check["warnings"]),
                json.dumps(check["claims"]),
                result["attempts"],
                result["input_tokens"],
                result["output_tokens"],
                result["cost"],
                now,
            ),
        )


def load_report(ticker, report_key):
    """Return the newest saved report matching this fingerprint, or None."""
    with get_connection() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            """
            SELECT * FROM reports
            WHERE ticker = ? AND report_key = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (ticker, report_key),
        ).fetchone()

    if row is None:
        return None

    report = dict(row)
    report["passed"] = bool(report["passed"])
    for field in ("errors", "warnings", "claims"):
        report[field] = json.loads(report[field])
    return report


def spent_today():
    """Total AI cost of reports generated since midnight UTC today."""
    today = datetime.now(timezone.utc).date().isoformat()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost), 0) FROM reports WHERE created_at >= ?",
            (today,),
        ).fetchone()
    return row[0]