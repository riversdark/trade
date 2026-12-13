import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():

    """One-off setup: reach the project modules, then pull in the notebook libs.

    The notebook lives in nbs/, the modules one level up, so the project root has
    to go on sys.path before `market` can be imported. The shim sits in this cell,
    above the imports, so marimo cannot run the import before it.
    """
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

    import altair as alt
    import marimo as mo
    import pandas as pd

    from market import Instrument, gather
    from watches import WATCHLIST


    return Instrument, WATCHLIST, alt, gather, mo, pd


@app.cell(hide_code=True)
def about(mo):
    mo.md("""
    # instruments\n\nQuestion for v0.2: **does the past `lookback`-bar adjusted return say anything about the next `horizon`-bar return?**\n\nStart with what the data actually is: raw vs 前复权 closes, then the returns they imply.\n\nData comes from `bars/` through `market.gather` — the same reader the pipeline uses, so the notebook keeps no private copy of the CSVs.
    """)


@app.cell(hide_code=True)
def bars(Instrument, gather, pd):

    """One row per (symbol, date) for the whole watchlist, straight from bars/.

    window=None asks for everything stored, not the 60-bar session window.
    Nothing here is point-in-time yet: an as_of filter comes later, once we know
    what we are looking at.

    raw and 前复权 do not always cover the same days, so a date survives only when
    both series carry it: a return needs a matched pair, and one extra price
    without its partner is not usable.
    """
    snapshot = gather(None, window=None)

    def rows_of(symbol: str, instrument: Instrument) -> pd.DataFrame:
        """One symbol's rows, on the dates where raw and adjusted agree."""
        raw = {bar.date: bar for bar in instrument.bars}
        adj = {bar.date: bar.close for bar in instrument.adjusted}
        dates = sorted(raw.keys() & adj.keys())
        return pd.DataFrame(
            {
                "symbol": symbol,
                "name": instrument.name,
                "date": dates,
                "close": [raw[d].close for d in dates],
                "adj_close": [adj[d] for d in dates],
                "volume": [raw[d].volume for d in dates],
            }
        )

    bars = pd.concat(
        [rows_of(symbol, instrument) for symbol, instrument in snapshot.items()],
        ignore_index=True,
    )
    bars["date"] = pd.to_datetime(bars["date"])
    bars

    return bars, snapshot


@app.cell(hide_code=True)
def coverage(WATCHLIST, bars, mo, pd, snapshot):

    """The bars we drop, and the instruments whose adjusted series trails raw."""
    coverage = pd.DataFrame(
        {
            "symbol": symbol,
            "name": snapshot[symbol].name,
            "raw": len(snapshot[symbol].bars),
            "adjusted": len(snapshot[symbol].adjusted),
            "raw_only": ", ".join(
                str(d) for d in sorted(
                    {bar.date for bar in snapshot[symbol].bars}
                    - {bar.date for bar in snapshot[symbol].adjusted}
                )
            ) or "-",
        }
        for symbol in WATCHLIST if symbol in snapshot
    )
    lagging = int((coverage["raw_only"] != "-").sum())
    start, end = bars["date"].min(), bars["date"].max()
    mo.md(
        f"{len(coverage)} instruments, {len(bars):,} matched bars, "
        f"{start:%Y-%m-%d} to {end:%Y-%m-%d}."
        + (
            f"\n\n**{lagging} of {len(coverage)}** instruments have raw days with no "
            "adjusted partner: a price the pipeline cannot pair with a return. "
            "`bars/qfq/` sits a day behind `bars/raw/` — not a corporate action."
            if lagging else
            " Both series agree on every date."
        )
    )
    coverage

    return


@app.cell(hide_code=True)
def controls(WATCHLIST, mo, snapshot):

    """What to look at: one instrument, one lookback, one forward horizon.

    The dropdown shows "symbol name" and hands back the symbol, so downstream
    cells stay keyed the same way as the rest of the project.
    """
    symbol_options = {
        f"{symbol} {snapshot[symbol].name}": symbol
        for symbol in WATCHLIST if symbol in snapshot
    }
    symbol_picker = mo.ui.dropdown(
        options=symbol_options,
        value=next(iter(symbol_options)),
        label="instrument",
        searchable=True,
    )
    lookback = mo.ui.slider(start=5, stop=250, step=5, value=60,
                            label="lookback (bars)")
    horizon = mo.ui.slider(start=1, stop=60, step=1, value=20,
                           label="horizon (bars)")

    mo.hstack([symbol_picker, lookback, horizon], widths=[3, 2, 2])

    return (symbol_picker,)


@app.cell(hide_code=True)
def one(bars, symbol_picker):

    """The chosen instrument, with the daily return and the level it grew from."""
    one = bars[bars["symbol"] == symbol_picker.value].assign(
        daily=lambda frame: frame["adj_close"].pct_change(),
        level=lambda frame: frame["adj_close"] / frame["adj_close"].iloc[0],
    )
    one

    return (one,)


@app.cell(hide_code=True)
def prices_and_levels(alt, mo, one, symbol_picker):

    """Two views of one name: the price you trade, and the price that returns.

    The gap between the two lines is what 前复权 does: dividends folded backwards.
    A belief must be built on the lower line and priced on the upper one.
    """
    prices = (
        alt.Chart(one)
        .transform_fold(["close", "adj_close"], as_=["series", "value"])
        .mark_line()
        .encode(
            x=alt.X("date:T", title=None),
            y=alt.Y("value:Q", title="¥ per share", scale=alt.Scale(zero=False)),
            color=alt.Color("series:N", scale=alt.Scale(
                domain=["close", "adj_close"], range=["#4C72B0", "#C44E52"])),
            strokeDash=alt.StrokeDash("series:N", scale=alt.Scale(
                domain=["close", "adj_close"], range=[[1, 0], [4, 2]])),
            tooltip=[alt.Tooltip("date:T"), alt.Tooltip("series:N"),
                     alt.Tooltip("value:Q", format=".3f")],
        )
        .properties(width=620, height=240,
                    title=f"{symbol_picker.value} close (raw) vs adj_close (前复权)")
    )

    levels = (
        alt.Chart(one)
        .mark_area(opacity=0.3, line=True)
        .encode(
            x=alt.X("date:T", title=None),
            y=alt.Y("level:Q", title="adj_close level", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("date:T"), alt.Tooltip("level:Q", format=".3f")],
        )
        .properties(width=620, height=200,
                    title="level: compounded adjusted close, 1 at the first bar")
    )

    mo.vstack([prices, levels])

    return


if __name__ == "__main__":
    app.run()
