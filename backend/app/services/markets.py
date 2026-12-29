"""Market & ticker context service powered by yfinance with graceful fallback."""

from __future__ import annotations

import asyncio
import re

from app.core.logging import logger
from app.models.schemas import MarketSnapshot

KEYWORD_TICKERS: dict[str, tuple[str, str]] = {
    "nvidia": ("NVDA", "NVIDIA"),
    "apple": ("AAPL", "Apple"),
    "microsoft": ("MSFT", "Microsoft"),
    "google": ("GOOGL", "Alphabet"),
    "alphabet": ("GOOGL", "Alphabet"),
    "amazon": ("AMZN", "Amazon"),
    "meta": ("META", "Meta Platforms"),
    "tesla": ("TSLA", "Tesla"),
    "amd": ("AMD", "AMD"),
    "intel": ("INTC", "Intel"),
    "tsmc": ("TSM", "TSMC"),
    "qualcomm": ("QCOM", "Qualcomm"),
    "broadcom": ("AVGO", "Broadcom"),
    "palantir": ("PLTR", "Palantir"),
    "netflix": ("NFLX", "Netflix"),
    "salesforce": ("CRM", "Salesforce"),
    "oracle": ("ORCL", "Oracle"),
    "ibm": ("IBM", "IBM"),
    "openai": ("MSFT", "Microsoft (OpenAI)"),
    "anthropic": ("AMZN", "Amazon (Anthropic)"),
    "bitcoin": ("BTC-USD", "Bitcoin"),
    "btc": ("BTC-USD", "Bitcoin"),
    "ethereum": ("ETH-USD", "Ethereum"),
    "crypto": ("BTC-USD", "Bitcoin"),
    "gold": ("GC=F", "Gold Futures"),
    "oil": ("CL=F", "WTI Crude Oil"),
    "battery": ("TSLA", "Tesla"),
    "batteries": ("TSLA", "Tesla"),
    "ev": ("TSLA", "Tesla"),
    "solid-state": ("QS", "QuantumScape"),
    "ai": ("NVDA", "NVIDIA"),
    "semiconductor": ("SMH", "VanEck Semiconductor ETF"),
    "chips": ("SMH", "VanEck Semiconductor ETF"),
    "fed": ("SPY", "S&P 500 ETF"),
    "market": ("SPY", "S&P 500 ETF"),
    "markets": ("QQQ", "Nasdaq-100 ETF"),
    "india": ("^NSEI", "NIFTY 50"),
    "nifty": ("^NSEI", "NIFTY 50"),
    "sensex": ("^BSESN", "BSE SENSEX"),
    "infosys": ("INFY", "Infosys"),
    "tata": ("TATAMOTORS.NS", "Tata Motors"),
    "reliance": ("RELIANCE.NS", "Reliance Industries"),
}


def detect_tickers(topic: str, context_text: str = "", limit: int = 3) -> list[tuple[str, str]]:
    blob = f"{topic} {context_text}".lower()
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    # Explicit $TICKER tags first
    for sym in re.findall(r"\$([A-Z]{1,5})\b", f"{topic} {context_text}"):
        if sym not in seen:
            seen.add(sym)
            found.append((sym, sym))
    for keyword, (symbol, name) in KEYWORD_TICKERS.items():
        if re.search(rf"\b{re.escape(keyword)}\b", blob) and symbol not in seen:
            seen.add(symbol)
            found.append((symbol, name))
        if len(found) >= limit:
            break
    return found[:limit]


def _fetch_ticker_sync(symbol: str, fallback_name: str) -> MarketSnapshot | None:
    try:
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        hist = ticker.history(period="7d", interval="1d")
        if hist is None or hist.empty:
            return None
        closes = [round(float(x), 2) for x in hist["Close"].dropna().tolist()]
        if not closes:
            return None
        last = closes[-1]
        prev = closes[-2] if len(closes) >= 2 else last
        change_pct = round(((last - prev) / prev) * 100, 2) if prev else 0.0
        currency = "INR" if symbol.endswith(".NS") or symbol in {"^NSEI", "^BSESN"} else "USD"
        return MarketSnapshot(
            symbol=symbol,
            name=fallback_name,
            price=last,
            change_pct=change_pct,
            currency=currency,
            sparkline=closes[-7:],
        )
    except Exception as exc:
        logger.debug(f"yfinance lookup skipped for {symbol}: {exc}")
        return None


async def fetch_market_context(topic: str, context_text: str = "") -> list[MarketSnapshot]:
    targets = detect_tickers(topic, context_text, limit=3)
    if not targets:
        return []
    loop = asyncio.get_running_loop()
    tasks = [loop.run_in_executor(None, _fetch_ticker_sync, sym, name) for sym, name in targets]
    try:
        results = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=8.0)
    except TimeoutError:
        return []
    snapshots: list[MarketSnapshot] = []
    for res in results:
        if isinstance(res, MarketSnapshot):
            snapshots.append(res)
    return snapshots
