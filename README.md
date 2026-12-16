# Company Analyzer

**Live app:** [company-analyzer-ms.streamlit.app](https://company-analyzer-ms.streamlit.app/)

A financial analysis tool that pulls real company data from SEC EDGAR filings, calculates key financial ratios, and uses AI to write analyst-style reports where every figure is automatically verified against the underlying data.

![Dashboard screenshot](dashboard.png)

## Features

**Financial data and analysis**
- Look up any non-financial public company by ticker
- Extracts 5 years of financials from SEC filings, handling inconsistent reporting tags across companies and years
- Calculates growth, profitability, leverage, liquidity and cash flow ratios
- Caches data in SQLite for fast repeat lookups
- Detects company industry and flags unsupported sectors

**AI analyst reports with automated verification**
- Generates a structured analyst report covering growth, profitability, balance sheet, liquidity, cash flow, strengths, risks and questions to investigate
- The AI never does math. All figures, changes and comparisons are precalculated in Python, and the AI writes only from that fact sheet
- A validator checks every figure in the report against the computed data. If any don't match, the report is regenerated with targeted feedback
- Sentences that compare or rank (like "highest of the period") are flagged for human review, since a correct number can still sit inside a wrong claim
- Reports are cached by a fingerprint of the data, prompt and model, so nothing is paid for twice, and a daily spending limit protects the public app

![AI report screenshot](ai-report.png)

## How the AI report works

1. **Fact sheet.** Python turns the financials into a compact sheet of formatted figures, precalculated changes and observations (highs, lows, streaks and comparisons)
2. **Prompt.** Claude receives the fact sheet with rules for copying figures exactly, avoiding outside knowledge and framing unknown causes as questions
3. **Validation.** Every number in the response is matched against the fact sheet. Mismatches trigger one retry with the specific errors
4. **Display.** The report shows with a verification badge, flagged claims and a download option

## Testing and results

- 100% of figures verified across test reports for 7 companies, including a loss-making company
- Retry tested by hiding real figures from the validator, which forced a failure that the correction then fixed
- Compared Claude Haiku and Sonnet on the same company. Both passed numeric validation, Haiku was about 15x cheaper, but Sonnet's analysis was substantially stronger, so Sonnet runs in production
- About 5 cents per report

## Known limitations

- The validator guarantees figures, not reasoning. A comparison built from correct numbers can still be wrong, which is why those sentences are flagged for review
- Banks and other financial companies aren't supported yet, since they need different statements and ratios
- When a company doesn't report a line item directly (like operating income), it's calculated from other items, which can differ slightly from figures quoted elsewhere

## Tech Stack
Python, pandas, SQL (SQLite), Streamlit, Claude API (Anthropic), SEC EDGAR API

## Roadmap
- [x] Phase 1: Data pipeline, ratio analysis and dashboard
- [x] Phase 2: AI-generated analyst reports with validated numbers
- [ ] Phase 3: Revenue forecasting and DCF valuation
- [ ] Phase 4: Credit risk scoring and peer comparisons

## How I Built It
I designed the project, made the scoping and data decisions, designed the validation approach and tested every stage against company filings, using Claude as an AI coding assistant for writing and debugging code.