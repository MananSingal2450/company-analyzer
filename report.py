import pandas as pd

from formatting import format_value, label
from ratios import RATIO_KINDS, RATIOS, add_total_debt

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


def render_fact_sheet(company, data, change_facts):
    """Write the fact sheet as compact text tables for the AI to read."""
    years = [fiscal_year(p) for p in data.index]

    lines = [
        f"Company: {company['name']} ({company['ticker']})",
        f"Industry: {company['industry_description']}",
        f"Fiscal years covered: {years[0]} to {years[-1]} "
        f"(latest fiscal year ended {data.index[-1]})",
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

    return "\n".join(lines)


def build_fact_sheet(company, table, ratios):
    """Combine everything into one fact sheet for a company."""
    data = add_total_debt(table).join(ratios)

    year_facts = build_year_facts(data)
    change_facts = build_change_facts(data)

    return {
        "company": company["name"],
        "ticker": company["ticker"],
        "years": [fiscal_year(p) for p in data.index],
        "facts": year_facts + change_facts,
        "text": render_fact_sheet(company, data, change_facts),
    }


if __name__ == "__main__":
    from pipeline import get_financials
    from ratios import calculate_ratios

    company, table, source = get_financials("AAPL")
    ratios = calculate_ratios(table, company["industry"])
    sheet = build_fact_sheet(company, table, ratios)

    print(sheet["text"])
    print(f"\n{len(sheet['facts'])} facts, about {len(sheet['text']) // 4} tokens")

    print("\nSample facts")
    for fact in sheet["facts"][:2] + sheet["facts"][-2:]:
        print(fact)