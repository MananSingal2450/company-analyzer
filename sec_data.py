import os
import json
from pathlib import Path

import requests

# The SEC requires a User-Agent header with your name and email
def get_user_agent():
    """Get the SEC contact info from an environment variable or Streamlit secrets."""
    agent = os.environ.get("SEC_USER_AGENT")
    if agent:
        return agent

    try:
        import streamlit as st
        return st.secrets["SEC_USER_AGENT"]
    except Exception:
        raise RuntimeError(
            "Set SEC_USER_AGENT to your name and email, like 'Jane Doe jane@example.com'."
        )


HEADERS = {"User-Agent": get_user_agent()}

TICKER_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
RAW_DIR = Path("data/raw")


def get_ticker_map():
    """Download the SEC's ticker list and return it as a dictionary."""
    response = requests.get(TICKER_URL, headers=HEADERS, timeout=10)
    response.raise_for_status()
    data = response.json()

    ticker_map = {}
    for row in data.values():
        ticker_map[row["ticker"]] = {
            "cik": str(row["cik_str"]).zfill(10),
            "name": row["title"],
        }
    return ticker_map


def lookup_company(ticker):
    """Return the CIK and company name for a ticker."""
    ticker = ticker.strip().upper()
    companies = get_ticker_map()

    if ticker not in companies:
        raise ValueError(f"Ticker '{ticker}' was not found in SEC records.")

    return companies[ticker]


def get_company_facts(cik):
    """Download every reported financial fact for a company."""
    url = FACTS_URL.format(cik=cik)
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()

def get_company_profile(cik):
    """Get a company's industry code and description from the SEC."""
    url = SUBMISSIONS_URL.format(cik=cik)
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    data = response.json()

    return {
        "sic": data.get("sic"),
        "industry_description": data.get("sicDescription"),
    }

def save_raw_facts(ticker, facts):
    """Save the raw JSON to data/raw so we can look through it."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / f"{ticker.upper()}.json"
    with open(path, "w") as file:
        json.dump(facts, file, indent=2)
    return path


if __name__ == "__main__":
    ticker = "AAPL"

    company = lookup_company(ticker)
    print(f"Found {company['name']} (CIK {company['cik']})")

    facts = get_company_facts(company["cik"])
    path = save_raw_facts(ticker, facts)
    print(f"Saved raw data to {path}")

    us_gaap = facts["facts"]["us-gaap"]
    print(f"Number of financial items reported: {len(us_gaap)}\n")

    # Quick look at a few items to see what the data looks like
    test_tags = [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "NetIncomeLoss",
        "Assets",
    ]

    for tag in test_tags:
        if tag not in us_gaap:
            print(f"{tag}: not reported by this company")
            continue

        entries = us_gaap[tag]["units"]["USD"]
        annual = [e for e in entries if e.get("form") == "10-K" and e.get("fp") == "FY"]

        if annual:
            latest = annual[-1]
            print(f"{tag}: ${latest['val']:,} for period ending {latest['end']}")
        else:
            print(f"{tag}: no annual values found")