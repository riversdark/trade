import csv
from dataclasses import dataclass
from datetime import date
from math import isclose
from pathlib import Path

from watches import INDICES, WATCHLIST

STORE = Path.home() / "git" / "notes" / "projects" / "trade" / "bars"

type Money = float           # cash, prices, and any amount of money
type Quantity = int          # a count of shares

@dataclass(frozen=True)
class Bar:
    """One day's OHLCV observation for one instrument."""

    date: date
    open: Money
    high: Money
    low: Money
    close: Money
    volume: Quantity

type Bars = tuple[Bar, ...]             # ordered oldest first

@dataclass(frozen=True)
class Instrument:
    """One tradable name and its relevant information."""

    symbol: str
    name: str
    bars: Bars
    adjusted: Bars = ()

    @property
    def closes(self) -> tuple[Money, ...]:
        """Unadjusted closes, oldest first: latest_close's input."""
        return tuple(bar.close for bar in self.bars)

    @property
    def adjusted_closes(self) -> tuple[Money, ...]:
        """Adjusted closes, day for day with `closes`, for returns, never for prices.

        A day the 前复权 series has not published is carried across by the raw
        move: the two series sit a fixed cash amount apart, so one day's raw
        return is that day's total return. `gap` names the carried days, and the
        endpoint publishes a day behind raw, so the newest bar is always one.
        """
        if not self.adjusted:
            return ()
        published = {bar.date: bar.close for bar in self.adjusted}
        first = next((bar for bar in self.bars if bar.date in published), None)
        if first is None:
            raise ValueError(f"{self.symbol}: raw and adjusted share no day")
        cash, closes = published[first.date] - first.close, []
        for bar in self.bars:
            if bar.date in published:
                cash = published[bar.date] - bar.close
            closes.append(bar.close + cash)
        return tuple(closes)

    def __post_init__(self) -> None:
        """The adjusted series is a view of the raw one, not a second record.

        Its days are raw days, ascending and unique, and it may fall short at
        either end. An empty adjusted series stays legal: a name may have prices
        before anyone computed its dividend-continuous history.
        """
        raw_days = [bar.date for bar in self.bars]
        adj_days = [bar.date for bar in self.adjusted]
        if not self.bars:
            raise ValueError(f"{self.symbol} has no bars")
        if len(raw_days) != len(set(raw_days)):
            raise ValueError(f"{self.symbol} has duplicate bar dates")
        if adj_days != sorted(adj_days) or len(adj_days) != len(set(adj_days)):
            raise ValueError(f"{self.symbol} adjusted days out of order")
        if not set(adj_days) <= set(raw_days):
            raise ValueError(
                f"{self.symbol}: {len(set(adj_days) - set(raw_days))} adjusted bars "
                f"have no raw bar, the raw fetch is stale"
            )

    @property
    def gap(self) -> tuple[date, ...]:
        """Raw days with no published adjusted close: the carried days."""
        published = {bar.date for bar in self.adjusted}
        return tuple(bar.date for bar in self.bars if bar.date not in published)

type Market = dict[str, Instrument]     # symbol -> instrument

def read(symbol: str, series: str) -> Bars:
    """Read one stored series for one symbol, oldest first."""
    with open(STORE / series / f"{symbol}.csv", newline="") as handle:
        return tuple(
            Bar(date.fromisoformat(row["date"]),
                float(row["open"]), float(row["high"]),
                float(row["low"]), float(row["close"]),
                int(row["volume"]))
            for row in csv.DictReader(handle)
        )

def load_names() -> dict[str, str]:
    """Read the shared symbol -> name table from the snapshot."""
    with open(STORE / "names.csv", newline="") as handle:
        return {row["symbol"]: row["name"] for row in csv.DictReader(handle)}


def latest_close(market: Market, symbol: str) -> Money:
    """The latest raw close, which is the one price a session works from."""
    return market[symbol].bars[-1].close

def align(bars: Bars, adjusted: Bars) -> tuple[Bars, Bars]:
    """Pair the two series by day, keeping every raw bar.

    Raw is the record: it carries the calendar and the price a limit order
    meets. The 前复权 endpoint publishes a day behind it, so the newest raw days
    have no adjusted partner and `Instrument.adjusted_closes` carries them.
    An adjusted day with no raw day means the raw fetch is stale: that day has
    no OHLC to trade or mark, so it goes back out -- `source.py refresh` is the
    fix, and the mismatch shows up as a short series.
    """
    raw_days = {bar.date for bar in bars}
    return bars, tuple(bar for bar in adjusted if bar.date in raw_days)

WINDOW = 60

def gather(as_of: date | None = None,
           window: int | None = WINDOW) -> Market:
    """Gather the watchlist from the snapshot as of a date.

    The indices are gathered with the tradable names: they have no bars to
    trade, but a belief about a name needs the market it moves with. `orders`
    keeps them out of the ticket.
    """
    names = load_names()
    market: Market = {}
    for symbol in WATCHLIST + INDICES:
        bars = tuple(bar for bar in read(symbol, "raw")
                     if as_of is None or bar.date <= as_of)
        if not bars:
            continue
        bars, adjusted = align(bars, tuple(
            bar for bar in read(symbol, "qfq")
            if as_of is None or bar.date <= as_of))
        market[symbol] = Instrument(
            symbol, names[symbol],
            bars[-window:] if window else bars,
            adjusted[-window:] if window else adjusted,
        )
    return market

def test() -> None:
    """Demonstrate snapshot reading and point-in-time market gathering."""
    bar = Bar(date(2026, 8, 25), 11.5, 11.8, 11.3, 11.6, 12345)
    assert bar.low <= bar.open <= bar.high
    assert bar.low <= bar.close <= bar.high
    print(f"bar: {bar.date} O{bar.open} H{bar.high} L{bar.low} "
          f"C{bar.close} V{bar.volume}")

    stored = read("601398", "raw")
    assert len(stored) > 5
    assert [item.date for item in stored] == sorted(item.date for item in stored)
    assert all(item.low <= item.close <= item.high for item in stored)
    names = load_names()
    assert names["601398"] == "工商银行"
    print(f"read: {len(stored)} bars, {stored[0].date} .. {stored[-1].date}")

    as_of = date(2026, 8, 25)
    snapshot = gather(as_of)
    assert all(len(inst.bars) <= WINDOW for inst in snapshot.values())
    assert all(bar.date <= as_of for inst in snapshot.values()
               for bar in inst.bars)
    assert all(len(inst.adjusted_closes) == len(inst.closes)
               for inst in snapshot.values() if inst.adjusted)
    print(f"gather: {len(snapshot)} instruments, {WINDOW} bar window, "
          f"latest_close 601398 {latest_close(snapshot, '601398')}")

    whole = gather(as_of, window=None)
    earlier = gather(date(2026, 6, 1))
    assert len(whole["601398"].bars) >= len(snapshot["601398"].bars)
    assert latest_close(earlier, "601398") != latest_close(snapshot, "601398")
    assert gather(date(2020, 1, 1)) == {}
    print(f"history: {len(whole['601398'].bars)} stored vs "
          f"{len(snapshot['601398'].bars)} kept; "
          f"earlier price {latest_close(earlier, '601398')}")

    newest = gather(None, window=None)["601398"]
    raw_last = read("601398", "raw")[-1].date
    assert newest.bars[-1].date == raw_last          # the newest raw bar survives
    assert newest.gap and newest.gap[-1] == raw_last  # its adjusted day is carried
    carried = newest.adjusted_closes
    assert len(carried) == len(newest.closes)
    published = {bar.date: bar.close for bar in newest.adjusted}
    assert all(isclose(carried[i], published[bar.date])
               for i, bar in enumerate(newest.bars) if bar.date in published)
    lag = [i for i, bar in enumerate(newest.bars) if bar.date not in published]
    carried_gap = [(carried[i] - newest.closes[i]) for i in lag]
    assert all(isclose(gap, carried[i - 1] - newest.closes[i - 1])
               for gap, i in zip(carried_gap, lag, strict=True))
    print(f"carried: {len(newest.bars)} raw days kept, {len(newest.adjusted)} "
          f"published, newest raw {raw_last} adjusted to {carried[-1]}")

    day = lambda n: Bar(date(2026, 1, n), 1.0, 1.0, 1.0, 1.0, 1)  # noqa: E731
    lagged = Instrument("TEST", "滞后", (day(5), day(6), day(7)), (day(5), day(6)))
    assert len(lagged.bars) == 3                    # no raw bar is dropped
    assert lagged.gap == (date(2026, 1, 7),)
    assert lagged.adjusted_closes == (1.0, 1.0, 1.0)
    assert align((day(5), day(6)), (day(6), day(7)))[1] == (day(6),)
    print("align: every raw bar is kept; an adjusted day with no raw day goes back out")

    try:
        Instrument("TEST", "陈旧", (day(5), day(6)), (day(6), day(7)))
    except ValueError as fault:
        print(f"align: {fault}")
    else:
        raise AssertionError("an adjusted bar with no raw bar must raise")

    print("Market tests passed.")


if __name__ == "__main__":
    test()
