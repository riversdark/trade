"""One trading session: gather, replay, infer, rebalance.

Threads a single ``as_of`` through every step, so the same function
can run on historical data for backtesting. No network here: the
market comes from the local snapshot.
"""
from datetime import date

from market import gather, load_names, mark
from account import Account, LEDGER, replay, Side
from inference import infer
from orders import Orders, Rules, rebalance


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

    print(f"session {as_of}: equity {account.equity:.2f}, "
          f"cash {account.cash:.2f} ({account.cash_weight:.1%}), "
          f"{len(account.positions)} position(s)")

    for position in account.positions:
        print(f"  {position.symbol} {position.name}: "
              f"{position.quantity} sh @ {position.price:.2f}, "
              f"value {position.value:.2f}, pnl {position.pnl:+.2f}")

    print(f"{len(orders)} order(s):")
    for order in orders:
        print(f"  {order.side.value.upper():>4} {order.quantity:>6} "
              f"{order.symbol} @ {order.price:.2f} - {order.reason}")

    cash_used = sum(order.quantity * order.price for order in orders
                    if order.side is Side.BUY)
    cash_freed = sum(order.quantity * order.price for order in orders
                     if order.side is Side.SELL)
    print(f"cash: -{cash_used:.2f} buys, +{cash_freed:.2f} sells")

if __name__ == "__main__":

    test()
