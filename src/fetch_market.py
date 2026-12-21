#!/usr/bin/env python3
"""Fetch public crypto market data and compute dashboard metrics.

Only public, key-less REST endpoints are used:
  * Binance spot   https://api.binance.com  (fallback: https://data-api.binance.vision)
  * OKX            https://www.okx.com      (spot tickers, 1H candles, perpetual funding rates)
  * CoinGecko      https://api.coingecko.com (aggregated USD price, 7d change, market cap)

Output: docs/data.json

Usage:
    python src/fetch_market.py [--out docs/data.json]
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import requests

log = logging.getLogger("fetch_market")

CST = timezone(timedelta(hours=8), name="UTC+8")
USER_AGENT = "public-market-pulse/1.0"
TIMEOUT = 12.0
MAX_RETRIES = 4

# (base asset, display name, CoinGecko id)
ASSETS: list[tuple[str, str, str]] = [
    ("BTC", "Bitcoin", "bitcoin"),
    ("ETH", "Ethereum", "ethereum"),
    ("SOL", "Solana", "solana"),
    ("BNB", "BNB", "binancecoin"),
    ("XRP", "XRP", "ripple"),
    ("DOGE", "Dogecoin", "dogecoin"),
    ("ADA", "Cardano", "cardano"),
    ("TRX", "TRON", "tron"),
    ("LINK", "Chainlink", "chainlink"),
    ("AVAX", "Avalanche", "avalanche-2"),
    ("DOT", "Polkadot", "polkadot"),
    ("LTC", "Litecoin", "litecoin"),
    ("BCH", "Bitcoin Cash", "bitcoin-cash"),
    ("UNI", "Uniswap", "uniswap"),
    ("ATOM", "Cosmos", "cosmos"),
    ("NEAR", "NEAR Protocol", "near"),
    ("APT", "Aptos", "aptos"),
    ("SUI", "Sui", "sui"),
    ("FIL", "Filecoin", "filecoin"),
    ("ARB", "Arbitrum", "arbitrum"),
]

BINANCE_HOSTS = ["https://api.binance.com", "https://data-api.binance.vision"]
OKX = "https://www.okx.com"
COINGECKO = "https://api.coingecko.com"


class RateLimiter:
    """Thread-safe minimum-interval limiter (simple client-side throttle)."""

    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            sleep_for = self._last + self.min_interval - now
            if sleep_for > 0:
                time.sleep(sleep_for)
            self._last = time.monotonic()


class _Retryable(Exception):
    def __init__(self, msg: str, delay: float) -> None:
        super().__init__(msg)
        self.delay = delay


class _Blocked(Exception):
    """Endpoint refused this client/region; the caller should fall back."""


class HttpClient:
    """requests wrapper with retries, exponential backoff and 429 handling."""

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        self.limiters: dict[str, RateLimiter] = {
            "binance": RateLimiter(0.12),
            "okx": RateLimiter(0.15),
            "coingecko": RateLimiter(2.5),
        }
        self.stats: dict[str, int] = {"requests": 0, "retries": 0, "failures": 0}

    def get_json(self, url: str, *, group: str, params: dict[str, Any] | None = None) -> Any:
        last_err: Exception | None = None
        for attempt in range(MAX_RETRIES):
            self.limiters[group].wait()
            self.stats["requests"] += 1
            try:
                resp = self.session.get(url, params=params, timeout=TIMEOUT)
                if resp.status_code == 429 or resp.status_code in (418, 500, 502, 503, 504):
                    ra = resp.headers.get("Retry-After", "")
                    delay = float(ra) if ra.isdigit() else 1.5 * 2**attempt
                    raise _Retryable(f"HTTP {resp.status_code}", delay)
                if resp.status_code in (403, 451):
                    raise _Blocked(f"HTTP {resp.status_code} from {url}")
                resp.raise_for_status()
                return resp.json()
            except _Blocked:
                raise
            except _Retryable as exc:
                last_err = exc
                self.stats["retries"] += 1
                log.warning("%s -> %s, retry in %.1fs", url, exc, exc.delay)
                time.sleep(exc.delay)
            except (requests.RequestException, ValueError) as exc:
                last_err = exc
                self.stats["retries"] += 1
                delay = 1.0 * 2**attempt
                log.warning("%s -> %s, retry in %.1fs", url, exc.__class__.__name__, delay)
                time.sleep(delay)
        self.stats["failures"] += 1
        raise RuntimeError(f"giving up on {url}: {last_err}")


def _f(x: Any) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


@dataclass
class SourceStatus:
    name: str
    ok: bool = False
    endpoint: str = ""
    note: str = ""
    items: int = 0


@dataclass
class AssetRow:
    symbol: str
    name: str
    price: float | None = None
    change_24h_pct: float | None = None
    high_24h: float | None = None
    low_24h: float | None = None
    amplitude_24h_pct: float | None = None
    quote_volume_24h: float | None = None
    trades_24h: int | None = None
    realized_vol_24h_pct: float | None = None
    change_7d_pct: float | None = None
    market_cap_usd: float | None = None
    binance_price: float | None = None
    okx_price: float | None = None
    coingecko_price: float | None = None
    cross_spread_bps: float | None = None
    funding_rate_pct: float | None = None
    next_funding_utc8: str | None = None
    sparkline_48h: list[float] = field(default_factory=list)
    primary_source: str = ""


# ---------------------------------------------------------------- sources ---

def fetch_binance_tickers(http: HttpClient, status: SourceStatus) -> dict[str, dict[str, Any]]:
    symbols = json.dumps([f"{b}USDT" for b, _, _ in ASSETS], separators=(",", ":"))
    for host in BINANCE_HOSTS:
        try:
            data = http.get_json(f"{host}/api/v3/ticker/24hr", group="binance", params={"symbols": symbols})
            status.ok, status.endpoint, status.items = True, f"{host}/api/v3/ticker/24hr", len(data)
            status.note = ""
            return {d["symbol"]: d for d in data}
        except Exception as exc:  # noqa: BLE001 - fall back to next host
            log.warning("Binance host %s failed: %s", host, exc)
            status.note = f"{host}: {exc}"
    return {}


def fetch_binance_klines(http: HttpClient, host: str, base: str) -> list[float]:
    data = http.get_json(
        f"{host}/api/v3/klines", group="binance",
        params={"symbol": f"{base}USDT", "interval": "1h", "limit": 49},
    )
    return [float(k[4]) for k in data[:-1]]  # drop the still-forming candle


def fetch_okx_tickers(http: HttpClient, status: SourceStatus) -> dict[str, dict[str, Any]]:
    try:
        data = http.get_json(f"{OKX}/api/v5/market/tickers", group="okx", params={"instType": "SPOT"})
        rows = {d["instId"]: d for d in data.get("data", [])}
        status.ok, status.endpoint = True, f"{OKX}/api/v5/market/tickers?instType=SPOT"
        status.items = sum(1 for b, _, _ in ASSETS if f"{b}-USDT" in rows)
        return rows
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        log.warning("OKX tickers failed: %s", exc)
        return {}


def fetch_okx_candles(http: HttpClient, base: str) -> list[float]:
    data = http.get_json(
        f"{OKX}/api/v5/market/candles", group="okx",
        params={"instId": f"{base}-USDT", "bar": "1H", "limit": 49},
    )
    rows = list(reversed(data.get("data", [])))  # OKX returns newest first
    return [float(r[4]) for r in rows if r[8] == "1"]  # confirmed candles only


def fetch_okx_funding(http: HttpClient, base: str) -> tuple[float | None, str | None]:
    data = http.get_json(
        f"{OKX}/api/v5/public/funding-rate", group="okx", params={"instId": f"{base}-USDT-SWAP"},
    )
    rows = data.get("data") or []
    if not rows:
        return None, None
    rate = _f(rows[0].get("fundingRate"))
    ts = rows[0].get("fundingTime")
    nxt = datetime.fromtimestamp(int(ts) / 1000, tz=CST).strftime("%m-%d %H:%M") if ts else None
    return (rate * 100 if rate is not None else None), nxt


def fetch_coingecko(http: HttpClient, status: SourceStatus) -> dict[str, dict[str, Any]]:
    ids = ",".join(cg for _, _, cg in ASSETS)
    try:
        data = http.get_json(
            f"{COINGECKO}/api/v3/coins/markets", group="coingecko",
            params={"vs_currency": "usd", "ids": ids, "price_change_percentage": "24h,7d", "per_page": 250},
        )
        status.ok, status.endpoint, status.items = True, f"{COINGECKO}/api/v3/coins/markets", len(data)
        return {d["id"]: d for d in data}
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        log.warning("CoinGecko failed: %s", exc)
        return {}


# ---------------------------------------------------------------- metrics ---

def realized_vol_pct(closes: list[float], window: int = 24) -> float | None:
    """Std-dev of hourly log returns over the last N hours (window), scaled to 24h, in %."""
    closes = [c for c in closes if c and c > 0][-(window + 1):]
    if len(closes) < window // 2 + 1:
        return None
    rets = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    if len(rets) < 2:
        return None
    return statistics.stdev(rets) * math.sqrt(24) * 100


def cross_spread_bps(prices: Iterable[float | None]) -> float | None:
    """(max - min) / mean across available venues, in basis points."""
    ps = [p for p in prices if p and p > 0]
    if len(ps) < 2:
        return None
    return (max(ps) - min(ps)) / statistics.mean(ps) * 10_000


def _parallel(fn: Callable[[str], Any], bases: list[str], workers: int = 3) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {b: pool.submit(fn, b) for b in bases}
        for b, fut in futures.items():
            try:
                out[b] = fut.result()
            except Exception as exc:  # noqa: BLE001 - per-asset failure is non-fatal
                log.warning("%s failed for %s: %s", getattr(fn, "__name__", "task"), b, exc)
    return out


def build_dataset() -> dict[str, Any]:
    http = HttpClient()
    st_bn = SourceStatus("Binance spot")
    st_okx = SourceStatus("OKX spot")
    st_cg = SourceStatus("CoinGecko")

    bn = fetch_binance_tickers(http, st_bn)
    okx = fetch_okx_tickers(http, st_okx)
    cg = fetch_coingecko(http, st_cg)
    bases = [b for b, _, _ in ASSETS]

    klines: dict[str, list[float]] = {}
    kline_src = ""
    if st_bn.ok:
        host = st_bn.endpoint.split("/api/")[0]
        klines = _parallel(lambda b: fetch_binance_klines(http, host, b), bases)
        kline_src = "Binance 1h klines"
    if sum(1 for v in klines.values() if v) < len(bases) // 2 and st_okx.ok:
        klines = _parallel(lambda b: fetch_okx_candles(http, b), bases)
        kline_src = "OKX 1H candles"

    funding: dict[str, tuple[float | None, str | None]] = {}
    if st_okx.ok:
        funding = _parallel(lambda b: fetch_okx_funding(http, b), bases)

    rows: list[AssetRow] = []
    for base, name, cg_id in ASSETS:
        row = AssetRow(symbol=base, name=name)
        b = bn.get(f"{base}USDT")
        o = okx.get(f"{base}-USDT")
        c = cg.get(cg_id)

        if b:
            row.binance_price = _f(b.get("lastPrice"))
        if o:
            row.okx_price = _f(o.get("last"))
        if c:
            row.coingecko_price = _f(c.get("current_price"))
            row.change_7d_pct = _f(c.get("price_change_percentage_7d_in_currency"))
            row.market_cap_usd = _f(c.get("market_cap"))

        open_: float | None = None
        if b:
            row.primary_source = "Binance"
            row.price = row.binance_price
            row.change_24h_pct = _f(b.get("priceChangePercent"))
            row.high_24h, row.low_24h = _f(b.get("highPrice")), _f(b.get("lowPrice"))
            row.quote_volume_24h = _f(b.get("quoteVolume"))
            row.trades_24h = int(b["count"]) if b.get("count") is not None else None
            open_ = _f(b.get("openPrice"))
        elif o:
            row.primary_source = "OKX"
            row.price = row.okx_price
            open_ = _f(o.get("open24h"))
            row.high_24h, row.low_24h = _f(o.get("high24h")), _f(o.get("low24h"))
            row.quote_volume_24h = _f(o.get("volCcy24h"))
            if open_ and row.price:
                row.change_24h_pct = (row.price / open_ - 1) * 100
        elif c:
            row.primary_source = "CoinGecko"
            row.price = row.coingecko_price
            row.change_24h_pct = _f(c.get("price_change_percentage_24h"))
            row.high_24h, row.low_24h = _f(c.get("high_24h")), _f(c.get("low_24h"))
        else:
            log.warning("no data for %s from any source", base)
            continue

        if row.high_24h and row.low_24h:
            ref = open_ or row.low_24h
            row.amplitude_24h_pct = (row.high_24h - row.low_24h) / ref * 100 if ref else None

        closes = klines.get(base) or []
        row.sparkline_48h = [round(x, 8) for x in closes[-48:]]
        row.realized_vol_24h_pct = realized_vol_pct(closes)
        row.cross_spread_bps = cross_spread_bps([row.binance_price, row.okx_price, row.coingecko_price])
        if base in funding:
            row.funding_rate_pct, row.next_funding_utc8 = funding[base]
        rows.append(row)

    if not rows:
        raise SystemExit("all data sources failed; refusing to write an empty dataset")

    now = datetime.now(timezone.utc)
    changes = [r.change_24h_pct for r in rows if r.change_24h_pct is not None]
    vols = [r.quote_volume_24h for r in rows if r.quote_volume_24h is not None]
    spreads = [r.cross_spread_bps for r in rows if r.cross_spread_bps is not None]
    fundings = [r.funding_rate_pct for r in rows if r.funding_rate_pct is not None]
    by_chg = sorted((r for r in rows if r.change_24h_pct is not None), key=lambda r: r.change_24h_pct or 0.0)
    btc = next((r for r in rows if r.symbol == "BTC"), None)

    summary: dict[str, Any] = {
        "assets": len(rows),
        "advancers": sum(1 for x in changes if x > 0),
        "decliners": sum(1 for x in changes if x < 0),
        "median_change_24h_pct": statistics.median(changes) if changes else None,
        "total_quote_volume_24h": sum(vols) if vols else None,
        "top_gainer": {"symbol": by_chg[-1].symbol, "change_24h_pct": by_chg[-1].change_24h_pct} if by_chg else None,
        "top_loser": {"symbol": by_chg[0].symbol, "change_24h_pct": by_chg[0].change_24h_pct} if by_chg else None,
        "median_cross_spread_bps": statistics.median(spreads) if spreads else None,
        "max_cross_spread": max(
            ({"symbol": r.symbol, "bps": r.cross_spread_bps} for r in rows if r.cross_spread_bps is not None),
            key=lambda d: d["bps"] or 0.0, default=None),
        "avg_funding_rate_pct": statistics.mean(fundings) if fundings else None,
        "funding_assets": len(fundings),
        "btc_price": btc.price if btc else None,
        "btc_change_24h_pct": btc.change_24h_pct if btc else None,
        "btc_realized_vol_24h_pct": btc.realized_vol_24h_pct if btc else None,
    }

    return {
        "project": "public-market-pulse",
        "schema_version": 1,
        "generated_at_utc": now.isoformat(timespec="seconds"),
        "generated_at_utc8": now.astimezone(CST).strftime("%Y-%m-%d %H:%M:%S UTC+8"),
        "quote_currency_note": "Binance/OKX prices are USDT pairs; CoinGecko prices are aggregated USD.",
        "kline_source": kline_src,
        "sources": [asdict(s) for s in (st_bn, st_okx, st_cg)],
        "http_stats": http.stats,
        "summary": summary,
        "assets": [asdict(r) for r in rows],
        "disclaimer": "Public read-only market data for informational purposes only. Not investment advice.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "docs" / "data.json"))
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    data = build_dataset()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(out)

    s = data["summary"]
    log.info("wrote %s | assets=%d | sources=%s | http=%s | %s", out, s["assets"],
             {x["name"]: x["ok"] for x in data["sources"]}, data["http_stats"], data["generated_at_utc8"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
