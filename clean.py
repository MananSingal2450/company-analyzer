from datetime import date

import pandas as pd

from industries import INDUSTRIES, check_supported


def is_full_year(entry):
    """Return True if this entry covers about one year."""
    start = entry.get("start")
    if start is None:
        return False

    days = (date.fromisoformat(entry["end"]) - date.fromisoformat(start)).days
    return 350 <= days <= 380


def get_annual_values(us_gaap, tags, is_instant):
    """Return a dict of {period end date: value} for one line item."""
    values = {}

    for tag in tags:
        if tag not in us_gaap:
            continue

        entries = us_gaap[tag]["units"].get("USD", [])
        tag_values = {}
        tag_filed = {}

        for entry in entries:
            if entry.get("form") not in ("10-K", "10-K/A"):
                continue
            if not is_instant and not is_full_year(entry):
                continue

            end = entry["end"]
            filed = entry["filed"]

            if end not in tag_values or filed > tag_filed[end]:
                tag_values[end] = entry["val"]
                tag_filed[end] = filed

        for end, val in tag_values.items():
            if end not in values:
                values[end] = val

    return values


def fill_standard_derived_values(table):
    """Calculate line items a standard company didn't report directly."""
    # Liabilities = assets minus equity
    missing = table["total_liabilities"].isna()
    table.loc[missing, "total_liabilities"] = (
        table.loc[missing, "total_assets"] - table.loc[missing, "equity"]
    )

    # Operating income = gross profit minus SG&A
    missing = table["operating_income"].isna()
    table.loc[missing, "operating_income"] = (
        table.loc[missing, "gross_profit"] - table.loc[missing, "sga"]
    )

    return table


# Each industry can have its own rules for filling in missing values
DERIVE_FUNCTIONS = {
    "standard": fill_standard_derived_values,
}


def build_financials_table(facts, industry="standard", years=5):
    """Return a pandas table with the last N fiscal years."""
    check_supported(industry)
    config = INDUSTRIES[industry]

    us_gaap = facts["facts"]["us-gaap"]

    columns = {}
    for item, tags in config["tags"].items():
        is_instant = item in config["instant_items"]
        columns[item] = get_annual_values(us_gaap, tags, is_instant)

    table = pd.DataFrame(columns)
    table.index.name = "period_end"
    table = table.sort_index()

    derive = DERIVE_FUNCTIONS.get(industry)
    if derive:
        table = derive(table)

    table = table.dropna(subset=["revenue"])
    return table.tail(years)


if __name__ == "__main__":
    from industries import UnsupportedIndustryError, classify_industry
    from sec_data import get_company_facts, get_company_profile, lookup_company

    pd.set_option("display.width", 200)

    for ticker in ["AAPL", "MSFT", "NKE", "JPM"]:
        company = lookup_company(ticker)
        profile = get_company_profile(company["cik"])
        industry = classify_industry(profile["sic"])

        print(f"\n{company['name']}")
        print(f"Industry: {profile['industry_description']} (SIC {profile['sic']}) -> {industry}")

        try:
            check_supported(industry)
            facts = get_company_facts(company["cik"])
            table = build_financials_table(facts, industry)
            print((table / 1e9).round(1).T)
        except UnsupportedIndustryError as error:
            print(error)