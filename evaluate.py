from llm import MODEL
import sys
from pathlib import Path

from pipeline import get_financials
from ratios import calculate_ratios
from report import build_fact_sheet, generate_verified_report

TICKERS = sys.argv[1:] or ["AAPL", "MSFT", "NKE", "COST", "KO", "HD"]
REPORT_DIR = Path("data/reports")


def main():
    print(f"Model: {MODEL}\n")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    total_cost = 0.0
    passed = 0

    print(f"{'Ticker':7}{'Result':8}{'Figures':10}{'Tries':7}{'Warn':6}{'Claims':8}Cost")

    for ticker in TICKERS:
        company, table, _ = get_financials(ticker)
        sheet = build_fact_sheet(company, table, calculate_ratios(table, company["industry"]))
        result = generate_verified_report(sheet)
        check = result["validation"]

        (REPORT_DIR / f"{ticker}_{MODEL}.md").write_text(result["text"])
        total_cost += result["cost"]
        passed += check["passed"]

        figures = f"{check['figures_verified']}/{check['figures_checked']}"
        print(
            f"{ticker:7}{'pass' if check['passed'] else 'FAIL':8}{figures:10}"
            f"{result['attempts']:<7}{len(check['warnings']):<6}{len(check['claims']):<8}"
            f"${result['cost']:.3f}"
        )

    print(f"\nPassed {passed} of {len(TICKERS)}, total cost ${total_cost:.2f}")
    print(f"Reports saved to {REPORT_DIR}/")


if __name__ == "__main__":
    main()