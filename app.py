import requests
import streamlit as st

from industries import UnsupportedIndustryError
from pipeline import get_financials
from ratios import RATIOS, calculate_ratios, format_ratios, format_value

st.set_page_config(page_title="Company Analyzer", page_icon="📊", layout="wide")

# Display names for anything that doesn't read well automatically
LABEL_OVERRIDES = {
    "sga": "SG&A",
    "capex": "Capex",
    "roe": "ROE",
    "roa": "ROA",
    "fcf_margin": "FCF Margin",
}

# Every ratio name mapped to how it should be displayed
RATIO_KINDS = {name: kind for group in RATIOS.values() for name, kind in group.items()}


def label(name):
    """Turn a column name like net_income into Net Income."""
    return LABEL_OVERRIDES.get(name, name.replace("_", " ").title())


def delta(value):
    """Format a growth number for st.metric, or None if it's missing."""
    text = format_value(value, "percent")
    return None if text == "n/a" else text


# ---------- Sidebar ----------
with st.sidebar:
    st.header("Company lookup")
    ticker = st.text_input("Ticker", value="AAPL").strip().upper()
    refresh = st.button("Refresh data from SEC")
    st.caption(
        "Data comes from SEC EDGAR annual filings. "
        "Banks and financial companies aren't supported yet."
    )

st.title("Company Analyzer")

if not ticker:
    st.info("Enter a ticker in the sidebar to get started.")
    st.stop()

# ---------- Load data ----------
try:
    with st.spinner(f"Loading {ticker}..."):
        company, table, source = get_financials(ticker, force_refresh=refresh)
except UnsupportedIndustryError as error:
    st.warning(f"{ticker}: {error}")
    st.stop()
except ValueError as error:
    st.error(str(error))
    st.stop()
except requests.RequestException:
    st.error("Couldn't reach the SEC right now. Try again in a minute.")
    st.stop()

ratios = calculate_ratios(table, company["industry"])
latest = table.index[-1]

# ---------- Header ----------
st.header(company["name"])
st.caption(
    f"{company['industry_description']} (SIC {company['sic']})  |  "
    f"Last updated {company['last_updated'][:10]}  |  Loaded from {source}"
)

# ---------- Key metrics ----------
st.subheader(f"Fiscal year ending {latest}")
cols = st.columns(5)
cols[0].metric(
    "Revenue",
    format_value(table.loc[latest, "revenue"], "dollars"),
    delta(ratios.loc[latest, "revenue_growth"]),
)
cols[1].metric(
    "Net Income",
    format_value(table.loc[latest, "net_income"], "dollars"),
    delta(ratios.loc[latest, "net_income_growth"]),
)
cols[2].metric("Net Margin", format_value(ratios.loc[latest, "net_margin"], "percent"))
cols[3].metric("Free Cash Flow", format_value(ratios.loc[latest, "free_cash_flow"], "dollars"))
cols[4].metric("Debt to Equity", format_value(ratios.loc[latest, "debt_to_equity"], "multiple"))

# ---------- Tabs ----------
overview_tab, ratios_tab, financials_tab = st.tabs(
    ["Overview", "Ratios", "Financial Statements"]
)

with overview_tab:
    left, right = st.columns(2)

    with left:
        st.markdown("**Revenue and Net Income ($B)**")
        chart = table[["revenue", "net_income"]] / 1e9
        st.bar_chart(chart.rename(columns=label), stack=False)

        st.markdown("**Operating Cash Flow vs Free Cash Flow ($B)**")
        cash = table[["operating_cash_flow"]].join(ratios[["free_cash_flow"]]) / 1e9
        st.bar_chart(cash.rename(columns=label), stack=False)

    with right:
        st.markdown("**Margins (%)**")
        margins = ratios[["gross_margin", "operating_margin", "net_margin"]] * 100
        st.line_chart(margins.rename(columns=label))

        st.markdown("**Debt to Equity (x)**")
        st.line_chart(ratios[["debt_to_equity"]].rename(columns=label))

with ratios_tab:
    formatted = format_ratios(ratios)

    for group, items in RATIOS.items():
        st.markdown(f"#### {group}")
        st.dataframe(formatted[list(items)].T.rename(index=label))

    st.markdown("#### Chart a ratio")
    choice = st.selectbox("Pick a ratio", options=list(RATIO_KINDS), format_func=label)
    kind = RATIO_KINDS[choice]

    chart = ratios[[choice]]
    if kind == "percent":
        chart = chart * 100
    elif kind == "dollars":
        chart = chart / 1e9
    st.line_chart(chart.rename(columns=label))

with financials_tab:
    st.dataframe((table / 1e9).round(2).T.rename(index=label))
    st.caption(
        "All values in billions of USD. Some items are calculated when a company "
        "doesn't report them directly, like liabilities as assets minus equity."
    )
    st.download_button(
        "Download as CSV",
        data=table.T.to_csv(),
        file_name=f"{ticker}_financials.csv",
        mime="text/csv",
    )