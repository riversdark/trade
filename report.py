"""Render the session report: the risk picture and the order ticket.

The report only reads the account and the proposed batch; it never
changes them, and it never places anything.
"""
from datetime import date

from account import LEDGER, Account, Lot, Position, Side, replay
from inference import infer
from market import gather, load_names, mark
from orders import Orders, Rules, rebalance


def _violations(account: Account, rules: Rules) -> list[str]:
    """Rule breaches in the current account: thin reserve, over-cap weight."""
    if not account.equity:
        return []
    violations = []
    reserve = rules.cash_reserve * account.equity
    if account.cash < reserve:
        violations.append(
            f"cash below reserve: {account.cash:.2f} < {reserve:.2f} "
            f"({rules.cash_reserve:.0%} of equity)")
    for position in account.positions:
        if position.value > rules.max_position * account.equity:
            violations.append(
                f"{position.symbol} {position.name} over cap: "
                f"{position.value / account.equity:.1%} "
                f"> {rules.max_position:.0%}")
    return violations


def report(account: Account, orders: Orders, rules: Rules,
           as_of: date, *, names: dict[str, str]) -> str:
    """Render the session report: risk picture first, then the ticket."""
    lines = [f"session {as_of}", "risk:"]
    lines.append(f"  equity {account.equity:.2f}")
    lines.append(f"  cash {account.cash:.2f} ({account.cash_weight:.1%})")
    if account.positions:
        largest = max(account.positions, key=lambda p: p.value)
        lines.append(f"  largest {largest.symbol} {largest.name} "
                     f"{largest.value / account.equity:.1%} of equity")
    else:
        lines.append("  largest n/a")
    violations = _violations(account, rules)
    if violations:
        lines.append("  violations:")
        lines.extend(f"    - {violation}" for violation in violations)
    else:
        lines.append("  violations: none")
    if orders:
        lines.append("ticket:")
        lines.extend(
            f"  {order.side.value.upper():>4} {order.quantity:>6} "
            f"{order.symbol} {names[order.symbol]} @ {order.price:.2f} "
            f"- {order.reason}"
            for order in orders
        )
    else:
        lines.append("ticket: (none)")
    cash_used = sum(order.quantity * order.price for order in orders
                    if order.side is Side.BUY)
    cash_freed = sum(order.quantity * order.price for order in orders
                     if order.side is Side.SELL)
    lines.append(f"cash: -{cash_used:.2f} used, +{cash_freed:.2f} released")
    return "\n".join(lines)

def test() -> None:

    # TODO: build through trade() via a local import; this rebuilds the
    # session composition that trade() already owns.
    as_of = date(2026, 8, 25)
    market = gather(as_of)
    names = load_names()
    prices = {symbol: mark(market, symbol) for symbol in market}
    account = replay(LEDGER, as_of, names=names, prices=prices)
    rules = Rules()
    orders = rebalance(account, infer(market), rules, as_of)

    print(report(account, orders, rules, as_of, names=names))

    # a breached account is named: thin reserve and an over-cap position
    breached = Account(
        cash=1000.0,
        positions=(Position("AAA", "A",
                            (Lot(date(2026, 8, 20), 1000, 10.0),),
                            price=12.0),),
    )
    text = report(breached, (), rules, as_of, names={"AAA": "A"})
    assert "below reserve" in text and "over cap" in text

    print("Report tests passed.")

if __name__ == "__main__":

    test()
