# lifecycle.py: how much paper-book weight a strategy earns based on its track record.
#
# Everything here stays inside the paper book -- per CLAUDE.md, this fund places
# no real orders. "Size" below means share of paper notional, never real capital.
# Moving a strategy's real-money status (if that's ever wanted) is the human's
# call, not something this code decides.

from __future__ import annotations

INTERN_DAYS = 30            # minimum paper track record before earning any book weight
HIRE_CLEAN_WEEKS = 8        # consecutive clean weeks on PROBATION before full size
WARNING_MONTHS_NO_ALPHA = 6 # months with no edge before cutting to half size
FIRED_DRAWDOWN_MULTIPLE = 1.5  # current drawdown vs. worst backtest drawdown that ends a strategy

SIZE_MULTIPLIER = {
    "INTERN": 0.0,      # tracked in paper, not yet sized into the book
    "PROBATION": 0.10,
    "HIRED": 1.0,
    "WARNING": 0.5,
    "FIRED": 0.0,       # removed from the book
}


def stage(
    age_days: float,
    clean_weeks: int,
    months_without_alpha: float,
    current_drawdown: float,
    worst_backtest_drawdown: float,
) -> str:
    """Mechanical lifecycle stage for one paper-traded strategy. No judgment calls:
    every input is a measured number from its track record."""
    if worst_backtest_drawdown > 0 and current_drawdown >= FIRED_DRAWDOWN_MULTIPLE * worst_backtest_drawdown:
        return "FIRED"
    if months_without_alpha >= WARNING_MONTHS_NO_ALPHA:
        return "WARNING"
    if age_days < INTERN_DAYS:
        return "INTERN"
    if clean_weeks >= HIRE_CLEAN_WEEKS:
        return "HIRED"
    return "PROBATION"


def size_multiplier(stg: str) -> float:
    return SIZE_MULTIPLIER[stg]


def apply_lifecycle(weights: dict[str, float], track_record: dict[str, dict]) -> dict[str, float]:
    """Scale book.py's weights by each strategy's lifecycle stage.

    `track_record` maps strategy name -> kwargs for `stage()`. A strategy with
    no track record entry is left unscaled (nothing here invents a stage for it).
    Weight taken away by a sub-1.0 multiplier is not reassigned here -- it is
    cash, same as allocator.weights_from_book() already handles.
    """
    adjusted = {}
    for name, w in weights.items():
        tr = track_record.get(name)
        if tr is None:
            adjusted[name] = w
            continue
        adjusted[name] = w * size_multiplier(stage(**tr))
    return adjusted
