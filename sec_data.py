import requests

# The SEC requires a User-Agent header with your name and email
HEADERS = {"User-Agent": "Manan Singal msingal2005@gmail.com"}

TICKER_URL = "https://www.sec.gov/files/company_tickers.json"


def get_ticker_map():
    """Download the SEC's ticker list and return it as a dictionary."""
    response = requests.get(TICKER_URL, headers=HEADERS, timeout=10)
    response.raise_for_status()
    data = response.json()

    ticker_map = {}
    for row in data.values():
        ticker_map[row["ticker"]] = {
            "cik": str(row["cik_str"]).zfill(10),
            "name": row["title"],
        }
    return ticker_map


def lookup_company(ticker):
    """Return the CIK and company name for a ticker."""
    ticker = ticker.strip().upper()
    companies = get_ticker_map()

    if ticker not in companies:
        raise ValueError(f"Ticker '{ticker}' was not found in SEC records.")

    return companies[ticker]


if __name__ == "__main__":
    for test_ticker in ["AAPL", "MSFT", "nke", "FAKE"]:
        try:
            print(test_ticker, lookup_company(test_ticker))
        except ValueError as error:
            print(error)