import re

REQUIRED_SECTIONS = [
    "Summary",
    "Growth",
    "Profitability",
    "Balance Sheet and Leverage",
    "Liquidity",
    "Cash Flow",
    "Strengths",
    "Watch Items",
    "Questions to Investigate",
]
PARAGRAPH_SECTIONS = REQUIRED_SECTIONS[1:6]
MAX_FIGURES = 5
MIN_WORDS, MAX_WORDS = 450, 600

# A figure: optional sign, optional $, digits, optional decimals, optional unit.
# The lookbehind skips digits attached to letters, like the 2026 in FY2026.
FIGURE = re.compile(r"(?<![\w.])[+-]?\$?\d+(?:\.\d+)?(?: pts|[BMx%])?(?!\w)")

# A direction word followed by a signed number, like "fell -2.8%"
DIRECTION_SIGN = re.compile(
    r"\b(rose|fell|grew|declined|dropped|increased|decreased|gained|lost|"
    r"improved|worsened|up|down)\s+(?:by\s+)?[+-]\$?\d",
    re.IGNORECASE,
)

# Words that signal a comparison, ranking or pattern
CLAIM_WORDS = re.compile(
    r"\b(highest|lowest|peak\w*|record|every|each of|all-time|first time|"
    r"no longer|steadily|consistently|straight|exceed\w*|outpac\w*|"
    r"doubl\w*|halv\w*|tripl\w*|across the board|as a whole|"
    r"stabiliz\w*|trough|recover\w*|rebound\w*|turnaround)\b",
    re.IGNORECASE,
)


def split_sections(text):
    """Return {section name: section text} in the order they appear."""
    sections, current = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current and line.strip():
            sections[current].append(line.strip())
    return {name: "\n".join(lines) for name, lines in sections.items()}


def split_sentences(body):
    """Split on sentence endings and on new lines (each bullet is its own line)."""
    parts = re.split(r"(?<=[.!?])\s+|\n", body)
    return [re.sub(r"^[-*]\s+", "", part.strip()) for part in parts if part.strip()]


def count_words(text):
    """Count words, skipping Markdown symbols like ## and **."""
    body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
    return len(re.findall(r"[A-Za-z0-9$][\w$.%+'-]*", body))


def validate_report(text, sheet, stop_reason="end_turn"):
    """Check a report against its fact sheet and return everything found."""
    allowed = set()
    for fact in sheet["facts"]:
        allowed.add(fact["display"])
        allowed.add(fact["display"].lstrip("+-"))

    errors, warnings, claims = [], [], []
    checked = verified = 0

    if stop_reason == "max_tokens":
        errors.append("The report was cut off before it finished.")

    sections = split_sections(text)
    missing = [name for name in REQUIRED_SECTIONS if name not in sections]
    if missing:
        errors.append("Missing sections: " + ", ".join(missing))
    elif list(sections) != REQUIRED_SECTIONS:
        warnings.append("Sections are out of order or extra sections were added.")

    for name, body in sections.items():
        figures_in_section = 0

        for sentence in split_sentences(body):
            for match in FIGURE.finditer(sentence):
                figure = match.group()
                checked += 1
                figures_in_section += 1
                if figure in allowed:
                    verified += 1
                else:
                    errors.append(f'"{figure}" is not in the fact sheet. Sentence: "{sentence}"')

            if DIRECTION_SIGN.search(sentence):
                warnings.append(f'Direction word paired with a sign: "{sentence}"')
            if CLAIM_WORDS.search(sentence):
                claims.append(sentence)

        if name in PARAGRAPH_SECTIONS and figures_in_section > MAX_FIGURES:
            warnings.append(f"{name} cites {figures_in_section} figures (limit {MAX_FIGURES}).")

    words = count_words(text)
    if not MIN_WORDS <= words <= MAX_WORDS:
        warnings.append(f"Report is {words} words (target {MIN_WORDS} to {MAX_WORDS}).")

    return {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "claims": claims,
        "figures_checked": checked,
        "figures_verified": verified,
        "word_count": words,
    }


def print_validation(result):
    """Print a readable summary of a validation result."""
    status = "PASSED" if result["passed"] else "FAILED"
    print(
        f"\nValidation {status}: {result['figures_verified']} of "
        f"{result['figures_checked']} figures verified, {result['word_count']} words"
    )
    for title, items in [
        ("Errors", result["errors"]),
        ("Warnings", result["warnings"]),
        ("Claims to review", result["claims"]),
    ]:
        if items:
            print(f"\n{title}")
            for item in items:
                print(f"- {item}")


if __name__ == "__main__":
    from pipeline import get_financials
    from ratios import calculate_ratios
    from report import build_fact_sheet

    company, table, _ = get_financials("AAPL")
    sheet = build_fact_sheet(company, table, calculate_ratios(table, company["industry"]))

    # A fake report with mistakes planted on purpose
    sample = """## Summary
Revenue was $478.8B in FY2026. Gross margin was 48.9% in FY2026.

## Growth
Revenue fell -2.8% in FY2023, then grew to the highest of the period, a record over 4 years.
"""
    print_validation(validate_report(sample, sheet))