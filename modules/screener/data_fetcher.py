from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

try:
    import yfinance as yf
except ImportError:
    yf = None

from modules.screener.schemas import DataQuality
from modules.screener.provenance import (SnapshotProvenance, make_price_provenance, make_fundamental_provenance, make_indicator_provenance, make_unavailable_provenance, IST)
from modules.technical import compute_indicators, get_signal, compute_extended_indicators, detect_candlestick_patterns
from modules.finance import _fetch_twelve_data, _fetch_ticker_data, get_options_chain, get_open_interest_summary

logger = logging.getLogger(__name__)

_GLOBAL_CACHE: dict[str, tuple[StockSnapshot, float]] = {}
_GLOBAL_CACHE_LOCK = threading.Lock()

@dataclass
class StockSnapshot:
    symbol: str
    price: float
    prev_close: float
    change_pct: float
    # Fundamentals
    eps: float | None = None
    pe: float | None = None
    pb: float | None = None
    ps: float | None = None
    ev_ebitda: float | None = None
    roe: float | None = None
    roa: float | None = None
    debt_equity: float | None = None
    dividend_yield: float | None = None
    revenue_growth: float | None = None
    profit_margin: float | None = None
    market_cap: float | None = None
    beta: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    # Technical
    indicators: dict = field(default_factory=dict)
    candlestick_patterns: list = field(default_factory=list)
    # Options
    options_data: dict | None = None
    # OHLCV DataFrame (for SMC/institutional engines)
    ohlcv_df: object = None  # pd.DataFrame, typed as object to avoid import issues
    # Meta
    data_quality: DataQuality = DataQuality.FULL
    fetched_at: datetime | None = None
    exchange: str = "NSE"
    currency: str = "INR"
    provenance: SnapshotProvenance | None = None

class DataFetcher:
    def __init__(self, max_workers: int = 12, cache_ttl: int = 300):
        self.max_workers = max_workers
        self.cache_ttl = cache_ttl

    def _cache_key(self, symbol: str, include_options: bool = False) -> str:
        return f"{symbol}:opt={int(bool(include_options))}"

    def _is_cache_valid(self, symbol: str, include_options: bool = False) -> bool:
        key = self._cache_key(symbol, include_options)
        with _GLOBAL_CACHE_LOCK:
            if key in _GLOBAL_CACHE:
                _, cached_time = _GLOBAL_CACHE[key]
                if time.time() - cached_time < self.cache_ttl:
                    return True
            # A cached snapshot WITH options can also satisfy a request without options
            if not include_options:
                opt_key = self._cache_key(symbol, True)
                if opt_key in _GLOBAL_CACHE:
                    _, cached_time = _GLOBAL_CACHE[opt_key]
                    if time.time() - cached_time < self.cache_ttl:
                        return True
        return False

    def invalidate_cache(self, symbol: str | None = None):
        with _GLOBAL_CACHE_LOCK:
            if symbol is None:
                _GLOBAL_CACHE.clear()
            else:
                for k in (symbol, self._cache_key(symbol, False), self._cache_key(symbol, True)):
                    _GLOBAL_CACHE.pop(k, None)

    def fetch_single(self, symbol: str, include_options: bool = False) -> StockSnapshot | None:
        cache_key = self._cache_key(symbol, include_options)
        if self._is_cache_valid(symbol, include_options):
            with _GLOBAL_CACHE_LOCK:
                if cache_key in _GLOBAL_CACHE:
                    return _GLOBAL_CACHE[cache_key][0]
                if not include_options:
                    opt_key = self._cache_key(symbol, True)
                    if opt_key in _GLOBAL_CACHE:
                        return _GLOBAL_CACHE[opt_key][0]

        try:
            if symbol.endswith('.NS'):
                exchange, currency = "NSE", "INR"
            elif symbol.endswith('.BO'):
                exchange, currency = "BSE", "INR"
            else:
                exchange, currency = "US", "USD"

            # Fetch Live Price
            price_data = _fetch_ticker_data(symbol)
            if not price_data or 'price' not in price_data or not price_data.get('price'):
                with _GLOBAL_CACHE_LOCK:
                    if cache_key in _GLOBAL_CACHE:
                        return _GLOBAL_CACHE[cache_key][0]
                logger.error(f"[{symbol}] Failed to fetch price data.")
                return None
            
            price = price_data.get('price', 0.0)
            prev_close = price_data.get('previous_close', price)
            change_pct = price_data.get('change_percent', 0.0)

            snapshot = StockSnapshot(
                symbol=symbol,
                price=price,
                prev_close=prev_close,
                change_pct=change_pct,
                exchange=exchange,
                currency=currency,
                fetched_at=datetime.now()
            )

            now_ist = datetime.now(IST)
            provenance = SnapshotProvenance(symbol=symbol, exchange_qualified=f"{exchange}:{symbol.replace('.NS','').replace('.BO','')}", snapshot_retrieved_at=now_ist)
            provenance.add(make_price_provenance(
                symbol=symbol, exchange=exchange, value=price, currency=currency,
                source='yfinance', retrieved_at=now_ist,
            ))

            missing_fundamentals = False
            missing_technicals = False

            # Fetch Fundamentals
            try:
                ticker = yf.Ticker(symbol)
                info = ticker.info
                if info:
                    snapshot.eps = info.get('trailingEps') or info.get('forwardEps')
                    snapshot.pe = info.get('trailingPE') or info.get('forwardPE')
                    snapshot.pb = info.get('priceToBook')
                    snapshot.ps = info.get('priceToSalesTrailing12Months')
                    snapshot.ev_ebitda = info.get('enterpriseToEbitda')
                    snapshot.roe = info.get('returnOnEquity')
                    snapshot.roa = info.get('returnOnAssets')
                    raw_de = info.get('debtToEquity')
                    # yfinance reports debtToEquity as a percentage (e.g. 45.0 = 0.45x ratio)
                    snapshot.debt_equity = (raw_de / 100.0) if isinstance(raw_de, (int, float)) else None
                    snapshot.dividend_yield = info.get('dividendYield')
                    snapshot.revenue_growth = info.get('revenueGrowth')
                    snapshot.profit_margin = info.get('profitMargins')
                    snapshot.market_cap = info.get('marketCap')
                    snapshot.beta = info.get('beta')
                    snapshot.high_52w = info.get('fiftyTwoWeekHigh')
                    snapshot.low_52w = info.get('fiftyTwoWeekLow')
                    mrq = info.get('mostRecentQuarter')
                    lfye = info.get('lastFiscalYearEnd')
                    fund_retrieved = datetime.now(IST)
                    for metric_name, field_name, unit in [
                        ('trailing_eps', 'trailingEps', currency),
                        ('pe_ratio', 'trailingPE', 'ratio'),
                        ('pb_ratio', 'priceToBook', 'ratio'),
                        ('ps_ratio', 'priceToSalesTrailing12Months', 'ratio'),
                        ('ev_ebitda', 'enterpriseToEbitda', 'ratio'),
                        ('roe', 'returnOnEquity', 'ratio'),
                        ('roa', 'returnOnAssets', 'ratio'),
                        ('debt_equity', 'debtToEquity', 'ratio'),
                        ('market_cap', 'marketCap', currency),
                    ]:
                        val = snapshot.debt_equity if metric_name == 'debt_equity' else info.get(field_name)
                        provenance.add(make_fundamental_provenance(
                            symbol=symbol, exchange=exchange, metric=metric_name,
                            value=val, unit=unit, retrieved_at=fund_retrieved,
                            most_recent_quarter=mrq, last_fiscal_year_end=lfye,
                        ))
                else:
                    missing_fundamentals = True
            except Exception as e:
                logger.warning(f"[{symbol}] Error fetching fundamentals: {e}")
                missing_fundamentals = True

            # Fetch Technicals (use 1y so >=200 trading days are available for EMA200)
            try:
                indicators = compute_extended_indicators(symbol, "1y")
                if indicators:
                    if "price" not in indicators or indicators.get("price") is None:
                        indicators["price"] = indicators.get("current_price") or price
                    snapshot.indicators = indicators
                    if "patterns" in indicators and indicators["patterns"]:
                        snapshot.candlestick_patterns = indicators["patterns"]
                    ind_time = datetime.now(IST)
                    for prov_metric, ind_key, formula_ver in [
                        ('rsi', 'rsi', 'wilder_rsi_v1'),
                        ('ema_50', 'ema50', 'ema_standard_v1'),
                        ('ema_200', 'ema200', 'ema_standard_v1'),
                        ('macd', 'macd', 'macd_12_26_9_v1'),
                    ]:
                        ind_val = indicators.get(ind_key)
                        provenance.add(make_indicator_provenance(
                            symbol=symbol, exchange=exchange, metric=prov_metric,
                            value=ind_val if isinstance(ind_val, (int, float)) else None,
                            formula_version=formula_ver, calculated_at=ind_time,
                            ohlcv_period="1y",
                        ))
                else:
                    missing_technicals = True
            except Exception as e:
                logger.warning(f"[{symbol}] Error fetching technicals: {e}")
                missing_technicals = True

            # Fetch OHLCV DataFrame
            try:
                ticker = yf.Ticker(symbol)
                df = ticker.history(period="1y")
                if not df.empty:
                    snapshot.ohlcv_df = df
                else:
                    missing_technicals = True
            except Exception as e:
                logger.warning(f"[{symbol}] Error fetching OHLCV data: {e}")
                missing_technicals = True

            # Fetch Options Data
            if include_options:
                try:
                    options_data = {}
                    chain = get_options_chain(symbol)
                    if chain:
                        options_data['chain'] = chain
                    oi_summary = get_open_interest_summary(symbol)
                    if oi_summary:
                        options_data['oi_summary'] = oi_summary
                        if isinstance(oi_summary, dict):
                            for k in ("pcr", "put_call_ratio", "oi_change_pct", "oi_change", "iv_percentile", "iv", "max_pain"):
                                if oi_summary.get(k) is not None and k not in options_data:
                                    options_data[k] = oi_summary[k]
                    if options_data:
                        snapshot.options_data = options_data
                except Exception as e:
                    logger.warning(f"[{symbol}] Error fetching options data: {e}")

            if missing_fundamentals or missing_technicals:
                snapshot.data_quality = DataQuality.PARTIAL
            else:
                snapshot.data_quality = DataQuality.FULL

            if missing_fundamentals:
                provenance.add(make_unavailable_provenance(
                    symbol=symbol, exchange=exchange, metric='fundamentals',
                    retrieved_at=datetime.now(IST), reason='yfinance Ticker.info returned empty or errored',
                ))
            if missing_technicals:
                provenance.add(make_unavailable_provenance(
                    symbol=symbol, exchange=exchange, metric='technicals',
                    retrieved_at=datetime.now(IST), reason='compute_extended_indicators returned empty or errored',
                ))

            snapshot.provenance = provenance

            with _GLOBAL_CACHE_LOCK:
                _GLOBAL_CACHE[cache_key] = (snapshot, time.time())

            return snapshot

        except Exception as e:
            logger.error(f"[{symbol}] Unexpected error in fetch_single: {e}")
            return None

    def fetch_batch(self, symbols: list[str], include_options: bool = False) -> dict[str, StockSnapshot]:
        results = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_symbol = {
                executor.submit(self.fetch_single, sym, include_options): sym 
                for sym in symbols
            }
            for future in as_completed(future_to_symbol):
                sym = future_to_symbol[future]
                try:
                    snapshot = future.result()
                    if snapshot:
                        results[sym] = snapshot
                except Exception as e:
                    logger.error(f"[{sym}] Error in batch fetch: {e}")
        return results
