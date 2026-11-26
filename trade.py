"""One trading session: gather, replay, infer, rebalance.

Threads a single ``as_of`` through every step, so the same function
can run on historical data for backtesting. No network here: the
market comes from the local snapshot.
"""
from datetime import date

from account import LEDGER, Account, Fill, Ledger, Side, replay
from inference import infer
from market import gather, load_names, mark
from orders import Orders, Rules, rebalance
from report import report


def trade(as_of: date, ledger: Ledger, rules: Rules = Rules()) -> tuple[Account, Orders]:
    """Run one session as of a date: state in, account and orders out."""
    market = gather(as_of)
    names = load_names()
    prices = {symbol: mark(market, symbol) for symbol in market}
    account = replay(ledger, as_of, names=names, prices=prices)
    beliefs = infer(market)
    orders = rebalance(account, beliefs, rules, as_of)
    return account, orders

def test() -> None:

    as_of = date(2026, 8, 25) # Tuesday
    rules = Rules()

    # a fresh account: the opening cash flow only
    account, orders = trade(as_of, LEDGER, rules)
    print(report(account, orders, rules, as_of, names=load_names()))

    # the next session, a few days after the ticket was executed by hand:
    # the fills are appended to the ledger, and the same pipeline sees them;
    # one position was filled over its cap, so the risk picture must name it
    ledger = LEDGER + (
        Fill("000001", date(2026, 8, 26), Side.BUY, 2000, 11.73),
        Fill("600036", date(2026, 8, 26), Side.BUY, 300, 39.80),
    )
    later = date(2026, 9, 1)  # next Tuesday
    account, orders = trade(later, ledger, rules)
    print(report(account, orders, rules, later, names=load_names()))

if __name__ == "__main__":

    test()
