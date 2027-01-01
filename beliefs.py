"""Turn the point-in-time market into per-instrument beliefs."""
from dataclasses import dataclass

from market import Instrument, Market

LOOKBACK = 60          # bars of past adjusted return to reverse
PRIOR_BARS = 20        # pseudo-observations at the prior mean of zero return
REVERSAL_WEIGHT = 0.5  # scale of the signed signal


@dataclass(frozen=True)
class Belief:
    """A return estimate and current raw price for one instrument."""

    expected_return: float
    price: float

type Beliefs = dict[str, Belief]

def reversal_belief(instrument: Instrument) -> Belief:
    """Shrink the recent adjusted return toward a zero-return prior, with a flip.

    The notebook finds short-horizon reversal on this watchlist, not momentum:
    adding a positive long-term momentum window flipped the sign out of sample.
    `n / (n + PRIOR_BARS)` is the posterior mean for a normal return with
    PRIOR_BARS pseudo-observations at zero: a short history carries less
    evidence and stays closer to the prior.
    """
    closes = instrument.adjusted_closes
    n = min(len(closes) - 1, LOOKBACK)
    past = closes[-1] / closes[-1 - n] - 1 if n else 0.0
    expected_return = -REVERSAL_WEIGHT * n / (n + PRIOR_BARS) * past
    return Belief(expected_return, instrument.closes[-1])

def infer(market: Market) -> Beliefs:
    """Infer per-instrument beliefs; instruments without adjusted closes are omitted."""
    return {symbol: reversal_belief(instrument)
            for symbol, instrument in market.items()
            if instrument.adjusted}

def test() -> None:
    """Show shrunk reversal beliefs and check their sign on held-out history."""
    from datetime import date
    from math import isclose

    from market import Bar, gather

    # A falling window earns a higher expected return than a rising one.
    def series(closes: tuple[float, ...]) -> Instrument:
        bars = tuple(Bar(date(2026, 1, i + 1), c, c, c, c, 1)
                     for i, c in enumerate(closes))
        return Instrument("TEST", "Test", bars, bars)

    rising = reversal_belief(series((100.0, 110.0, 130.0)))
    falling = reversal_belief(series((130.0, 110.0, 100.0)))
    assert rising.expected_return < 0 < falling.expected_return
    assert isclose(rising.expected_return, -0.5 * (2 / 22) * 0.3)
    assert reversal_belief(series((100.0,))).expected_return == 0.0
    print(f"synthetic reversal: rising [100, 110, 130]: {rising.expected_return:+.2%}, "
          f"falling  [130, 110, 100]: {falling.expected_return:+.2%}")

    as_of = date(2026, 8, 25)
    beliefs = infer(gather(as_of, 60))
    market = gather(as_of, 60)
    assert set(beliefs) <= set(market)
    for symbol, belief in beliefs.items():
        assert belief.price == market[symbol].closes[-1]
    print(f"infer: {len(beliefs)} beliefs on {as_of}; "
          f"range {min(b.expected_return for b in beliefs.values()):+.1%} .. "
          f"{max(b.expected_return for b in beliefs.values()):+.1%}")

    # Held-out check: beliefs formed before the midpoint, scored on the next
    # 20 bars. Windows overlap, so this is a sanity check on the sign of the
    # edge, not an independent statistical test or a backtest.
    full = gather(None, window=None)
    usable = [instrument for instrument in full.values() if instrument.adjusted]
    dates = sorted(set.intersection(*({bar.date for bar in inst.bars}
                                      for inst in usable)))
    dates_set = set(dates)
    closes = {inst.symbol: dict(zip(
        [bar.date for bar in inst.bars], inst.adjusted_closes, strict=True))
        for inst in usable}

    def history_at(instrument: Instrument, day: date) -> Instrument:
        """Slice a name to the common calendar, ending on `day`."""
        bars, adjusted = [], []
        for bar in instrument.bars:
            if bar.date > day:
                break
            if bar.date in dates_set:
                close = closes[instrument.symbol][bar.date]
                bars.append(bar)
                adjusted.append(
                    Bar(bar.date, close, close, close, close, bar.volume))
        return Instrument(instrument.symbol, instrument.name,
                          tuple(bars), tuple(adjusted))

    def spread(start: int, stop: int) -> tuple[float, float]:
        corrs, edges = [], []
        for i in range(start, stop, 20):
            day, ahead = dates[i], dates[i + 20]
            pairs = [(reversal_belief(history_at(inst, day)).expected_return,
                      closes[inst.symbol][ahead] / closes[inst.symbol][day] - 1)
                     for inst in usable]
            xs, ys = zip(*pairs, strict=True)
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            corr = (sum((x - mx) * (y - my) for x, y in pairs)
                    / (sum((x - mx) ** 2 for x in xs) ** 0.5
                       * sum((y - my) ** 2 for y in ys) ** 0.5))
            median = sorted(xs)[len(xs) // 2]
            high = [y for x, y in pairs if x > median]
            low = [y for x, y in pairs if x <= median]
            corrs.append(corr)
            edges.append(sum(high) / len(high) - sum(low) / len(low))
        return sum(corrs) / len(corrs), sum(edges) / len(edges)

    mid = len(dates) // 2
    first_corr, first_edge = spread(LOOKBACK, mid - 20)
    held_corr, held_edge = spread(mid, len(dates) - 20)
    print(f"first half: mean corr {first_corr:+.3f}, high-minus-low {first_edge:+.2%}")
    print(f"held out:   mean corr {held_corr:+.3f}, high-minus-low {held_edge:+.2%}")
    assert held_corr > 0 and held_edge > 0

    print("\nInfer tests passed.")

if __name__ == "__main__":

    test()
