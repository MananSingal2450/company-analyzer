# Line items and SEC tags for standard (non-financial) companies.
# Each line item maps to a list of possible tags, in order of preference.
STANDARD_TAGS = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "net_income": ["NetIncomeLoss"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "total_assets": ["Assets"],
    "current_assets": ["AssetsCurrent"],
    "total_liabilities": ["Liabilities"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "equity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "short_term_debt": ["LongTermDebtCurrent"],
    "short_term_borrowings": ["CommercialPaper", "ShortTermBorrowings"],
    "interest_expense": [
        "InterestExpense",
        "InterestExpenseNonoperating",
        "InterestExpenseDebt",
        "InterestAndDebtExpense",
    ],
    "depreciation_amortization": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
    ],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit"],
}

STANDARD_INSTANT_ITEMS = {
    "total_assets",
    "current_assets",
    "total_liabilities",
    "current_liabilities",
    "equity",
    "cash",
    "long_term_debt",
    "short_term_debt",
    "short_term_borrowings",
    "retained_earnings",
}

# Every industry the app knows about. To add banks later, fill in
# their tags and instant items and flip supported to True.
INDUSTRIES = {
    "standard": {
        "label": "Standard (non-financial) companies",
        "tags": STANDARD_TAGS,
        "instant_items": STANDARD_INSTANT_ITEMS,
        "supported": True,
    },
    "financial": {
        "label": "Banks and financial companies",
        "tags": {},
        "instant_items": set(),
        "supported": False,
    },
}


class UnsupportedIndustryError(Exception):
    """Raised when someone looks up a company the app can't analyze yet."""


def classify_industry(sic):
    """Turn an SEC industry code (SIC) into one of our industry groups."""
    if not sic:
        return "standard"

    sic = int(sic)
    if 6000 <= sic <= 6799:
        return "financial"

    return "standard"


def check_supported(industry):
    """Raise an error if the app doesn't support this industry yet."""
    if not INDUSTRIES[industry]["supported"]:
        label = INDUSTRIES[industry]["label"]
        raise UnsupportedIndustryError(f"{label} aren't supported yet.")