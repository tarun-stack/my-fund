# Quant: event-study backtests for the three ideas of 2026-12-28.
# data/prices.csv is written by strategies/fetch_prices.py (index-deletion tickers).
#
#   data/prices.csv         date,ticker,close          (adjusted closes, incl. SPY)
#   data/events_index.csv   effective_date,ticker,announce_date,hedge,small_cap,source
#                           (index deletions; effective = prior to that open)
#   data/events_taxloss.csv rank_date,entry_date,ticker
#   data/events_oddlot.csv  entry_date,exit_date,ticker,entry_price,range_low,payout_price
#   data/events_rsplit.csv  announce_date,entry_date,exit_date,ticker,pre_price,post_price,
#                           shares_received   (shares actually delivered for 1 share held)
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
SMALL_HALF_SPREAD = 0.005    # small-cap index deletions
SMALL_SLIPPAGE = 0.005
ODDLOT_HALF_SPREAD = 0.01    # small-cap
ODDLOT_SLIPPAGE = 0.005
ODDLOT_TENDER_FEE = 38.0     # broker voluntary-corporate-action fee, dollars
# Round-up reverse splits: microcaps. Assumed, not measured.
RSPLIT_HALF_SPREAD = 0.02
RSPLIT_SLIPPAGE = 0.01
RSPLIT_ORDER_FEE = 1.0       # dollars per order; assumes no broker reorganization fee
# Events already in graveyard.csv; never re-counted.
DEAD_ODDLOT = {"SEER"}


def hedged_trade(px, ticker, after, hold, hedge="SPY",
                 half_spread=HALF_SPREAD, slippage=SLIPPAGE):
    """Long `ticker` / short `hedge`. Enter at the first close strictly after `after`.

    Returns None (the caller counts it as skipped) if the ticker is missing, the
    hold is not finished yet, or any close in the window is missing. The entry
    date is set by the hedge's calendar, so a data gap never shifts it.
    """
    if ticker not in px or hedge not in px:
        return None
    calendar = px[hedge].dropna().index
    later = calendar[calendar > after]
    if len(later) <= hold:
        return None  # not enough data yet: no partial trades
    window = px.loc[later[: hold + 1], [ticker, hedge]]
    if window.isna().any().any():
        return None
    leg = MAX_TRADE / 2
    per_side = FEES + half_spread + slippage
    hedge_side = FEES + HALF_SPREAD + SLIPPAGE          # the hedge is a liquid ETF
    long_r = window[ticker] / window[ticker].iloc[0]
    hedge_r = window[hedge] / window[hedge].iloc[0]
    pnl = leg * (long_r - hedge_r)                      # cumulative, marked daily
    pnl -= leg * (per_side + hedge_side)                # entry, both legs
    pnl.iloc[-1] -= leg * (per_side * long_r.iloc[-1] + hedge_side * hedge_r.iloc[-1])
    pnl -= leg * BORROW_ANNUAL / 252 * pd.Series(range(hold + 1), index=pnl.index)
    daily = pnl.diff()
    daily.iloc[0] = pnl.iloc[0]
    return daily / CAPITAL


def index_deletion(px, ev):
    """Buy at the last close BEFORE the effective date: when index funds must sell."""
    out = []
    for r in ev.itertuples():
        calendar = px[r.hedge].dropna().index
        before = calendar[calendar < r.effective_date]
        if len(before) == 0 or (r.effective_date - before[-1]).days > 5:
            out.append(None)  # price file does not cover the forced-trade close
            continue
        entry = before[-1]
        if not r.announce_date < entry:
            raise ValueError(f"lookahead: {r.ticker} not announced before entry")
        small = bool(r.small_cap)
        out.append(hedged_trade(
            px, r.ticker, entry - pd.Timedelta(days=1), 20, hedge=r.hedge,
            half_spread=SMALL_HALF_SPREAD if small else HALF_SPREAD,
            slippage=SMALL_SLIPPAGE if small else SLIPPAGE))
    return out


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
        if r.ticker in DEAD_ODDLOT or not r.entry_price < r.range_low:
            continue
        fill = r.entry_price * (1 + ODDLOT_HALF_SPREAD + ODDLOT_SLIPPAGE + FEES)
        shares = min(99, int((MAX_TRADE - ODDLOT_TENDER_FEE) // fill))
        if shares <= 0 or pd.isna(r.payout_price):
            continue  # unresolved offer: no result
        pnl = shares * (r.payout_price - fill) - ODDLOT_TENDER_FEE
        out.append(pd.Series({r.exit_date: pnl / CAPITAL}))
    return out

def rsplit_roundup(px, ev):
    """Buy 1 share before a round-up reverse split, sell what is delivered."""
    out = []
    for r in ev.itertuples():
        if not r.announce_date < r.entry_date < r.exit_date:
            raise ValueError(f"lookahead or bad dates: {r.ticker}")
        if pd.isna(r.post_price) or pd.isna(r.shares_received):
            continue  # not finished yet: no result
        slip = RSPLIT_HALF_SPREAD + RSPLIT_SLIPPAGE + FEES
        cost = r.pre_price * (1 + slip) + RSPLIT_ORDER_FEE
        if cost > MAX_TRADE:
            continue
        proceeds = r.shares_received * r.post_price * (1 - slip) - RSPLIT_ORDER_FEE
        out.append(pd.Series({r.exit_date: (proceeds - cost) / CAPITAL}))
    return out


STRATEGIES = {
    "index_deletion": (index_deletion, "data/events_index.csv", ["effective_date", "announce_date"]),
    "tax_loss": (tax_loss, "data/events_taxloss.csv", ["rank_date", "entry_date"]),
    "odd_lot": (odd_lot, "data/events_oddlot.csv", ["entry_date", "exit_date"]),
    "rsplit_roundup": (rsplit_roundup, "data/events_rsplit.csv",
                       ["announce_date", "entry_date", "exit_date"]),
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
        if px is None and name not in ("odd_lot", "rsplit_roundup"):
            status[name] = "NOT RUN: missing data/prices.csv"
            continue
        ev = pd.read_csv(path, parse_dates=dates)
        trades = [t for t in fn(px, ev) if t is not None]
        skipped = len(ev) - len(trades)
        if not trades:
            status[name] = f"NOT RUN: 0 completed trades from {len(ev)} events"
            continue
        # concurrent trades add up; each is capped at MAX_TRADE on its own
        cols[name] = pd.concat(trades, axis=1).sum(axis=1).sort_index()
        status[name] = (f"RAN: {len(trades)} trades, {skipped} events skipped, "
                        f"total return {cols[name].sum():.4%}")
        per = pd.Series([t.sum() * CAPITAL / MAX_TRADE for t in trades])
        if len(per) > 1:
            status[name] += (f"; per trade on notional: mean {per.mean():.2%}, "
                             f"median {per.median():.2%}, win rate {(per > 0).mean():.0%}, "
                             f"t {per.mean() / per.std() * len(per) ** 0.5:.2f}")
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
