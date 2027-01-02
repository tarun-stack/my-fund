# Fetches daily adjusted closes from Yahoo for every ticker in data/events_index.csv.
# Writes data/prices.csv. Tickers Yahoo no longer serves are listed and left out.
import json
import time
import urllib.request

import pandas as pd

START, END = "2023-08-01", "2027-01-01"  # END is exclusive


def fetch(ticker):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1d&period1=%d&period2=%d"
           % (ticker, pd.Timestamp(START).timestamp(), pd.Timestamp(END).timestamp()))
    req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                r = json.load(resp)["chart"]["result"][0]
            dates = pd.to_datetime(r["timestamp"], unit="s").strftime("%Y-%m-%d")
            closes = r["indicators"]["adjclose"][0]["adjclose"]
            return [(d, ticker, round(c, 4)) for d, c in zip(dates, closes) if c is not None]
        except Exception as e:
            error = e
            time.sleep(2 * (attempt + 1))
    print(f"MISSING {ticker}: {error}")
    return []


if __name__ == "__main__":
    ev = pd.read_csv("data/events_index.csv")
    rows = [row for t in sorted(set(ev.ticker) | set(ev.hedge)) for row in fetch(t)]
    pd.DataFrame(rows, columns=["date", "ticker", "close"]).to_csv("data/prices.csv", index=False)
    print(f"{len(rows)} rows")
