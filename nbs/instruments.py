import marimo

__generated_with = "0.26.1"
app = marimo.App()


@app.cell(hide_code=True)
def imports():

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

    from market import Instrument, gather, read
    from watches import INDICES, WATCHLIST


    return Instrument, INDICES, WATCHLIST, alt, gather, mo, pd, read


@app.cell(hide_code=True)
def title(mo):
    mo.md("""
    # instruments

    Question for v0.2: **does the past `lookback`-bar adjusted return say anything about the next `horizon`-bar return?**

    Start with what the data actually is: raw vs 前复权 closes, then the returns they imply.

    Data comes from `bars/` through `market.gather` — the same reader the pipeline uses, so the notebook keeps no private copy of the CSVs.
    """)


@app.cell(hide_code=True)
def bars(Instrument, WATCHLIST, INDICES, gather, pd):

    """One row per (symbol, date), raw and adjusted side by side.

    A session reaches the market through `gather`, which pairs the two files day by
    day; the notebook asks the same question the pipeline answers, so a data change
    shows up here and in a session at the same time. Every raw day is kept: where
    前复权 has not published yet, `market` carries the level by the raw move, and
    `carried` says which rows came from that rather than from the file.
    """
    snapshot = gather(None, window=None)

    def rows_of(symbol: str, instrument: Instrument) -> list[dict]:
        adjusted = instrument.adjusted_closes
        return [
            {
                "symbol": symbol,
                "name": instrument.name,
                "date": pd.Timestamp(bar.date),
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "adj_close": float(adjusted[position]),
                "carried": bar.date in instrument.gap,
                "volume": float(bar.volume),
            }
            for position, bar in enumerate(instrument.bars)
        ]

    bars = pd.DataFrame(
        row for symbol in WATCHLIST + INDICES if symbol in snapshot
        for row in rows_of(symbol, snapshot[symbol])
    ).sort_values(["symbol", "date"]).reset_index(drop=True)
    bars
    return bars, snapshot


@app.cell(hide_code=True)
def coverage(WATCHLIST, INDICES, bars, mo, pd, read, snapshot):

    """What the store holds against what a session may use.

    Two separate facts live here. The raw and 前复权 files are fetched on their own
    schedule, so their newest days differ: nothing is thrown away for that, the
    adjusted level is carried and `gap` names the day. And a whole symbol can be
    stale, because one fetch per name is one chance to go out of date — `last_raw`
    is the day that name stops being useful.
    """
    files = {symbol: (read(symbol, "raw"), read(symbol, "qfq"))
             for symbol in WATCHLIST + INDICES if symbol in snapshot}

    coverage = pd.DataFrame(
        {
            "symbol": symbol,
            "name": snapshot[symbol].name,
            "raw_file": len(files[symbol][0]),
            "qfq_file": len(files[symbol][1]),
            "kept": len(snapshot[symbol].bars),
            "carried": ", ".join(str(day) for day in snapshot[symbol].gap) or "-",
            "last_raw": files[symbol][0][-1].date,
            "last_qfq": files[symbol][1][-1].date,
        }
        for symbol in files
    )
    ahead = coverage["last_raw"].max()
    coverage["stale_days"] = [(ahead - day).days for day in coverage["last_raw"]]
    start, end = bars["date"].min(), bars["date"].max()
    lost = sorted(day for days in coverage["carried"] for day in days.split(", ") if day != "-")
    fresh = coverage[coverage["stale_days"] > 0]
    behind = "; ".join(
        f"{row['symbol']} {row['name']} ({row['stale_days']} days)"
        for _, row in fresh.iterrows()
    )
    mo.md(
        f"{len(coverage)} instruments, {len(bars):,} raw days kept, "
        f"{start:%Y-%m-%d} to {end:%Y-%m-%d}.\n\n"
        f"**qfq tail:** `bars/qfq/` publishes a day behind `bars/raw/`, so "
        f"{len(lost)} day(s) — {', '.join(lost)} — have no published adjusted "
        f"close and are carried by the raw move. `bars[symbol].gap` is that list.\n\n"
        + (
            f"**staleness:** {len(fresh)} name(s) stop short of {ahead:%Y-%m-%d}: "
            f"{behind}. `gather` keeps them, so a session prices them from an old "
            "bar; `coverage` is where you would notice before the ticket goes out."
            if len(fresh) else
            f"**staleness:** every name reaches {ahead:%Y-%m-%d}."
        )
    )
    coverage


@app.cell(hide_code=True)
def period(bars, mo):

    """Where in history to ask the question.

    Every statistical view reads `chosen`, in the next cell, so a ranking can be
    checked against the window that produced it: the lowest-volatility name with
    the best return over one stretch is not a fact about the name.
    """
    MIN_BARS = 60     # fewer days than this is a short series, not a statistic

    lo, hi = bars["date"].min().date(), bars["date"].max().date()
    from_day = mo.ui.date(label="from", start=lo, stop=hi, value=lo)
    to_day = mo.ui.date(label="to", start=lo, stop=hi, value=hi)
    return MIN_BARS, from_day, to_day


@app.cell(hide_code=True)
def window(MIN_BARS, bars, from_day, mo, pd, to_day):

    """The rows inside the chosen dates, and which names have enough of them.

    A date widget answers None before it settles, so the bounds fall back to the
    ends of the store rather than narrowing the window by accident.
    """
    from_ts = pd.Timestamp(from_day.value or bars["date"].min().date())
    to_ts = pd.Timestamp(to_day.value or bars["date"].max().date())
    chosen = bars[(bars["date"] >= from_ts) & (bars["date"] <= to_ts)]
    held = chosen.groupby("symbol")["date"].nunique()
    usable = sorted(symbol for symbol in held.index if held[symbol] >= MIN_BARS)
    short = sorted(set(held.index) - set(usable))

    mo.hstack([
        from_day,
        to_day,
        mo.md(
            f"**{from_ts:%Y-%m-%d} to {to_ts:%Y-%m-%d}:** {len(chosen):,} raw days, "
            f"{len(usable)} names with at least {MIN_BARS} of them"
            + (f"; too short: {', '.join(f'{s} ({held[s]})' for s in short)}"
               if short else "")
            + ". Dispersion, rank stability, linkage and the signal sweeps all "
              "answer for this window only."
        ),
    ])
    return chosen, usable


@app.cell(hide_code=True)
def stats(MIN_BARS, chosen, pd, usable):

    """Per-instrument stats over the chosen period: what it paid, how roughly it got
    there, and how much changed hands.

    Total return and drawdown read the adjusted series, the one whose ratios mean
    anything. Turnover reads raw prices, because turnover is money. `stats_of` is
    exported because the rank-stability view reuses it on half-windows.
    """
    def stats_of(frame: pd.DataFrame) -> pd.Series:
        """One instrument's summary over the rows it has inside the period."""
        adj = frame["adj_close"]
        level = adj / adj.iloc[0]
        return pd.Series(
            {
                "name": frame["name"].iloc[0],
                "bars": len(frame),
                "first": frame["date"].iloc[0].date().isoformat(),
                "last": frame["date"].iloc[-1].date().isoformat(),
                "close": frame["close"].iloc[-1],
                "total_return": level.iloc[-1] - 1,
                "ann_vol": adj.pct_change().std() * 252 ** 0.5,
                "max_drawdown": (level / level.cummax() - 1).min(),
                "turnover": (frame["close"] * frame["volume"]).mean(),
            }
        )

    stats = (
        pd.DataFrame(
            {symbol: stats_of(frame)
             for symbol, frame in chosen.groupby("symbol") if symbol in usable},
        )
        .T
        .rename_axis("symbol")
        .sort_values("total_return", ascending=False)
    )
    stats
    return stats, stats_of


@app.cell(hide_code=True)
def dispersion(alt, mo, stats):

    """Is the payoff just risk in disguise? Total return against volatility, one
    point per name for the window the pickers chose.

    Read this as a description, not a property of the names: `shift` below splits
    the same window in half and asks whether the picture holds.
    """
    scatter = (
        alt.Chart(stats.reset_index())
        .mark_circle(size=90, opacity=0.75)
        .encode(
            x=alt.X("ann_vol:Q", title="annualized volatility"),
            y=alt.Y("total_return:Q", title="total return", axis=alt.Axis(format="%")),
            color=alt.Color("ann_vol:Q", scale=alt.Scale(scheme="viridis"),
                            legend=None),
            tooltip=["symbol", "name",
                     alt.Tooltip("total_return:Q", format=".1%"),
                     alt.Tooltip("ann_vol:Q", format=".1%"),
                     alt.Tooltip("max_drawdown:Q", format=".1%"),
                     alt.Tooltip("turnover:Q", format=",.0f")],
        )
        .properties(width=620, height=360,
                    title=f"{len(stats)} names, one point each")
    )
    scatter


@app.cell(hide_code=True)
def shift(MIN_BARS, alt, chosen, mo, pd, stats_of):

    """Is the ranking a property of the names, or of the window?

    The chosen period is split in half and each half gets its own point per name.
    A name whose two points are far apart was never the low-volatility, high-return
    name the whole-window picture suggested: its rank belongs to the stretch.
    """
    span = sorted(chosen["date"].unique())
    middle = span[len(span) // 2]
    halves = pd.concat(
        [
            pd.DataFrame(
                {symbol: stats_of(frame)
                 for symbol, frame in part.groupby("symbol")
                 if frame["date"].nunique() >= MIN_BARS // 2},
            ).T.rename_axis("symbol").reset_index().assign(half=label)
            for label, part in (("first half", chosen[chosen["date"] <= middle]),
                                ("second half", chosen[chosen["date"] > middle]))
        ],
        ignore_index=True,
    )
    halves["return_rank"] = halves.groupby("half")["total_return"].rank(ascending=False)
    halves["vol_rank"] = halves.groupby("half")["ann_vol"].rank()      # 1 = calmest

    first_half = halves[halves["half"] == "first half"].set_index("symbol")
    switch = (
        halves[halves["half"] == "second half"]
        .set_index("symbol")
        .join(first_half[["return_rank", "vol_rank"]], how="inner",
                suffixes=("", "_first"))
    )
    switch["return_switch"] = switch["return_rank"] - switch["return_rank_first"]
    switch["vol_switch"] = switch["vol_rank"] - switch["vol_rank_first"]
    switch = switch.sort_values("return_switch", key=abs, ascending=False)

    tracks = (
        alt.Chart(halves)
        .mark_line(color="#888", opacity=0.6)
        .encode(x="ann_vol:Q", y="total_return:Q", detail="symbol:N",
                order=alt.Order("half:N", sort="ascending"))
    )
    dots = (
        alt.Chart(halves)
        .mark_circle(size=80, opacity=0.8)
        .encode(
            x=alt.X("ann_vol:Q", title="annualized volatility"),
            y=alt.Y("total_return:Q", title="total return", axis=alt.Axis(format="%")),
            color=alt.Color("half:N", legend=alt.Legend(orient="top-left")),
            tooltip=["symbol", "name", "half",
                     alt.Tooltip("total_return:Q", format=".1%"),
                     alt.Tooltip("ann_vol:Q", format=".1%"),
                     alt.Tooltip("return_rank:Q", format=".0f"),
                     alt.Tooltip("vol_rank:Q", format=".0f")],
        )
    )
    moved = "\n".join(
        f"| {row['name']} | {row['return_rank_first']:.0f} → {row['return_rank']:.0f} "
        f"| {row['vol_rank_first']:.0f} → {row['vol_rank']:.0f} "
        f"| {row['total_return']:+.1%} |"
        for _, row in switch.head(6).iterrows()
    )
    mo.vstack([
        (tracks + dots).properties(
            width=620, height=360,
            title=f"each name, first half of {span[0]:%Y-%m-%d}..{middle:%Y-%m-%d} "
                  f"and second"),
        mo.md(
            f"Ranks inside each half (1 = best return, 1 = calmest). The six names "
            f"whose return rank moved most across the middle, {span[0]:%Y-%m-%d} "
            f"to {span[-1]:%Y-%m-%d}:\n\n"
            "| name | return rank | vol rank | return, second half |\n"
            "| --- | --- | --- | --- |\n" + moved +
            "\n\nIf the lines cross, the dispersion plot is describing the window, "
            "not the names -- and a rule fitted on it will not survive the next one."
        ),
    ])


@app.cell(hide_code=True)
def returns(chosen):

    """Daily adjusted returns: rows are trading days, columns are instruments.

    This is the matrix inference will eventually face. `pct_change` runs on the
    adjusted closes inside the chosen window, so no cell mixes a price with another
    day's return; the first day of the window is NaN by construction. A day a name
    does not trade is NaN, not a zero return.
    """
    returns = chosen.pivot(
        index="date", columns="symbol", values="adj_close"
    ).pct_change()
    returns
    return (returns,)


@app.cell(hide_code=True)
def linkage(alt, pd, returns, snapshot):

    """How much of one name's movement is simply the watchlist moving.

    The equal-weight average of the 27 daily returns is a crude market proxy: not
    an index, but the same information a belief sees. A correlation near 1 means a
    signal on that name is mostly a market signal, and a partial-pooled model would
    be estimating one shared factor plus a name-specific remainder.

    Beta is the slope of that name on the proxy: how many units of market move one
    unit of name move implies. It is not risk by itself — it says which direction
    the risk points.
    """
    market_proxy = returns.mean(axis=1)
    slope = returns.apply(lambda column: column.cov(market_proxy)) / market_proxy.var()

    linkage = pd.DataFrame(
        {
            "name": [snapshot[symbol].name for symbol in returns.columns],
            "corr": returns.corrwith(market_proxy),
            "beta": slope,
        }
    ).rename_axis("symbol")

    link_chart = (
        alt.Chart(linkage.reset_index())
        .mark_bar()
        .encode(
            x=alt.X("corr:Q", title="correlation with the equal-weight watchlist"),
            y=alt.Y("symbol:N", sort="-x"),
            color=alt.Color(
                "beta:Q",
                scale=alt.Scale(scheme="blueorange", domainMid=1.0),
                legend=alt.Legend(title="beta vs proxy"),
            ),
            tooltip=["symbol", "name",
                     alt.Tooltip("corr:Q", format=".2f"),
                     alt.Tooltip("beta:Q", format=".2f")],
        )
        .properties(width=620, height=520,
                    title="every name against the watchlist average")
    )
    linkage.sort_values("corr", ascending=False)


@app.cell(hide_code=True)
def one_instrument(mo):
    mo.md(r"""
    # Single instrument

    Inspect characteristics of one single instrument.
    """)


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
    days = mo.ui.slider(start=20, stop=250, step=10, value=120,
                        label="bars in the candles")

    mo.hstack([symbol_picker, lookback, horizon, days], widths=[3, 2, 2, 2])
    return days, horizon, lookback, symbol_options, symbol_picker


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
def raw_vs_qfq(alt, mo, one, snapshot, symbol_picker):

    """Two views of one name: the price you trade, and the price that returns.

    The gap between the two lines is what 前复权 does: dividends folded backwards
    into history. A belief is built on the lower line and priced on the upper one;
    at the right edge the two agree, which is why the gap is invisible in a session.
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
                    title=f"{symbol_picker.value} {snapshot[symbol_picker.value].name}"
                          " — close (raw) vs adj_close (前复权)")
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


@app.cell(hide_code=True)
def candles(alt, days, one, snapshot, symbol_picker):

    """The raw bars a trader would see: open, high, low, close, and volume.

    Candles use raw prices, because that is what a limit order meets. 红涨绿跌: a red
    candle closes above its open. The dashed line is the 前复权 close, which lies on
    top of the candles at the right edge and drifts below them to the left.

    A band scale, not a linear time scale, is what gives each day its own column:
    on a linear axis the weekend gaps would squeeze the candles together.
    """
    recent = one.tail(days.value).assign(
        direction=lambda frame: (frame["close"] >= frame["open"]).map(
            {True: "涨", False: "跌"}),
    )
    day = alt.X(
        "date:T",
        scale=alt.Scale(type="band", paddingInner=0.3, paddingOuter=0.1),
        axis=alt.Axis(labelAngle=-60, format="%m-%d", tickCount=12),
    )
    direction_scale = alt.Scale(domain=["涨", "跌"], range=["#C0392B", "#1E8449"])

    wicks = alt.Chart(recent).mark_rule(color="#555").encode(
        x=day,
        y=alt.Y("low:Q", scale=alt.Scale(zero=False)),
        y2="high:Q",
        tooltip=["date", "open", "high", "low", "close", "adj_close", "volume"],
    )
    bodies = alt.Chart(recent).mark_bar().encode(
        x=day,
        y="open:Q",
        y2="close:Q",
        color=alt.Color("direction:N", scale=direction_scale, legend=None),
    )
    adjusted = alt.Chart(recent).mark_line(color="#4C72B0", strokeDash=[4, 2]).encode(
        x=day, y="adj_close:Q",
    )
    volume = alt.Chart(recent).mark_bar(color="#999", opacity=0.6).encode(
        x=alt.X("date:T", axis=None),
        y=alt.Y("volume:Q", title="shares"),
    )

    candles = (wicks + bodies + adjusted).properties(
        width=620, height=280,
        title=f"{symbol_picker.value} {snapshot[symbol_picker.value].name} "
              "— raw OHLC(红涨绿跌)",
    )
    candles & volume.properties(width=620, height=120)


@app.cell(hide_code=True)
def two_instrument(mo):
    mo.md(r"""
    # Two instruments

    Inspect correlations of two instruments.
    """)


@app.cell(hide_code=True)
def pair_controls(mo, symbol_options):

    """Any two names, side by side.

    Both dropdowns share the option list, so the pair is chosen the same way the
    single instrument is.
    """
    left_picker = mo.ui.dropdown(
        options=symbol_options,
        value=next(iter(symbol_options)),
        label="first",
        searchable=True,
    )
    right_picker = mo.ui.dropdown(
        options=symbol_options,
        value=next(key for key in symbol_options if key.startswith("600111")),
        label="second",
        searchable=True,
    )

    mo.hstack([left_picker, right_picker], widths=[3, 3])
    return left_picker, right_picker


@app.cell(hide_code=True)
def pair(alt, bars, left_picker, mo, pd, returns, right_picker):

    """Two names: their paths, the ratio between them, and how their days line up.

    The paths answer "did they go the same way". The ratio answers "did one beat
    the other", which is what a pair trade would hold. The scatter answers "on a
    given day, do they move together", which is the dependence a joint belief faces.
    """
    first, second = left_picker.value, right_picker.value

    trace = bars[bars["symbol"].isin([first, second])].assign(
        level=lambda frame: frame["adj_close"]
        / frame.groupby("symbol")["adj_close"].transform("first"),
        label=lambda frame: frame["symbol"] + " " + frame["name"],
    )
    paths = (
        alt.Chart(trace)
        .mark_line()
        .encode(
            x=alt.X("date:T", title=None),
            y=alt.Y("level:Q", title="level", scale=alt.Scale(zero=False)),
            color=alt.Color("label:N", legend=alt.Legend(orient="bottom")),
            tooltip=["label", alt.Tooltip("date:T"),
                     alt.Tooltip("level:Q", format=".3f")],
        )
        .properties(width=620, height=240, title="levels, each from its own first bar")
    )

    pair_levels = trace.pivot(index="date", columns="symbol", values="level").dropna()
    relative = pair_levels.reset_index().assign(
        ratio=lambda frame: frame[first] / frame[second],
    )
    spread = (
        alt.Chart(relative)
        .mark_area(opacity=0.25, line=True, color="#4C72B0")
        .encode(
            x=alt.X("date:T", title=None),
            y=alt.Y("ratio:Q", title="relative level", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("date:T"), alt.Tooltip("ratio:Q", format=".3f")],
        )
        + alt.Chart(relative).mark_rule(color="#888").encode(y=alt.YDatum(1))
    ).properties(width=620, height=180,
                 title=f"{first} / {second} (above 1 means the first name outran the second)")

    moves = pd.concat(
        {"first": returns[first], "second": returns[second]}, axis=1
    ).dropna()
    r = moves["first"].corr(moves["second"])
    daily = (
        alt.Chart(moves.reset_index())
        .mark_point(size=20, opacity=0.35, color="#4C72B0")
        .encode(
            x=alt.X("first:Q", title=f"{first} daily return", axis=alt.Axis(format="%")),
            y=alt.Y("second:Q", title=f"{second} daily return", axis=alt.Axis(format="%")),
        )
        .properties(width=300, height=260, title=f"r = {r:.2f}")
    )
    fit = daily.transform_regression("first", "second").mark_line(color="#C44E52")

    mo.vstack([paths, spread, mo.hstack([daily + fit, mo.md(
        f"Daily correlation **{r:.2f}** over **{len(moves)}** shared days.\n\n"
        "A correlation this high is why a belief that reads one name as "
        "\"the market is up\" transfers to its neighbours — and why a position cap "
        "per name is not the same as a cap per risk factor."
    )])])


@app.cell(hide_code=True)
def signal_head(mo):
    mo.md(r"""
    # Signal

    Does the past `lookback`-bar adjusted return say anything about the next
    `horizon`-bar return? This is the evidence for choosing v0.2 belief features.
    """)


@app.cell(hide_code=True)
def signal(alt, horizon, lookback, mo, one, pd):

    """One instrument: what the last `lookback` bars say about the next `horizon`.

    `past` is the lookback-bar adjusted return ending on this day; `fwd` is the
    return over the next `horizon` bars from this day. Windows overlap, so these
    rows are not independent samples: read the slope and the means as a shape, not
    as a test. A downward slope is reversal, an upward one is momentum, and a flat
    one is the honest answer for this name and window.
    """
    signal = one.assign(
        past=lambda frame: frame["adj_close"] / frame["adj_close"].shift(lookback.value) - 1,
        fwd=lambda frame: frame["adj_close"].shift(-horizon.value) / frame["adj_close"] - 1,
    ).dropna(subset=["past", "fwd"])

    def verdict(frame: pd.DataFrame) -> dict[str, float]:
        """Mean forward return and hit rate after an up window and after a down one."""
        rising = frame.loc[frame["past"] > 0, "fwd"]
        falling = frame.loc[frame["past"] <= 0, "fwd"]
        return {
            "days": len(frame),
            "corr": frame["past"].corr(frame["fwd"]),
            "up_days": len(rising),
            "up_mean": rising.mean(),
            "up_hit": (rising > 0).mean(),
            "down_days": len(falling),
            "down_mean": falling.mean(),
            "down_hit": (falling > 0).mean(),
        }

    numbers = verdict(signal)
    buckets = (
        signal.assign(
            bucket=lambda frame: pd.qcut(frame["past"], 8, labels=False,
                                         duplicates="drop"),
        )
        .groupby("bucket", as_index=False)
        .agg(window=("past", "mean"), forward=("fwd", "mean"), days=("past", "size"))
    )

    points = (
        alt.Chart(signal)
        .mark_point(size=18, opacity=0.35, color="#4C72B0")
        .encode(
            x=alt.X("past:Q", title=f"past {lookback.value} bars",
                    axis=alt.Axis(format="%")),
            y=alt.Y("fwd:Q", title=f"next {horizon.value} bars",
                    axis=alt.Axis(format="%")),
            tooltip=[alt.Tooltip("date:T"), alt.Tooltip("past:Q", format=".2%"),
                     alt.Tooltip("fwd:Q", format=".2%")],
        )
        .properties(width=300, height=260,
                    title=f"r = {numbers['corr']:.2f} on {numbers['days']} days")
    )
    trend = points.transform_regression("past", "fwd").mark_line(color="#C44E52")
    octiles = (
        alt.Chart(buckets)
        .mark_bar(color="#4C72B0", opacity=0.8)
        .encode(
            x=alt.X("window:Q", title=f"past {lookback.value} bars (octile mean)",
                    axis=alt.Axis(format="%")),
            y=alt.Y("forward:Q", title=f"mean next {horizon.value} bars",
                    axis=alt.Axis(format="%")),
            size=alt.Size("days:Q", legend=None, scale=alt.Scale(range=[40, 300])),
            tooltip=[alt.Tooltip("window:Q", format=".2%"),
                     alt.Tooltip("forward:Q", format=".2%"),
                     alt.Tooltip("days:Q")],
        )
        .properties(width=300, height=260, title="forward return by window octile")
    )

    mo.vstack([
        mo.md(
            f"After an up window: **{numbers['up_mean']:.2%}** mean forward return "
            f"over {numbers['up_days']} days, positive "
            f"**{numbers['up_hit']:.0%}** of the time.\n\n"
            f"After a down window: **{numbers['down_mean']:.2%}** over "
            f"{numbers['down_days']} days, positive **{numbers['down_hit']:.0%}**.\n\n"
            "If up beats down, this name carries momentum at this horizon; if down "
            "beats up, reversal; if the two are close, the window is noise."
        ),
        mo.hstack([points + trend, octiles]),
    ])


@app.cell(hide_code=True)
def sweep(alt, horizon, mo, pd, returns):

    """The same question swept over lookbacks, for the whole watchlist.

    Window returns come from compounding the daily returns: `growth` is the level a
    name reaches, and the ratio of two levels is a window return. Dividing one
    daily return by another would be nonsense, and a single zero-return day would
    turn it into infinity.

    Two readings of one sweep. **pooled** throws every (day, name) pair into one
    sample, so names moving together with the market inflate it. **per name** takes
    the correlation inside each name and averages those: a time-series statement,
    which is what a belief that ranks names against each other needs.

    `edge` is the practical version: mean forward return after an up window minus
    after a down window, per horizon. Positive is momentum, negative is reversal,
    and its size is what costs and slippage have to beat.
    """
    lookbacks = list(range(5, 251, 5))

    def sweep_at(window: int, ahead: int) -> dict[str, float]:
        """Pooled correlation, mean per-name correlation, and up-minus-down spread."""
        growth = (1 + returns).cumprod()
        past = growth / growth.shift(window) - 1
        forward = growth.shift(-ahead) / growth - 1
        both = pd.DataFrame(
            {"past": past.values.ravel(), "fwd": forward.values.ravel()}
        ).dropna()
        each = pd.Series(
            {symbol: past[symbol].corr(forward[symbol]) for symbol in returns.columns}
        )
        up = both.loc[both["past"] > 0, "fwd"].mean()
        down = both.loc[both["past"] <= 0, "fwd"].mean()
        return {
            "lookback": window,
            "pooled": both["past"].corr(both["fwd"]),
            "per name": float(each.mean()),
            "up minus down": up - down,
        }

    sweep = pd.DataFrame([sweep_at(window, horizon.value) for window in lookbacks])
    curves = sweep.melt("lookback", var_name="sample", value_name="value")

    lines = (
        alt.Chart(curves[curves["sample"] != "up minus down"])
        .mark_line()
        .encode(
            x=alt.X("lookback:Q", title="lookback (bars)"),
            y=alt.Y("value:Q",
                    title=f"correlation with the next {horizon.value} bars"),
            color=alt.Color("sample:N", legend=alt.Legend(orient="bottom")),
        )
        .properties(width=620, height=240, title="does a longer window remember more?")
    )
    edge = (
        alt.Chart(sweep)
        .mark_bar(color="#4C72B0")
        .encode(
            x=alt.X("lookback:Q", title="lookback (bars)"),
            y=alt.Y("up minus down:Q", title="per horizon", axis=alt.Axis(format="%")),
            color=alt.Color("up minus down:Q",
                            scale=alt.Scale(scheme="redblue", domainMid=0),
                            legend=None),
            tooltip=[alt.Tooltip("lookback:Q"),
                     alt.Tooltip("up minus down:Q", format=".2%")],
        )
        .properties(width=620, height=180, title="the part a rule could actually trade")
    )

    mo.vstack([lines, edge])


if __name__ == "__main__":
    app.run()
