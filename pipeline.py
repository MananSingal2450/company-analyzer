from clean import build_financials_table
from database import (
    create_tables,
    get_company,
    is_stale,
    load_financials,
    save_company,
    save_financials,
)
from industries import INDUSTRIES, check_supported, classify_industry
from sec_data import get_company_facts, get_company_profile, lookup_company


def get_financials(ticker, force_refresh=False):
    """Return (company, financials table, source) for a ticker.

    Loads from the database when the saved data is fresh.
    Otherwise pulls from the SEC, cleans it and saves it.
    """
    ticker = ticker.strip().upper()
    create_tables()

    # 1. Try the database first
    company = get_company(ticker)
    if company and not force_refresh and not is_stale(company):
        table = load_financials(ticker)
        if table is not None:
            columns = list(INDUSTRIES[company["industry"]]["tags"])
            return company, table.reindex(columns=columns), "database"

    # 2. Otherwise pull fresh data from the SEC
    info = lookup_company(ticker)
    profile = get_company_profile(info["cik"])
    industry = classify_industry(profile["sic"])
    check_supported(industry)

    facts = get_company_facts(info["cik"])
    table = build_financials_table(facts, industry)

    # 3. Save it for next time
    save_company(
        ticker,
        info["cik"],
        info["name"],
        profile["sic"],
        profile["industry_description"],
        industry,
    )
    save_financials(ticker, table)

    return get_company(ticker), table, "sec"


if __name__ == "__main__":
    import time

    import pandas as pd

    pd.set_option("display.width", 200)

    for ticker in ["AAPL", "MSFT", "NKE"]:
        for attempt in [1, 2]:
            start = time.time()
            company, table, source = get_financials(ticker)
            seconds = time.time() - start
            print(f"{company['name']} attempt {attempt}: loaded from {source} in {seconds:.2f}s")

    print("\nApple from the database (in billions)\n")
    company, table, source = get_financials("AAPL")
    print((table / 1e9).round(1).T)