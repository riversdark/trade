"""The hand-picked universe for the 100K paper account, grouped by theme.

Reviewed 2026-11-30. Main board only; no ST/risk-warned names; one
100-share lot must fit the 15% position cap (price <= 150 at 100K); each
name is a large cap (total market value >= 500亿元) with enough daily
turnover (>= 200M CNY) for our size. Annualised volatility spans roughly
19-72%; the high-volatility TMT/resource names are kept deliberately, with
the position cap as the risk control. Selection stays manual for v0.2:
research() and algorithmic screening are deliberately out of scope.
"""

WATCHLIST: tuple[str, ...] = (
    # financials: state bank, joint-stock bank, retail bank, insurer, broker
    "601398", "000001", "600036", "601318", "600030",
    # consumer staples and durables
    "000858", "000568", "600887", "603288", "000333", "600690",
    # industry, energy, and defense
    "002594", "600150", "000425", "601766", "601088", "601857",
    # utilities
    "600900",
    # TMT and tech self-sufficiency
    "002415", "000977", "002230", "002475", "603501",
    # healthcare
    "600276", "000538", "600196",
    # resources
    "600111",
)
