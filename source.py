import csv
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from market import STORE
from watches import INDICES, WATCHLIST

KLINE = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
QUOTE = "https://qt.gtimg.cn/q="
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) notes-trade/0.1"}

DEPTH = 640     # rows per request -- the endpoint cap
TARGET = 1260   # rows to collect: about five trading years
DELAY = 0.35    # Seconds between symbol requests
BATCH = 50      # symbols per quote request
RETRIES = 3

SERIES = ("raw", "qfq")
ADJUST = {"raw": "", "qfq": "qfq"}
EXCHANGES = ("sh", "sz", "bj")

def market_code(symbol: str) -> str:
    """A-share symbol -> Tencent's market-prefixed code.

    An index code already carries its exchange, and it has to: 000001 means
    平安银行 on Shenzhen and 上证指数 on Shanghai.
    """
    if symbol.startswith(EXCHANGES):
        return symbol
    if symbol.startswith(("6", "9")):
        return f"sh{symbol}"
    if symbol.startswith(("4", "8")):
        return f"bj{symbol}"
    return f"sz{symbol}"

def get(url: str, *, encoding: str = "utf-8") -> str:
    """One GET, retried, so a dropped connection is not a data gap."""
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=HEADERS),
                    timeout=20) as response:
                return response.read().decode(encoding, errors="replace")
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            if attempt == RETRIES - 1:
                raise
            time.sleep(DELAY * 2 ** attempt)
    raise AssertionError("unreachable")

def fetch_bars(symbol: str, adjust: str) -> list[list]:
    """Fetch one complete daily series, oldest first, paging back from today.

    One request returns at most DEPTH rows ending at the given date, so the
    older pages are asked for by ending them at the oldest row fetched so far.
    The 前复权 values are anchored to today rather than to the window, so pages
    stitch without re-basing: overlapping days come back identical. An index has
    no 除权除息, so the endpoint answers a qfq request with its plain rows.
    """
    code = market_code(symbol)
    until = date.today().isoformat()
    rows: dict[str, list] = {}
    while True:
        url = f"{KLINE}?param={code},day,1900-01-01,{until},{DEPTH},{adjust}"
        data = json.loads(get(url))["data"][code]
        page = data.get(f"{adjust}day") or data["day"]
        oldest = min(row[0] for row in page)
        fresh = sum(1 for row in page if row[0] not in rows)
        rows.update({row[0]: row for row in page})
        if len(rows) >= TARGET or not fresh or len(page) < DEPTH:
            break
        time.sleep(DELAY)
        until = oldest
    return [rows[day] for day in sorted(rows)]

def write_bars(symbol: str, adjust: str, path: Path) -> None:
    """Fetch, normalize, and store one complete daily series."""
    rows = fetch_bars(symbol, adjust)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("date", "open", "high", "low", "close", "volume"))
        writer.writerows(
            (row[0], row[1], row[3], row[4], row[2], int(float(row[5])))
            for row in rows
        )
    print(f"{adjust or 'raw':>3} {symbol} {len(rows):>4} bars "
          f"{rows[0][0]} .. {rows[-1][0]}")

def write_names(symbols: tuple[str, ...], path: Path) -> None:
    """Fetch, merge, and store names for the selected symbols."""
    # Key the table by our own symbol, not by the code in the payload: index and
    # stock can share six digits, so only the request's own code is unambiguous.
    of_code = {market_code(symbol): symbol for symbol in symbols}
    fetched: dict[str, str] = {}
    for start in range(0, len(of_code), BATCH):
        chunk = sorted(of_code)[start:start + BATCH]
        text = get(QUOTE + ",".join(chunk), encoding="gbk")
        for line in text.split(";"):
            head, _, payload = line.strip().partition("=")
            fields = payload.split("~")
            symbol = of_code.get(head.removeprefix("v_"))
            if symbol and fields[0].startswith('"') and len(fields) > 3:
                fetched[symbol] = "".join(fields[1].split())

    stored: dict[str, str] = {}
    if path.exists():
        with open(path, newline="") as handle:
            stored = {row["symbol"]: row["name"]
                      for row in csv.DictReader(handle)}
    names = stored | fetched
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("symbol", "name"))
        writer.writerows(sorted(names.items()))
    print(f"names {len(names)} symbols stored")

def refresh(symbols: tuple[str, ...] = (), series: tuple[str, ...] = SERIES) -> None:
    """Refresh every selected symbol and series."""
    symbols = symbols or WATCHLIST + INDICES
    for name in series:
        for symbol in symbols:
            write_bars(symbol, ADJUST[name], STORE / name / f"{symbol}.csv")
            time.sleep(DELAY)
    write_names(symbols, STORE / "names.csv")

def test() -> None:
    """Fetch sample responses and exercise the snapshot writers."""
    from tempfile import TemporaryDirectory
    from urllib.parse import urlparse

    parsed = urlparse(KLINE)
    assert parsed.scheme == "https" and parsed.hostname == "web.ifzq.gtimg.cn"
    assert RETRIES > 1 and DELAY > 0
    print(f"politeness: {RETRIES} tries, {DELAY}s pacing, {BATCH} names/request")

    wire = get(f"{KLINE}?param=sz000528,day,1900-01-01,"
               f"{date.today().isoformat()},{DEPTH},qfq")
    rows = json.loads(wire)["data"]["sz000528"]["qfqday"]
    assert rows
    print(f"get returns {type(wire).__name__} type.")
    print(f"First row response (OCHLV): {rows[0]}")

    assert market_code("000528") == "sz000528"
    assert market_code("600519") == "sh600519"
    assert market_code("830799") == "bj830799"
    assert market_code("sh000001") == "sh000001"
    print("codes: 000528 -> sz, 600519 -> sh, 830799 -> bj, sh000001 unchanged")

    paged = fetch_bars("000528", "qfq")
    days = [row[0] for row in paged]
    assert len(paged) > DEPTH, f"{len(paged)} rows: paging did not go past one request"
    assert days == sorted(days) and len(days) == len(set(days))
    assert TARGET // DEPTH * DEPTH <= len(paged) < TARGET + DEPTH
    print(f"paged: {len(paged)} rows {days[0]} .. {days[-1]}, "
          f"{(len(paged) + DEPTH - 1) // DEPTH} requests of at most {DEPTH}")

    index = fetch_bars("sh000001", "qfq")     # an index has no qfq series
    assert len(index) > DEPTH and float(index[-1][2]) > 1000
    print(f"index: sh000001 {len(index)} rows, last close {index[-1][2]}")

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "qfq" / "000528.csv"
        write_bars("000528", "qfq", path)
        lines = path.read_text().splitlines()
        assert lines[0] == "date,open,high,low,close,volume"
        assert len(lines[1].split(",")) == 6
        assert len(lines) - 1 > DEPTH
        print(lines[:2])

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "names.csv"
        path.write_text("symbol,name\n999999,existing\n")
        write_names(("000528", "000001", "sh000001"), path)
        with open(path, newline="", encoding="utf-8") as handle:
            names = {row["symbol"]: row["name"]
                     for row in csv.DictReader(handle)}
        assert names["999999"] == "existing"
        assert names["000528"] and names["000001"] == "平安银行"
        assert names["sh000001"] == "上证指数"      # same six digits, other market
        print(names)
    print("Source tests passed.")

if __name__ == "__main__":

    match sys.argv[1:]:
        case []:
            test()
        case ["refresh", *symbols]:
            refresh(tuple(symbols))
        case _:
            raise SystemExit("usage: python source.py [refresh [symbol ...]]")
