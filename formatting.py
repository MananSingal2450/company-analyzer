import pandas as pd

# Display names for anything that doesn't read well automatically
LABEL_OVERRIDES = {
    "sga": "SG&A",
    "capex": "Capex",
    "roe": "ROE",
    "roa": "ROA",
    "fcf_margin": "FCF Margin",
    "debt_to_equity": "Debt to Equity",
    "liabilities_to_assets": "Liabilities to Assets",
    "depreciation_amortization": "D&A",
}


def label(name):
    """Turn a column name like net_income into Net Income."""
    return LABEL_OVERRIDES.get(name, name.replace("_", " ").title())

def signed(value, decimals):
    """Format with a + or - sign, but show plain zero when it rounds to zero."""
    rounded = round(value, decimals)
    if rounded == 0:
        return f"{0:.{decimals}f}"
    return f"{rounded:+.{decimals}f}"

def format_value(value, kind):
    """Turn a number into readable text based on what kind of number it is."""
    if pd.isna(value):
        return "n/a"

    if kind == "percent":
        return f"{value * 100:.1f}%"
    if kind == "multiple":
        return f"{value:.2f}x"
    if kind == "percent_change":
        return f"{signed(value * 100, 1)}%"
    if kind == "point_change":
        return f"{signed(value * 100, 1)} pts"
    if kind == "multiple_change":
        return f"{signed(value, 2)}x"

    # Dollars
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1e9:
        return f"{sign}${value / 1e9:.1f}B"
    return f"{sign}${value / 1e6:.0f}M"