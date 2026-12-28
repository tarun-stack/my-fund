# Quant: event-study backtests for the three ideas of 2026-12-28.
# Prices are NOT in this repo yet. Without them every strategy reports NOT RUN.
#
#   data/prices.csv         date,ticker,close          (adjusted closes, incl. SPY)
#   data/events_index.csv   effective_date,ticker      (index deletions)
#   data/events_taxloss.csv rank_date,entry_date,ticker
#   data/events_oddlot.csv  entry_date,exit_date,ticker,entry_price,range_low,payout_price
import os
import sys

import pandas as pd

CAPITAL = 100_000.0          # placeholder paper capital
MAX_TRADE = 0.005 * CAPITAL  # limits/risk.txt one-trade cap; gross notional, both legs

# Cost assumptions, per side, as fractions of notional. Assumed, not measured.
FEES = 0.0001
HALF_SPREAD = 0.0005
SLIPPAGE = 0.0005
BORROW_ANNUAL = 0.01         # on the short SPY leg
ODDLOT_HALF_SPREAD = 0.01    # small-cap
ODDLOT_SLIPPAGE = 0.005
ODDLOT_TENDER_FEE = 38.0     # broker voluntary-corporate-action fee, dollars


def hedged_trade(px, ticker, after, hold):
    """Long `ticker` / short SPY. Enter at the first close strictly after `after`."""
    pair = px[[ticker, "SPY"]].dropna()
    later = pair.index[pair.index > after]
    if len(later) <= hold:
        return None  # not enough data yet: no partial trades
    window = pair.loc[later[: hold + 1]]
    leg = MAX_TRADE / 2
    per_side = FEES + HALF_SPREAD + SLIPPAGE
    long_r = window[ticker] / window[ticker].iloc[0]
    spy_r = window["SPY"] / window["SPY"].iloc[0]
    pnl = leg * (long_r - spy_r)                        # cumulative, marked daily
    pnl -= leg * per_side * 2                           # entry, both legs
    pnl.iloc[-1] -= leg * per_side * (long_r.iloc[-1] + spy_r.iloc[-1])  # exit
    pnl -= leg * BORROW_ANNUAL / 252 * pd.Series(range(hold + 1), index=pnl.index)
    daily = pnl.diff()
    daily.iloc[0] = pnl.iloc[0]
    return daily / CAPITAL


def index_deletion(px, ev):
    # "after" = day before effective date, so entry is the effective-day close
    return [hedged_trade(px, r.ticker, r.effective_date - pd.Timedelta(days=1), 20)
            for r in ev.itertuples()]


def tax_loss(px, ev):
    # events must be ranked on rank_date; entry is the first close after it
    bad = ev[ev.entry_date <= ev.rank_date]
    if len(bad):
        raise ValueError("lookahead: entry_date must be after rank_date")
    return [hedged_trade(px, r.ticker, r.entry_date - pd.Timedelta(days=1), 10)
            for r in ev.itertuples()]


def odd_lot(px, ev):
    out = []
    for r in ev.itertuples():
        if not r.entry_price < r.range_low:
            continue
        fill = r.entry_price * (1 + ODDLOT_HALF_SPREAD + ODDLOT_SLIPPAGE + FEES)
        shares = min(99, int((MAX_TRADE - ODDLOT_TENDER_FEE) // fill))
        if shares <= 0 or pd.isna(r.payout_price):
            continue  # unresolved offer: no result
        pnl = shares * (r.payout_price - fill) - ODDLOT_TENDER_FEE
        out.append(pd.Series({r.exit_date: pnl / CAPITAL}))
    return out


STRATEGIES = {
    "index_deletion": (index_deletion, "data/events_index.csv", ["effective_date"]),
    "tax_loss": (tax_loss, "data/events_taxloss.csv", ["rank_date", "entry_date"]),
    "odd_lot": (odd_lot, "data/events_oddlot.csv", ["entry_date", "exit_date"]),
}


def run(root="."):
    cols, status = {}, {}
    price_path = os.path.join(root, "data/prices.csv")
    px = None
    if os.path.exists(price_path):
        px = pd.read_csv(price_path, parse_dates=["date"]).pivot(
            index="date", columns="ticker", values="close").sort_index()
    for name, (fn, path, dates) in STRATEGIES.items():
        path = os.path.join(root, path)
        if not os.path.exists(path):
            status[name] = f"NOT RUN: missing {os.path.relpath(path, root)}"
            continue
        if px is None and name != "odd_lot":
            status[name] = "NOT RUN: missing data/prices.csv"
            continue
        ev = pd.read_csv(path, parse_dates=dates)
        trades = [t for t in fn(px, ev) if t is not None]
        if not trades:
            status[name] = f"NOT RUN: 0 completed trades from {len(ev)} events"
            continue
        # concurrent trades add up; each is capped at MAX_TRADE on its own
        cols[name] = pd.concat(trades, axis=1).sum(axis=1).sort_index()
        status[name] = f"RAN: {len(trades)} trades, total return {cols[name].sum():.4%}"
    returns = pd.DataFrame(cols).fillna(0.0)
    returns.index.name = "date"
    return returns, status


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    returns, status = run(root)
    returns.to_csv(os.path.join(root, "strategies/returns.csv"))
    report = "".join(f"{k}: {v}\n" for k, v in status.items())
    with open(os.path.join(root, "strategies/results.txt"), "w") as f:
        f.write(report)
    print(report, end="")
