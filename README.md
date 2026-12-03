# Company Analyzer

**Live app:** [company-analyzer-ms.streamlit.app](https://company-analyzer-ms.streamlit.app/)



An AI-powered financial analysis tool that pulls real company data from SEC EDGAR filings, cleans and stores it in a SQLite database, calculates key financial ratios, and displays the results in an interactive Streamlit dashboard.

## Features
- Look up any non-financial public company by ticker
- Automatically extracts 5 years of financials from SEC filings, handling inconsistent tags across companies and years
- Calculates growth, profitability, leverage, liquidity and cash flow ratios
- Caches data in SQLite for fast repeat lookups
- Detects company industry and flags unsupported sectors

## Tech Stack
Python, pandas, SQL (SQLite), Streamlit, SEC EDGAR API

## Roadmap
- [x] Phase 1: Data pipeline, ratio analysis and dashboard
- [ ] Phase 2: AI-generated analyst reports with validated numbers
- [ ] Phase 3: Revenue forecasting and DCF valuation
- [ ] Phase 4: Credit risk scoring and peer comparisons

## Built With
Developed with Claude as an AI coding assistant.