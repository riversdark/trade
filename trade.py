"""One trading session: gather, replay, infer, rebalance.

Threads a single ``as_of`` through every step, so the same function
can run on historical data for backtesting. No network here: the
market comes from the local snapshot.
"""
from datetime import date

from account import LEDGER, Account, replay
from inference import infer
from market import gather, load_names, mark
from orders import Orders, Rules, rebalance
from report import report


# TODO: pass the ledger in; LEDGER is a session input hidden as a global.
def trade(as_of: date, rules: Rules = Rules()) -> tuple[Account, Orders]:
    """Run one session as of a date: state in, account and orders out."""
    market = gather(as_of)
    names = load_names()
    prices = {symbol: mark(market, symbol) for symbol in market}
    account = replay(LEDGER, as_of, names=names, prices=prices)
    beliefs = infer(market)
    orders = rebalance(account, beliefs, rules, as_of)
    return account, orders

def test() -> None:

    as_of = date(2026, 8, 25)
    account, orders = trade(as_of)
    print(report(account, orders, Rules(), as_of, names=load_names()))

if __name__ == "__main__":

    test()
