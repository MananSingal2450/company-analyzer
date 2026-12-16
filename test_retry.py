from pipeline import get_financials
from ratios import calculate_ratios
from report import build_fact_sheet, generate_verified_report
from validator import print_validation

company, table, _ = get_financials("AAPL")
sheet = build_fact_sheet(company, table, calculate_ratios(table, company["industry"]))

# Sabotage. Hide FY2026 revenue and net income from the validator only.
# The AI still sees them in the fact sheet text, so it will likely cite them,
# and the validator will reject them as if they were made up.
hidden_ids = {"revenue_FY2026", "net_income_FY2026"}
hidden_displays = [f["display"] for f in sheet["facts"] if f["id"] in hidden_ids]
sheet["facts"] = [f for f in sheet["facts"] if f["id"] not in hidden_ids]

print(f"Hidden from the validator: {', '.join(hidden_displays)}\n")

result = generate_verified_report(sheet)

for step in result["history"]:
    status = "PASSED" if step["passed"] else "FAILED"
    print(f"Attempt {step['attempt']}: {status} with {len(step['errors'])} errors")
    for error in step["errors"]:
        print(f"  - {error[:120]}")

print_validation(result["validation"])

still_there = [d for d in hidden_displays if d in result["text"]]
print(f"\nHidden figures still in the final report: {still_there or 'none'}")
print(f"Total cost: ${result['cost']:.4f}")