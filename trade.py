"""One trading session: gather, replay, infer, rebalance.

Threads a single ``as_of`` through every step, so the same function
can run on historical data for backtesting. No network here: the
market comes from the local snapshot.
"""
from datetime import date

from account import Account, Ledger, replay
from beliefs import infer
from market import gather, latest_close, load_names
from orders import Orders, Rules, rebalance


def trade(as_of: date, ledger: Ledger,
          rules: Rules = Rules()) -> tuple[Account, Orders]:
    """Run one session as of a date: state in, account and orders out."""
    # update watchlist
    # refresh database
    market = gather(as_of)
    names = load_names()
    prices = {symbol: latest_close(market, symbol) for symbol in market}
    account = replay(ledger, as_of, names=names, prices=prices)
    beliefs = infer(market)
    orders = rebalance(account, beliefs, rules, as_of)
    # execute orders
    # update ledger
    return account, orders

def test() -> None:

    from account import LEDGER, Fill, Side
    from report import report

    as_of = date(2026, 8, 25)
    rules = Rules()

    # a fresh account: the opening cash flow only
    account, orders = trade(as_of, LEDGER, rules)
    first = report(account, orders, rules, as_of,
                   names=load_names(), market=gather(as_of))
    print(first)
    assert orders and all(order.side is Side.BUY for order in orders)
    assert "violations: none" in first

    # the next session, a few days after the ticket was executed by hand:
    # the fills are appended to the ledger, and the same pipeline sees them;
    # one position was filled over its cap, so the risk picture must name it
    ledger = LEDGER + (
        Fill("000001", date(2026, 8, 26), Side.BUY, 2000, 11.73),
        Fill("600036", date(2026, 8, 26), Side.BUY, 300, 39.80),
    )
    later = date(2026, 9, 1)  # next Tuesday
    account, orders = trade(later, ledger, rules)
    second = report(account, orders, rules, later,
                    names=load_names(), market=gather(later))
    print(second)
    assert "000001" in second and "over cap" in second

if __name__ == "__main__":

    test()
