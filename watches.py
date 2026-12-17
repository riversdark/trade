"""The hand-picked universe for the 100K paper account, grouped by theme.

The high-volatility TMT/resource names are kept deliberately, with
the position cap as the risk control.

`WATCHLIST` is what the account may hold. `INDICES` are watched for the
market picture and are never traded, so they stay out of `WATCHLIST`: the
order logic treats anything in here as buyable.

Index codes carry their exchange prefix, because the six digits alone
are not enough: index 000001 is Shanghai's 上证指数 while stock 000001 is
Shenzhen's 平安银行.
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

INDICES: tuple[str, ...] = (
    "sh000001",     # 上证指数
    "sz399001",     # 深证成指
)
