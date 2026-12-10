# Agent instructions

## project

A research-first, risk-aware trading system for Chinese A-shares. Python scripts are the source of truth for implementation and runnable examples; `trade.org` holds background, design reasoning, and research. Execution is manual: a session ends with a ticket that a human places by hand.

The session flow is the `<<wish-trade>>` list under `* wishful plan` in `trade.org`; `trade.py` implements it, and the list marks steps that are still planned.

## progress

Current status: working on v0.2.

minor milestone v0.1:
- the complete forward decision pipeline.
- simplistic trading logic just to keep the logic flow complete.

minor milestone v0.2:
- update to minimal realistic trading logic. 

major milestone v1:
- A complete paper-trading loop.
- A some-what competent trading logic.

## commands

Run from this folder with the local virtual environment at `.venv`:

- Run a module and its examples: `.venv/bin/python <module>.py`. `watches.py` has no `__main__`; check it with `.venv/bin/python -c 'import watches'`.
- `source.py` runs its live endpoint checks with no arguments. Use `.venv/bin/python source.py refresh [symbol ...]` to deliberately update saved market data; no symbol means the whole watchlist.
- Modules other than `source.py` read the local snapshot in `bars/`. Do not refresh data unless the user asks.

## session ritual

Start each session the same way:

1. Check `git status` and read the human's latest edits; preserve them.
2. Read `* now` in `trade.org`: the current milestone, the next three questions, and what is out of scope.
3. Run `.venv/bin/python trade.py` to see one end-to-end session.
4. Pick one question from `* now` and state what "done" means before changing code.
5. Check the change with the relevant module's `test()`, `.venv/bin/ruff check .`, and the end-to-end run.

## current modules

- `watches.py` — watchlist.
- `source.py` — the only network-facing module; fetches and writes market snapshots.
- `market.py` — point-in-time market data; `gather()` omits symbols with no bars by `as_of`.
- `account.py` — account and ledger; `LEDGER` is the current account history.
- `beliefs.py` — beliefs inferred from the market snapshot; instruments without adjusted closes are omitted.
- `orders.py` — rebalance rules and manual order intentions.
- `trade.py` — one trading session: gather → replay → infer → rebalance; `test()` prints the session report.
- `report.py` — renders the session report: risk picture and order ticket.

Planned work:

- `report.py` — first version renders the risk picture and ticket; historical performance, drawdown, attribution, benchmark comparison remain open (need a time-series design).
- Backtest driver — not implemented; replay a ledger against historical `gather(as_of)` data.

Nothing in the `gather → replay → signal → orders → ticket` path may call the network or use `source.py`.

## source and design notes

Python modules hold the implementation and runnable examples. `trade.org` holds design logic and research, not duplicate implementations or runnable examples; it retains no source blocks.

To locate a definition, search the Python files, for example `rg '^def replay' .`. To find design reasoning, search `trade.org`. The Org headings provide its outline: `grep -n '^\* ' trade.org`.

Data lives outside the code: `bars/raw/` and `bars/qfq/` hold one CSV per symbol (unadjusted / 前复权), and `bars/names.csv` holds names. Only `source.py` writes them; everything else reads.

## script conventions

- Order definitions by dependency so the script reads top to bottom. Import order is managed by ruff (isort); run `.venv/bin/ruff check --fix .` to fix or verify.
- Import with `from <module> import <names>`, never `import <module>`. That leaves the module name unbound, so its lowercase word is free for a value of its type; mix the styles and a local does shadow a module handle (ruff reports `F821`/`F823`). No abbreviations for these names (`mkt`, `acct`, `blfs`): the full word is safe.
- Keep explanations close to the code. Use brief comments and one-line docstrings for local intent; put longer design reasoning in `trade.org`.
- Keep examples small and offline by default. Each module's `test()` should be a runnable demonstration under `if __name__ == "__main__":`. The deliberate exception is `source.py`, whose no-argument checks call live endpoints and write only to temporary test directories.
- Use exact `==` for quantities, cash, and marked values that are integer sums. Use `math.isclose` for divided values such as cost per share, weights, and returns.
- One word, one meaning: `price` is the noun for a value per share (`Lot`, `Fill`, `Order`, `Position`, `Belief`); `market.latest_close` is the verb that reads today's price. Do not use `mark` as a noun.
- A module is named for the artifact it defines: `market.py` defines `Market`, `account.py` defines `Account`, `beliefs.py` defines `Beliefs`. Singular when the artifact is one structure (`market`, `account`, `report`), plural when it is a collection (`orders`, `watches`, `beliefs`). Some modules are a noun with no verb -- `watches.py` is configuration.

## working with the human

This is a human-in-the-loop project. The human owns the design and development direction.

- The human may edit between steps; re-check before each step, not only at session start.
- Work on one agreed task at a time. Make the smallest coherent change, then explain what changed, why, and how it was checked.
- Do not silently expand the task into later modules, broad rewrites, or speculative architecture. Discuss consequential design choices; use judgment for routine implementation details.
- Keep reasoning visible in plain language. Aim for concise code, clear logic, and edge cases that fail loudly.
- Build gradually so the human can review and steer the work.
