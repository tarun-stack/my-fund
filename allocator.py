"""
The Allocator: splits money across positions. Plain code, no opinions.

It never decides WHAT to buy or HOW MUCH conviction an idea deserves —
it only takes weights someone else (the human, after Short Seller review)
has already decided on, and turns them into dollar amounts. If the
weights don't make sense, it raises an error instead of guessing.
"""

from __future__ import annotations


def allocate(capital: float, weights: dict[str, float]) -> dict[str, float]:
    """Split `capital` across `weights` (ticker -> fraction, must sum to 1.0)."""
    if capital < 0:
        raise ValueError("capital must be non-negative")
    if not weights:
        raise ValueError("weights must not be empty")

    total = sum(weights.values())
    if any(w < 0 for w in weights.values()):
        raise ValueError("weights must not be negative")
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"weights must sum to 1.0, got {total}")

    return {ticker: capital * weight for ticker, weight in weights.items()}


def equal_weight(tickers: list[str]) -> dict[str, float]:
    """Split evenly across tickers. No opinion beyond equal shares."""
    if not tickers:
        raise ValueError("tickers must not be empty")
    share = 1.0 / len(tickers)
    return {ticker: share for ticker in tickers}


def weights_from_book(book_weights) -> dict[str, float]:
    """Adapt book.py's weight Series to the dict allocate() expects.

    book.py can leave weights summing to less than 1.0 (unallocated cash,
    e.g. after its vol-target shrink). The remainder is assigned to "CASH"
    so the total is exactly 1.0, as allocate() requires. This only reformats
    numbers book.py already decided; it adds no opinion of its own.
    """
    weights = {str(name): float(w) for name, w in book_weights.items()}
    cash = 1.0 - sum(weights.values())
    if cash > 1e-9:
        weights["CASH"] = cash
    return weights


if __name__ == "__main__":
    weights = equal_weight(["AAA", "BBB", "CCC"])
    for ticker, amount in allocate(100_000.0, weights).items():
        print(f"{ticker}: {amount:,.2f}")
