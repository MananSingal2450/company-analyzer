import anthropic
import requests
import streamlit as st

from database import create_tables, load_report, spent_today
from formatting import format_value, label
from industries import UnsupportedIndustryError
from pipeline import get_financials
from ratios import RATIO_KINDS, RATIOS, calculate_ratios, format_ratios
from report import SpendingLimitError, build_fact_sheet, daily_limit, get_report, report_key

st.set_page_config(page_title="Company Analyzer", page_icon="📊", layout="wide")
create_tables()



def delta(value):
    """Format a growth number for st.metric, or None if it's missing."""
    text = format_value(value, "percent")
    return None if text == "n/a" else text

def safe_markdown(text):
    """Escape dollar signs so Streamlit doesn't treat them as math formulas."""
    return text.replace("$", "\\$")


def show_report(report, company):
    """Display an AI report with its verification results."""
    checked = report["figures_checked"]
    verified = report["figures_verified"]

    if report["passed"]:
        st.success(f"✓ All {verified} figures verified against the company's SEC data")
    else:
        st.warning(
            f"{verified} of {checked} figures verified. "
            "Figures that couldn't be matched are listed below the report."
        )

    st.caption(
        f"Generated {report['created_at'][:10]} by {report['model']}  |  "
        "AI-written analysis for educational purposes, not investment advice"
    )

    st.markdown(safe_markdown(report["text"]))

    if report["errors"]:
        with st.expander("Problems found by the checker"):
            for item in report["errors"]:
                st.markdown(f"- {safe_markdown(item)}")

    with st.expander(f"Claims to double check ({len(report['claims'])})"):
        st.caption(
            "Sentences that compare, rank or describe patterns. Their numbers are "
            "verified, but the reasoning around them is worth a human read."
        )
        for claim in report["claims"]:
            st.markdown(f"- {safe_markdown(claim)}")

    download = (
        f"# {company['name']} ({company['ticker']}) Financial Analysis\n\n"
        f"_Generated {report['created_at'][:10]} by {report['model']}. "
        f"{verified} of {checked} figures verified against SEC data._\n\n"
        f"{report['text']}"
    )
    st.download_button(
        "Download report",
        data=download,
        file_name=f"{company['ticker']}_report.md",
        mime="text/markdown",
    )


# ---------- Sidebar ----------
with st.sidebar:
    st.header("Company lookup")
    ticker = st.text_input("Ticker", value="AAPL").strip().upper()
    refresh = st.button("Refresh data from SEC")
    st.caption(
        "Data comes from SEC EDGAR annual filings. "
        "Banks and financial companies aren't supported yet."
    )
    st.caption(f"AI budget today: ${spent_today():.2f} of ${daily_limit():.2f}")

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
overview_tab, ratios_tab, financials_tab, report_tab = st.tabs(
    ["Overview", "Ratios", "Financial Statements", "AI Report"]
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

with report_tab:
    sheet = build_fact_sheet(company, table, ratios)
    report = load_report(sheet["ticker"], report_key(sheet))

    if report is None:
        st.markdown(
            "Generate an analyst-style report written by AI from this company's SEC "
            "data. Every figure is checked against the numbers in this dashboard "
            "before the report is shown."
        )
        if st.button("Generate report", type="primary"):
            try:
                with st.spinner("Writing and checking the report. This takes about 30 seconds..."):
                    report, _ = get_report(sheet)
            except SpendingLimitError as error:
                st.warning(str(error))
            except RuntimeError:
                st.error("AI reports aren't set up on this server yet.")
            except anthropic.APIError:
                st.error("The AI service had a problem. Try again in a minute.")

    if report:
        show_report(report, company)