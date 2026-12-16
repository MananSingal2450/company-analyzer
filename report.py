import hashlib

import pandas as pd

from config import get_secret
from database import create_tables, load_report, save_report, spent_today
from formatting import format_value, label
from llm import MODEL, ask_claude
from prompts import SYSTEM_PROMPT, build_correction_prompt, build_user_prompt
from ratios import RATIO_KINDS, RATIOS, add_total_debt
from validator import print_validation, validate_report

# Set aside enough for a worst-case report (with a retry) before starting one
MAX_COST_PER_REPORT = 0.15


class SpendingLimitError(Exception):
    """Raised when a new report could push today's AI spending over the limit."""

# Line items to show, grouped like financial statements
LINE_ITEM_GROUPS = {
    "Income statement": ["revenue", "gross_profit", "operating_income", "sga", "net_income"],
    "Balance sheet": [
        "total_assets",
        "current_assets",
        "total_liabilities",
        "current_liabilities",
        "equity",
        "cash",
        "total_debt",
    ],
    "Cash flow statement": ["operating_cash_flow", "capex"],
}

# Every section of the fact sheet, line items first, then ratios
SECTIONS = {
    **LINE_ITEM_GROUPS,
    **{group: list(items) for group, items in RATIOS.items()},
}

# Line items worth tracking changes for
CHANGE_LINE_ITEMS = [
    "revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "operating_cash_flow",
    "free_cash_flow",
    "total_debt",
    "cash",
]

# Items to describe highs, lows and streaks for
TREND_ITEMS = [
    "revenue",
    "revenue_growth",
    "net_income",
    "gross_margin",
    "operating_margin",
    "net_margin",
    "roe",
    "roa",
    "free_cash_flow",
    "fcf_margin",
    "capex",
    "total_debt",
    "debt_to_equity",
    "current_ratio",
    "cash_ratio",
]

NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five",
                6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}


def value_kind(name):
    """Ratios have their own kind, everything else is dollars."""
    return RATIO_KINDS.get(name, "dollars")


def fiscal_year(period_end):
    """Turn a date like 2026-09-26 into FY2026."""
    return f"FY{period_end[:4]}"


def make_fact(fact_id, label_text, period, value, kind):
    """Package one number with everything the AI and validator need."""
    return {
        "id": fact_id,
        "label": label_text,
        "period": period,
        "value": float(value),
        "kind": kind,
        "display": format_value(value, kind),
    }


def percent_change(new, old):
    """Percent change, only when the starting value is positive."""
    if pd.isna(new) or pd.isna(old) or old <= 0:
        return None
    return (new - old) / old


def build_year_facts(data):
    """One fact for every line item and ratio in every year."""
    facts = []
    for names in SECTIONS.values():
        for name in names:
            for period_end, value in data[name].items():
                if pd.notna(value):
                    year = fiscal_year(period_end)
                    facts.append(
                        make_fact(f"{name}_{year}", label(name), year, value, value_kind(name))
                    )
    return facts


def build_change_facts(data):
    """Precalculate 1-year and multi-year changes so the AI never does math."""
    years = list(data.index)
    if len(years) < 2:
        return []

    first, prior, latest = years[0], years[-2], years[-1]
    span = len(years) - 1

    # Track ratio changes too, except growth rates themselves
    ratio_names = [
        name
        for name, kind in RATIO_KINDS.items()
        if kind in ("percent", "multiple") and name not in RATIOS["Growth"]
    ]

    facts = []
    for name in CHANGE_LINE_ITEMS + ratio_names:
        kind = value_kind(name)

        for start, length in [(prior, "1-year"), (first, f"{span}-year")]:
            new, old = data.loc[latest, name], data.loc[start, name]

            if kind == "dollars":
                change = percent_change(new, old)
                change_kind = "percent_change"
            else:
                change = None if pd.isna(new) or pd.isna(old) else new - old
                change_kind = "point_change" if kind == "percent" else "multiple_change"

            if change is None:
                continue

            period = f"{fiscal_year(start)} to {fiscal_year(latest)}"
            facts.append(
                make_fact(f"{name}_change_{length}", f"{label(name)} change", period, change, change_kind)
            )

    # Compound annual growth rate for revenue
    first_rev, last_rev = data.loc[first, "revenue"], data.loc[latest, "revenue"]
    if first_rev > 0 and last_rev > 0:
        cagr = (last_rev / first_rev) ** (1 / span) - 1
        period = f"{fiscal_year(first)} to {fiscal_year(latest)}"
        facts.append(make_fact("revenue_cagr", "Revenue CAGR", period, cagr, "percent"))

    return facts

def join_years(periods):
    """Turn a list of dates into text like FY2022, FY2023 and FY2024."""
    years = [fiscal_year(p) for p in periods]
    if len(years) == 1:
        return years[0]
    return ", ".join(years[:-1]) + " and " + years[-1]


def describe_extremes(data, name):
    """Say where the latest year sits compared with the whole period."""
    series = data[name].dropna()
    if len(series) < 3:
        return None

    # When every value is negative, like a company's losses, "highest" reads
    # strangely, so describe it as least or most negative instead
    all_negative = (series < 0).all()
    high = "least negative" if all_negative else "highest"
    low = "most negative" if all_negative else "lowest"

    latest = series.index[-1]
    item = label(name)
    if series.idxmax() == latest:
        return f"{item} in {fiscal_year(latest)} was the {high} of the period."
    if series.idxmin() == latest:
        return f"{item} in {fiscal_year(latest)} was the {low} of the period."
    return (
        f"{item} was {high} in {fiscal_year(series.idxmax())} "
        f"and {low} in {fiscal_year(series.idxmin())}."
    )

def describe_streak(data, name):
    """Say if an item moved the same direction for several years in a row."""
    series = data[name].dropna()
    changes = series.diff().dropna().tolist()
    if len(changes) < 2 or changes[-1] == 0:
        return None

    rising = changes[-1] > 0
    count = 0
    for change in reversed(changes):
        if (change > 0) == rising and change != 0:
            count += 1
        else:
            break

    if count < 2:
        return None

    word = "rose" if rising else "fell"
    if count == 2:
        when = f"in both {fiscal_year(series.index[-2])} and {fiscal_year(series.index[-1])}"
    else:
        when = (
            f"in each of the last {NUMBER_WORDS.get(count, count)} fiscal years, "
            f"{fiscal_year(series.index[-count])} through {fiscal_year(series.index[-1])}"
        )
    return f"{label(name)} {word} year over year {when}."


def describe_comparisons(data):
    """Precalculate the comparisons an analyst would want to make."""
    notes = []
    latest = data.index[-1]
    year = fiscal_year(latest)

    # Cash versus total debt in the latest year
    cash, debt = data.loc[latest, "cash"], data.loc[latest, "total_debt"]
    if pd.notna(cash) and pd.notna(debt):
        relation = "above" if cash > debt else "below"
        notes.append(
            f"In {year}, cash ({format_value(cash, 'dollars')}) was {relation} "
            f"total debt ({format_value(debt, 'dollars')})."
        )
    # Cash versus total debt in every year
    cash_debt = data[["cash", "total_debt"]].dropna()
    if not cash_debt.empty:
        below = [p for p in cash_debt.index if cash_debt.loc[p, "cash"] < cash_debt.loc[p, "total_debt"]]
        if not below:
            notes.append("Cash exceeded total debt in every year shown.")
        elif len(below) == len(cash_debt):
            notes.append("Cash was below total debt in every year shown.")
        else:
            notes.append(f"Cash was below total debt in {join_years(below)}.")

    # Operating cash flow versus net income in every year
    both = data[["operating_cash_flow", "net_income"]].dropna()
    if not both.empty:
        below = [p for p in both.index if both.loc[p, "operating_cash_flow"] < both.loc[p, "net_income"]]
        if below:
            notes.append(f"Operating cash flow was below net income in {join_years(below)}.")
        else:
            notes.append("Operating cash flow exceeded net income in every year shown.")

    # Current assets versus current liabilities
    short = [p for p in data.index if data.loc[p, "current_assets"] < data.loc[p, "current_liabilities"]]
    if short:
        notes.append(f"Current liabilities exceeded current assets in {join_years(short)}.")

    # Equity problems that distort ROE
    negative = [p for p in data.index if data.loc[p, "equity"] <= 0]
    if negative:
        notes.append(
            f"Equity was zero or negative in {join_years(negative)}, so ROE and debt to "
            "equity are not meaningful for those years."
        )

    thin = [
        p for p in data.index
        if data.loc[p, "equity"] > 0 and data.loc[p, "total_assets"] > 3 * data.loc[p, "equity"]
    ]
    if thin:
        notes.append(
            f"Total assets were more than three times equity in {join_years(thin)}, so ROE "
            "is inflated by a small equity base in those years and should be read alongside ROA."
        )

    return notes


def build_observations(data):
    """Every comparison and pattern the report is allowed to claim."""
    notes = []
    for name in TREND_ITEMS:
        for describe in (describe_extremes, describe_streak):
            note = describe(data, name)
            if note:
                notes.append(note)
    notes.extend(describe_comparisons(data))
    return notes

def render_fact_sheet(company, data, change_facts, observations):
    """Write the fact sheet as compact text tables for the AI to read."""
    years = [fiscal_year(p) for p in data.index]
    span = len(years) - 1

    lines = [
        f"Company: {company['name']} ({company['ticker']})",
        f"Industry: {company['industry_description']}",
        f"Fiscal years covered: {years[0]} to {years[-1]} "
        f"(latest fiscal year ended {data.index[-1]})",
        f"Changes from {years[0]} to {years[-1]} cover "
        f"{NUMBER_WORDS.get(span, span)} years of change.",
        "All dollar figures are in USD.",
    ]

    for section, names in SECTIONS.items():
        lines.append("")
        lines.append(f"## {section}")
        lines.append("| Item | " + " | ".join(years) + " |")
        lines.append("|---" * (len(years) + 1) + "|")
        for name in names:
            values = [format_value(v, value_kind(name)) for v in data[name]]
            lines.append(f"| {label(name)} | " + " | ".join(values) + " |")

    lines.append("")
    lines.append("## Changes")
    for fact in change_facts:
        lines.append(f"- {fact['label']}, {fact['period']}: {fact['display']}")

    lines.append("")
    lines.append("## Observations")
    for note in observations:
        lines.append(f"- {note}")

    return "\n".join(lines)


def build_fact_sheet(company, table, ratios):
    """Combine everything into one fact sheet for a company."""
    data = add_total_debt(table).join(ratios)

    year_facts = build_year_facts(data)
    change_facts = build_change_facts(data)
    observations = build_observations(data)

    return {
        "company": company["name"],
        "ticker": company["ticker"],
        "years": [fiscal_year(p) for p in data.index],
        "facts": year_facts + change_facts,
        "observations": observations,
        "text": render_fact_sheet(company, data, change_facts, observations),
    }

def generate_verified_report(sheet, max_attempts=2):
    """Generate a report, check it, and retry once with feedback if it fails."""
    prompt = build_user_prompt(sheet)
    totals = {"input_tokens": 0, "output_tokens": 0, "cost": 0.0}
    history = []

    for attempt in range(1, max_attempts + 1):
        result = ask_claude(prompt, system=SYSTEM_PROMPT, max_tokens=8000)
        for key in totals:
            totals[key] += result[key]

        check = validate_report(result["text"], sheet, result["stop_reason"])
        history.append(
            {"attempt": attempt, "passed": check["passed"], "errors": check["errors"]}
        )

        if check["passed"] or attempt == max_attempts:
            break

        prompt = build_correction_prompt(sheet, result["text"], check["errors"])

    return {
        "text": result["text"],
        "validation": check,
        "attempts": attempt,
        "history": history,
        **totals,
    }

def daily_limit():
    """The most the app may spend on AI reports per day, in dollars."""
    return float(get_secret("AI_DAILY_LIMIT", default="1.00"))


def report_key(sheet):
    """A fingerprint of everything that shapes a report."""
    raw = MODEL + SYSTEM_PROMPT + sheet["text"]
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def get_report(sheet, force_new=False):
    """Return a saved report if one matches, otherwise generate and save a new one."""
    create_tables()
    key = report_key(sheet)

    if not force_new:
        saved = load_report(sheet["ticker"], key)
        if saved:
            return saved, "saved"

    limit = daily_limit()
    if spent_today() + MAX_COST_PER_REPORT > limit:
        raise SpendingLimitError(
            f"The daily AI budget of ${limit:.2f} has been reached. Try again tomorrow."
        )

    result = generate_verified_report(sheet)
    save_report(sheet["ticker"], key, MODEL, result)
    return load_report(sheet["ticker"], key), "new"

if __name__ == "__main__":
    import sys
    import time

    from pipeline import get_financials
    from ratios import calculate_ratios

    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"

    company, table, source = get_financials(ticker)
    sheet = build_fact_sheet(company, table, calculate_ratios(table, company["industry"]))

    for attempt in [1, 2]:
        start = time.time()
        report, source = get_report(sheet)
        seconds = time.time() - start
        print(
            f"Attempt {attempt}: {source} report in {seconds:.1f}s "
            f"(originally cost ${report['cost']:.4f})"
        )

    print(f"\nFingerprint: {report_key(sheet)}")
    print(f"Spent today: ${spent_today():.4f} of ${daily_limit():.2f} limit")
    print(f"\n{report['text'][:300]}...")