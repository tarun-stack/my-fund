# book.py: who gets into the fund, and how much money each one runs
import sys
import numpy as np
import pandas as pd

from allocator import allocate, weights_from_book

def build_book(df, max_corr=0.3, max_weight=0.25, target_vol=0.10):
    hired = []
    for name in df.columns:  # columns ordered best alpha first
        corr = [abs(df[name].corr(df[h])) for h in hired]
        if corr and max(corr) > max_corr:
            print(f"{name}: SKIP, too similar to {hired[int(np.argmax(corr))]}")
        else:
            hired.append(name)
    risk = 1 / df[hired].std()              # calmer strategy = more money
    w = (risk / risk.sum()).clip(upper=max_weight)
    vol = (df[hired] @ w).std() * np.sqrt(252)
    w *= min(1.0, target_vol / vol)         # shrink if too wild, never borrow
    print(w.map("{:.1%}".format).to_string())
    print(f"cash: {1 - w.sum():.1%}")
    return w

if __name__ == "__main__":
    capital = float(sys.argv[2]) if len(sys.argv) > 2 else 100_000.0
    w = build_book(pd.read_csv(sys.argv[1], index_col=0).dropna())
    print()
    for name, amount in allocate(capital, weights_from_book(w)).items():
        print(f"{name}: {amount:,.2f}")
