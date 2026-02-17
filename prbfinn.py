import finnhub

API_FINNHUB = 'd65pmipr01qiish0kln0d65pmipr01qiish0klng'

# Setup client
finnhub_client = finnhub.Client(api_key=API_FINNHUB)

"""
try:
    # Aggregate Indicators
    print(finnhub_client.aggregate_indicator('AAPL', 'D'))
except Exception as e:
    print(e)
"""


# Basic financials
try:
    print(finnhub_client.company_basic_financials('AAPL', 'all'))
except Exception as e:
    print(e)

if False:
    # Earnings surprises
    try:
        print(finnhub_client.company_earnings('TSLA', limit=5))
    except Exception as e:
        print(e)



# Company News
# Need to use _from instead of from to avoid conflict
try:
    print(finnhub_client.company_news('AAPL', _from="2026-01-01", to="2026-01-31"))
except Exception as e:
    print(e)

if False:
    """
    # Revenue Estimates
    try:
        print(finnhub_client.company_revenue_estimates('TSLA', freq='quarterly'))
    except Exception as e:
        print(e)
    """

    # Filings
    try:
        print(finnhub_client.filings(symbol='AAPL', _from="2026-01-01", to="2026-01-31"))
    except Exception as e:
        print(e)

    """
    # Major developments
    try:
        print(finnhub_client.press_releases('AAPL', _from="2026-01-01", to="2026-01-31"))
    except Exception as e:
        print(e)

    # News sentiment
    try:
        print(finnhub_client.news_sentiment('AAPL'))
    except Exception as e:
        print(e)
    """

    # Recommendation trends
    try:
        print(finnhub_client.recommendation_trends('AAPL'))
    except Exception as e:
        print(e)

