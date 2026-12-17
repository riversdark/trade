"""Turn the point-in-time market into per-instrument beliefs."""
from dataclasses import dataclass

from market import Instrument, Market


@dataclass(frozen=True)
class Belief:
    """A return estimate and current raw price for one instrument."""

    expected_return: float
    price: float

type Beliefs = dict[str, Belief]

def momentum_belief(instrument: Instrument) -> Belief:
    """Estimate return from the first to last adjusted close.
    This is a placeholder belief method.
    """
    closes = instrument.adjusted_closes
    return Belief(closes[-1] / closes[0] - 1, instrument.closes[-1])

def infer(market: Market) -> Beliefs:
    """Infer per-instrument beliefs; instruments without adjusted closes are omitted."""
    beliefs = {}
    for symbol, instrument in market.items():
        if instrument.adjusted_closes:
            beliefs[symbol] = momentum_belief(instrument)
    return beliefs

def test() -> None:
    """Show momentum beliefs inferred from the local market snapshot."""
    from datetime import date
    from math import isclose

    from market import gather

    market = gather(date(2026, 8, 25), 60)
    beliefs = infer(market)
    assert set(beliefs) <= set(market)

    for symbol, belief in beliefs.items():
        closes = market[symbol].adjusted_closes
        assert isclose(belief.expected_return, closes[-1] / closes[0] - 1)
        assert belief.price == market[symbol].closes[-1]
        print(symbol, belief.expected_return)   # TODO format return to .2f percent

    print("\nInfer tests passed.")

if __name__ == "__main__":

    test()
