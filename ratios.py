import pandas as pd

from industries import check_supported

# Every ratio, grouped for the dashboard, with how it should be displayed
RATIOS = {
    "Growth": {
        "revenue_growth": "percent",
        "net_income_growth": "percent",
    },
    "Profitability": {
        "gross_margin": "percent",
        "operating_margin": "percent",
        "net_margin": "percent",
        "roe": "percent",
        "roa": "percent",
    },
    "Leverage": {
        "debt_to_equity": "multiple",
        "liabilities_to_assets": "percent",
    },
    "Liquidity": {
        "current_ratio": "multiple",
        "cash_ratio": "multiple",
    },
    "Cash flow": {
        "free_cash_flow": "dollars",
        "fcf_margin": "percent",
        "cash_conversion": "multiple",
    },
}


def safe_divide(numerator, denominator):
    """Divide, but return NaN when the denominator is zero, negative or missing."""
    result = numerator / denominator
    return result.where(denominator > 0)


def growth(series):
    """Year over year growth, only when the prior year was positive."""
    prior = series.shift(1)
    return safe_divide(series - prior, prior)


def add_total_debt(table):
    """Add a total_debt column from all the debt pieces."""
    table = table.copy()
    debt_parts = ["long_term_debt", "short_term_debt", "short_term_borrowings"]
    table["total_debt"] = table[debt_parts].sum(axis=1, min_count=1)
    return table


def calculate_standard_ratios(table):
    """Calculate every ratio for a standard (non-financial) company."""
    t = add_total_debt(table)
    ratios = pd.DataFrame(index=t.index)

    # Growth
    ratios["revenue_growth"] = growth(t["revenue"])
    ratios["net_income_growth"] = growth(t["net_income"])

    # Profitability
    ratios["gross_margin"] = safe_divide(t["gross_profit"], t["revenue"])
    ratios["operating_margin"] = safe_divide(t["operating_income"], t["revenue"])
    ratios["net_margin"] = safe_divide(t["net_income"], t["revenue"])
    ratios["roe"] = safe_divide(t["net_income"], t["equity"])
    ratios["roa"] = safe_divide(t["net_income"], t["total_assets"])

    # Leverage
    ratios["debt_to_equity"] = safe_divide(t["total_debt"], t["equity"])
    ratios["liabilities_to_assets"] = safe_divide(t["total_liabilities"], t["total_assets"])

    # Liquidity
    ratios["current_ratio"] = safe_divide(t["current_assets"], t["current_liabilities"])
    ratios["cash_ratio"] = safe_divide(t["cash"], t["current_liabilities"])

    # Cash flow
    ratios["free_cash_flow"] = t["operating_cash_flow"] - t["capex"]
    ratios["fcf_margin"] = safe_divide(ratios["free_cash_flow"], t["revenue"])
    ratios["cash_conversion"] = safe_divide(t["operating_cash_flow"], t["net_income"])

    return ratios


# Each industry gets its own ratio function
RATIO_FUNCTIONS = {
    "standard": calculate_standard_ratios,
}


def calculate_ratios(table, industry="standard"):
    """Calculate ratios using the right function for the industry."""
    check_supported(industry)
    return RATIO_FUNCTIONS[industry](table)


def format_value(value, kind):
    """Turn a number into readable text like 25.3%, 1.87x or $98.8B."""
    if pd.isna(value):
        return "n/a"
    if kind == "percent":
        return f"{value * 100:.1f}%"
    if kind == "multiple":
        return f"{value:.2f}x"
    return f"${value / 1e9:.1f}B"


def format_ratios(ratios):
    """Return a copy of the ratios table formatted for display."""
    display = pd.DataFrame(index=ratios.index)
    for group in RATIOS.values():
        for name, kind in group.items():
            display[name] = ratios[name].apply(lambda value: format_value(value, kind))
    return display


if __name__ == "__main__":
    from pipeline import get_financials

    pd.set_option("display.width", 200)

    for ticker in ["AAPL", "MSFT", "NKE"]:
        company, table, source = get_financials(ticker, force_refresh=True)
        ratios = calculate_ratios(table, company["industry"])

        print(f"\n{company['name']}\n")
        print(format_ratios(ratios).T)