"""
AARKAAI – Finance Module (yfinance)

Supports: US / India stocks, crypto, commodities, forex.
Only triggered when the semantic filter routes a finance query.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

try:
    import yfinance as yf
except ImportError:
    yf = None

from config import COMMODITY_TICKERS, CRYPTO_SUFFIXES, FOREX_PAIRS, INDIA_SUFFIX

logger = logging.getLogger(__name__)

# ─── Common US tickers for quick lookup ───────────────────────────────────────
_US_TICKERS: dict[str, str] = {
    # FAANG / Magnificent 7
    "apple": "AAPL", "google": "GOOGL", "alphabet": "GOOGL",
    "microsoft": "MSFT", "amazon": "AMZN", "meta": "META", "facebook": "META",
    "tesla": "TSLA", "nvidia": "NVDA",
    # Semiconductors
    "amd": "AMD", "intel": "INTC", "qualcomm": "QCOM", "broadcom": "AVGO",
    "texas instruments": "TXN", "micron": "MU", "arm": "ARM", "tsmc": "TSM",
    # Software / Cloud
    "salesforce": "CRM", "adobe": "ADBE", "oracle": "ORCL", "servicenow": "NOW",
    "snowflake": "SNOW", "palantir": "PLTR", "crowdstrike": "CRWD",
    "datadog": "DDOG", "twilio": "TWLO", "shopify": "SHOP", "spotify": "SPOT",
    # Social / Media / Entertainment
    "netflix": "NFLX", "disney": "DIS", "snap": "SNAP", "pinterest": "PINS",
    "uber": "UBER", "airbnb": "ABNB", "doordash": "DASH", "roblox": "RBLX",
    # Finance / Banks
    "jpmorgan": "JPM", "jp morgan": "JPM", "goldman sachs": "GS", "goldman": "GS",
    "morgan stanley": "MS", "bank of america": "BAC", "wells fargo": "WFC",
    "citigroup": "C", "visa": "V", "mastercard": "MA", "paypal": "PYPL",
    "american express": "AXP", "amex": "AXP", "square": "XYZ", "block": "XYZ",
    "charles schwab": "SCHW", "blackrock": "BLK", "berkshire": "BRK-B",
    # Healthcare / Pharma
    "johnson & johnson": "JNJ", "j&j": "JNJ", "pfizer": "PFE",
    "unitedhealth": "UNH", "abbvie": "ABBV", "merck": "MRK", "eli lilly": "LLY",
    "moderna": "MRNA", "amgen": "AMGN", "gilead": "GILD", "novo nordisk": "NVO",
    # Energy
    "exxon": "XOM", "exxonmobil": "XOM", "chevron": "CVX", "shell": "SHEL",
    "conocophillips": "COP", "bp": "BP", "schlumberger": "SLB",
    # Consumer / Retail
    "walmart": "WMT", "costco": "COST", "home depot": "HD", "target": "TGT",
    "coca-cola": "KO", "coke": "KO", "pepsi": "PEP", "pepsico": "PEP",
    "procter & gamble": "PG", "p&g": "PG", "nike": "NKE", "starbucks": "SBUX",
    "mcdonald": "MCD", "mcdonalds": "MCD",
    # Industrial / Aerospace
    "boeing": "BA", "lockheed": "LMT", "caterpillar": "CAT", "3m": "MMM",
    "honeywell": "HON", "general electric": "GE", "ge": "GE",
    # Telecom
    "at&t": "T", "att": "T", "verizon": "VZ", "t-mobile": "TMUS",
    # Auto / EV
    "ford": "F", "gm": "GM", "general motors": "GM",
    "rivian": "RIVN", "lucid": "LCID", "nio": "NIO",
    # IBM / Legacy Tech
    "ibm": "IBM", "cisco": "CSCO", "hp": "HPQ", "dell": "DELL",
}

_INDIA_TICKERS: dict[str, str] = {
    # Nifty 50 components (top companies)
    "reliance": "RELIANCE.NS", "ril": "RELIANCE.NS",
    "tcs": "TCS.NS", "tata consultancy": "TCS.NS",
    "infosys": "INFY.NS", "infy": "INFY.NS",
    "hdfc bank": "HDFCBANK.NS", "hdfc": "HDFCBANK.NS", "hdfcbank": "HDFCBANK.NS",
    "icici bank": "ICICIBANK.NS", "icici": "ICICIBANK.NS",
    "sbi": "SBIN.NS", "state bank": "SBIN.NS", "state bank of india": "SBIN.NS",
    "wipro": "WIPRO.NS",
    "hcl": "HCLTECH.NS", "hcl tech": "HCLTECH.NS", "hcltech": "HCLTECH.NS",
    "airtel": "BHARTIARTL.NS", "bharti airtel": "BHARTIARTL.NS",
    "itc": "ITC.NS",
    "kotak": "KOTAKBANK.NS", "kotak mahindra": "KOTAKBANK.NS", "kotak bank": "KOTAKBANK.NS",
    "lt": "LT.NS", "larsen": "LT.NS", "larsen & toubro": "LT.NS",
    "hul": "HINDUNILVR.NS", "hindustan unilever": "HINDUNILVR.NS",
    "bajaj finance": "BAJFINANCE.NS", "bajaj": "BAJFINANCE.NS", "bajfinance": "BAJFINANCE.NS",
    "bajaj finserv": "BAJAJFINSV.NS",
    "maruti": "MARUTI.NS", "maruti suzuki": "MARUTI.NS",
    "tata motors": "TATAMOTORS.NS", "tatamotors": "TATAMOTORS.NS",
    "tata steel": "TATASTEEL.NS", "tatasteel": "TATASTEEL.NS",
    "sunpharma": "SUNPHARMA.NS", "sun pharma": "SUNPHARMA.NS",
    "sun pharmaceutical": "SUNPHARMA.NS", "sun pharmaceuticals": "SUNPHARMA.NS",
    "titan": "TITAN.NS", "titan company": "TITAN.NS",
    "asian paints": "ASIANPAINT.NS", "asianpaint": "ASIANPAINT.NS",
    "ultratech": "ULTRACEMCO.NS", "ultratech cement": "ULTRACEMCO.NS",
    "power grid": "POWERGRID.NS", "powergrid": "POWERGRID.NS",
    "ntpc": "NTPC.NS",
    "ongc": "ONGC.NS",
    "coal india": "COALINDIA.NS", "coalindia": "COALINDIA.NS",
    "grasim": "GRASIM.NS",
    "nestle india": "NESTLEIND.NS", "nestle": "NESTLEIND.NS",
    "britannia": "BRITANNIA.NS",
    "divis": "DIVISLAB.NS", "divis lab": "DIVISLAB.NS",
    "dr reddy": "DRREDDY.NS", "drreddy": "DRREDDY.NS",
    "cipla": "CIPLA.NS",
    "eicher": "EICHERMOT.NS", "eicher motors": "EICHERMOT.NS", "royal enfield": "EICHERMOT.NS",
    "hero motocorp": "HEROMOTOCO.NS", "hero": "HEROMOTOCO.NS",
    "hindalco": "HINDALCO.NS",
    "jswsteel": "JSWSTEEL.NS", "jsw steel": "JSWSTEEL.NS",
    "m&m": "M&M.NS", "mahindra": "M&M.NS", "mahindra and mahindra": "M&M.NS",
    "tech mahindra": "TECHM.NS", "techm": "TECHM.NS",
    "upl": "UPL.NS",
    "vedanta": "VEDL.NS", "vedl": "VEDL.NS",
    "indusind": "INDUSINDBK.NS", "indusind bank": "INDUSINDBK.NS",
    "axis bank": "AXISBANK.NS", "axis": "AXISBANK.NS",
    "adani enterprises": "ADANIENT.NS", "adani": "ADANIENT.NS",
    "adani ports": "ADANIPORTS.NS",
    "adani green": "ADANIGREEN.NS",
    "adani power": "ADANIPOWER.NS",
    "tata power": "TATAPOWER.NS", "tatapower": "TATAPOWER.NS",
    "tata elxsi": "TATAELXSI.NS",
    "tata consumer": "TATACONSUM.NS",
    "zomato": "ETERNAL.NS",
    "paytm": "PAYTM.NS",
    "irctc": "IRCTC.NS",
    "hal": "HAL.NS", "hindustan aeronautics": "HAL.NS",
    "bhel": "BHEL.NS",
    "ioc": "IOC.NS", "indian oil": "IOC.NS",
    "bpcl": "BPCL.NS", "bharat petroleum": "BPCL.NS",
    "hpcl": "HINDPETRO.NS", "hindustan petroleum": "HINDPETRO.NS",
    "pidilite": "PIDILITIND.NS",
    "dabur": "DABUR.NS",
    "godrej": "GODREJCP.NS", "godrej consumer": "GODREJCP.NS",
    "havells": "HAVELLS.NS",
    "dmart": "DMART.NS", "avenue supermarts": "DMART.NS",
    "sbilife": "SBILIFE.NS", "sbi life": "SBILIFE.NS",
    "hdfc life": "HDFCLIFE.NS", "hdfclife": "HDFCLIFE.NS",
    "icici prudential": "ICICIPRULI.NS",
    # NSE Midcap & Smallcap components
    "cdsl": "CDSL.NS", "angel one": "ANGELONE.NS", "angelone": "ANGELONE.NS",
    "kaynes": "KAYNES.NS", "kaynes tech": "KAYNES.NS",
    "zentec": "ZENTEC.NS", "zen tech": "ZENTEC.NS", "zen technologies": "ZENTEC.NS",
    "titagarh": "TITAGARH.NS", "titagarh rail": "TITAGARH.NS",
    "tejas": "TEJASNET.NS", "tejas networks": "TEJASNET.NS",
    "inox wind": "INOXWIND.NS", "inoxwind": "INOXWIND.NS",
    "gravita": "GRAVITA.NS", "railtel": "RAILTEL.NS",
    "sonata": "SONATSOFTW.NS", "sonata software": "SONATSOFTW.NS",
    "kfin": "KFINTECH.NS", "kfin tech": "KFINTECH.NS", "kfintech": "KFINTECH.NS",
    "anand rathi": "ANANDRATHI.NS", "data patterns": "DATAPATTNS.NS",
    "cyient": "CYIENT.NS", "amber": "AMBER.NS", "amber enterprises": "AMBER.NS",
    "jyoti cnc": "JYOTICNC.NS", "neuland": "NEULANDLAB.NS", "marksans": "MARKSANS.NS",
    "suzlon": "SUZLON.NS", "piramal pharma": "PPLPHARMA.NS", "apar": "APARINDS.NS",
    "cams": "CAMS.NS", "persistent": "PERSISTENT.NS", "dixon": "DIXON.NS",
    "polycab": "POLYCAB.NS", "max healthcare": "MAXHEALTH.NS", "cummins": "CUMMINSIND.NS",
    "bharat forge": "BHARATFORG.NS", "federal bank": "FEDERALBNK.NS",
    "ashok leyland": "ASHOKLEY.NS", "coforge": "COFORGE.NS", "mphasis": "MPHASIS.NS",
    "tata comm": "TATACOMM.NS", "tata communications": "TATACOMM.NS", "voltas": "VOLTAS.NS",
    "astral": "ASTRAL.NS", "oberoi realty": "OBEROIRLTY.NS", "phoenix mills": "PHOENIXLTD.NS",
    # Gems & Jewellery
    "titan": "TITAN.NS", "titan company": "TITAN.NS",
    "kalyan": "KALYANKJIL.NS", "kalyan jewellers": "KALYANKJIL.NS", "kalyan jewelers": "KALYANKJIL.NS",
    "senco": "SENCO.NS", "senco gold": "SENCO.NS",
    "vaibhav global": "VAIBHAVGBL.NS", "vaibhav": "VAIBHAVGBL.NS",
    "thangamayil": "THANGAMAYL.NS", "thangamayil jewellery": "THANGAMAYL.NS",
    "pc jeweller": "PCJEWELLER.NS", "pcj": "PCJEWELLER.NS",
    # Textiles & Apparel
    "trident": "TRIDENT.NS", "trident limited": "TRIDENT.NS",
    "kpr mill": "KPRMILL.NS", "kprmill": "KPRMILL.NS",
    "welspun": "WELSPUNLIV.NS", "welspun living": "WELSPUNLIV.NS",
    "raymond": "RAYMOND.NS",
    "gokaldas": "GOKEX.NS", "gokaldas exports": "GOKEX.NS",
    "page industries": "PAGEIND.NS", "page": "PAGEIND.NS",
}

_INDEX_TICKERS: dict[str, str] = {
    # India
    "nifty 50": "^NSEI", "nifty50": "^NSEI", "nifty": "^NSEI",
    "sensex": "^BSESN", "bse sensex": "^BSESN", "bse": "^BSESN",
    "bank nifty": "^NSEBANK", "banknifty": "^NSEBANK", "nifty bank": "^NSEBANK",
    "nifty it": "^CNXIT", "nifty pharma": "^CNXPHARMA",
    "nifty next 50": "^NSMIDCP", "nifty midcap": "^NSMIDCP",
    "india vix": "^INDIAVIX", "vix india": "^INDIAVIX",
    # US
    "s&p 500": "^GSPC", "s&p500": "^GSPC", "sp500": "^GSPC", "s&p": "^GSPC",
    "dow jones": "^DJI", "dow": "^DJI", "djia": "^DJI",
    "nasdaq": "^IXIC", "nasdaq composite": "^IXIC",
    "nasdaq 100": "^NDX", "nasdaq100": "^NDX",
    "russell 2000": "^RUT", "russell": "^RUT",
    "vix": "^VIX", "volatility index": "^VIX", "fear index": "^VIX",
    # Europe
    "ftse 100": "^FTSE", "ftse": "^FTSE",
    "dax": "^GDAXI", "dax 40": "^GDAXI",
    "cac 40": "^FCHI", "cac": "^FCHI",
    "euro stoxx": "^STOXX50E",
    # Asia
    "nikkei": "^N225", "nikkei 225": "^N225",
    "hang seng": "^HSI", "hsi": "^HSI",
    "shanghai": "000001.SS", "sse": "000001.SS",
    "kospi": "^KS11",
    "asx 200": "^AXJO", "asx": "^AXJO",
}

_CRYPTO_TICKERS: dict[str, str] = {
    # Top 10 by market cap
    "bitcoin": "BTC-USD", "btc": "BTC-USD",
    "ethereum": "ETH-USD", "eth": "ETH-USD",
    "tether": "USDT-USD", "usdt": "USDT-USD",
    "bnb": "BNB-USD", "binance coin": "BNB-USD", "binance": "BNB-USD",
    "solana": "SOL-USD", "sol": "SOL-USD",
    "xrp": "XRP-USD", "ripple": "XRP-USD",
    "usdc": "USDC-USD", "usd coin": "USDC-USD",
    "cardano": "ADA-USD", "ada": "ADA-USD",
    "dogecoin": "DOGE-USD", "doge": "DOGE-USD",
    "tron": "TRX-USD", "trx": "TRX-USD",
    # Top 11-30
    "avalanche": "AVAX-USD", "avax": "AVAX-USD",
    "shiba inu": "SHIB-USD", "shib": "SHIB-USD",
    "polkadot": "DOT-USD", "dot": "DOT-USD",
    "chainlink": "LINK-USD", "link": "LINK-USD",
    "litecoin": "LTC-USD", "ltc": "LTC-USD",
    "polygon": "MATIC-USD", "matic": "MATIC-USD",
    "uniswap": "UNI7083-USD", "uni": "UNI7083-USD",
    "cosmos": "ATOM-USD", "atom": "ATOM-USD",
    "monero": "XMR-USD", "xmr": "XMR-USD",
    "stellar": "XLM-USD", "xlm": "XLM-USD",
    "near": "NEAR-USD", "near protocol": "NEAR-USD",
    "filecoin": "FIL-USD", "fil": "FIL-USD",
    "aptos": "APT21794-USD", "apt": "APT21794-USD",
    "arbitrum": "ARB-USD", "arb": "ARB-USD",
    "optimism": "OP-USD",
    "aave": "AAVE-USD",
    "maker": "MKR-USD", "mkr": "MKR-USD",
    "algorand": "ALGO-USD", "algo": "ALGO-USD",
    "pepe": "PEPE24478-USD",
    "sui": "SUI20947-USD",
    "sei": "SEI-USD",
    "injective": "INJ-USD", "inj": "INJ-USD",
    "render": "RENDER-USD", "rndr": "RENDER-USD",
    "fetch.ai": "FET-USD", "fet": "FET-USD",
}


# Tickers or ticker prefixes that are common English words or single/double letters.
# We block these from being matched as bare words to avoid false positive matches.
# They can still be matched if explicitly prefixed with '$' (e.g. $COST, $F) or via company names (e.g. Costco, Ford).
_TICKER_BLOCKLIST = {
    # Single letters
    "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
    # Common English words/conjunctions/pronouns/prepositions
    "am", "an", "as", "at", "be", "by", "do", "go", "he", "if", "in", "is", "it", "me", "my", "no", "of", "on", "or", "so", "to", "up", "us", "we",
    "all", "and", "are", "but", "can", "for", "has", "her", "him", "his", "how", "its", "not", "one", "out", "she", "the", "too", "was", "who", "you",
    "cost", "now", "cat", "arm", "link", "near", "run", "key", "play", "save", "good", "well", "plug", "care", "fast", "free", "grow", "hope",
    "hurt", "life", "love", "mind", "next", "pace", "plan", "post", "real", "safe", "step", "talk", "team", "time", "true", "walk", "wave", "work", "year",
    "dot", "op"
}


def extract_tickers(query: str) -> list[str]:
    """
    Extract ticker symbols from a natural-language query.
    Looks for known names, explicit $SYMBOLS, and .NS suffixes.
    """
    q_lower = query.lower()
    tickers: list[str] = []

    # Explicit $TICKER mentions
    explicit = re.findall(r"\$([A-Z]{1,6})", query.upper())
    tickers.extend(explicit)

    # Explicit TICKER.NS mentions
    ns_tickers = re.findall(r"([A-Z]{2,20}\.NS)", query.upper())
    tickers.extend(ns_tickers)

    # Combine all dictionaries
    all_mappings = {**_US_TICKERS, **_INDIA_TICKERS, **_INDEX_TICKERS, **_CRYPTO_TICKERS, **COMMODITY_TICKERS, **FOREX_PAIRS}
    
    # Add reverse lookup for bare tickers (e.g., 'aapl' -> 'AAPL')
    for _, ticker in list(all_mappings.items()):
        ticker_lower = ticker.lower()
        if ticker_lower not in _TICKER_BLOCKLIST:
            all_mappings[ticker_lower] = ticker
            
        # Also allow prefixes like 'btc' for 'BTC-USD'
        if "-" in ticker:
            prefix = ticker.split("-")[0].lower()
            if prefix not in _TICKER_BLOCKLIST:
                all_mappings[prefix] = ticker
        if "=" in ticker:
            prefix = ticker.split("=")[0].lower()
            if prefix not in _TICKER_BLOCKLIST:
                all_mappings[prefix] = ticker
        if ".NS" in ticker:
            prefix = ticker.split(".")[0].lower()
            if prefix not in _TICKER_BLOCKLIST:
                all_mappings[prefix] = ticker

    # Match blocklisted tickers only if they appear in EXACT UPPERCASE in the original query
    for _, ticker in list(all_mappings.items()):
        ticker_upper = ticker.upper()
        # Clean up suffixes
        clean_ticker = ticker_upper
        if "-" in clean_ticker:
            clean_ticker = clean_ticker.split("-")[0]
        elif "=" in clean_ticker:
            clean_ticker = clean_ticker.split("=")[0]
        elif ".NS" in clean_ticker:
            clean_ticker = clean_ticker.split(".")[0]
        
        if clean_ticker.lower() in _TICKER_BLOCKLIST:
            pattern = r"\b" + re.escape(clean_ticker) + r"\b"
            if clean_ticker.upper() == "C":
                pattern = r"\bC\b(?!\+\+|#)"
            if re.search(pattern, query):
                tickers.append(ticker)

    # Search using word boundaries to avoid partial matches
    for name, ticker in all_mappings.items():
        # Special case: skip 'target' matching 'TGT' if user says 'target price'
        if name == "target" and "target price" in q_lower:
            continue
        pattern = r"\b" + re.escape(name) + r"\b"
        if name.lower() == "c":
            pattern = r"\bc\b(?!\+\+|#)"
        if re.search(pattern, q_lower):
            tickers.append(ticker)

    return list(dict.fromkeys(tickers))  # deduplicate, preserve order


def _fetch_twelve_data(symbol: str) -> Optional[dict]:
    """
    Fetch live market data from Twelve Data API (Primary source).
    Supports: US equities, Crypto, Forex, Commodities, Global Indices, and supported Indian equities.
    Returns None on failure or if API key is not configured, triggering fallback to yfinance.
    """
    import json
    import os
    import urllib.parse
    import urllib.request
    import config

    api_key = getattr(config, "TWELVE_DATA_API_KEY", "") or os.getenv("TWELVE_DATA_API_KEY", "")
    if not api_key:
        return None

    # Normalize symbol for Twelve Data conventions
    td_symbol = symbol.strip().upper()
    exchange_param = ""

    if td_symbol.endswith(".NS"):
        td_symbol = td_symbol[:-3]
        exchange_param = "&exchange=NSE"
    elif td_symbol.endswith(".BO"):
        td_symbol = td_symbol[:-3]
        exchange_param = "&exchange=BSE"
    elif td_symbol.endswith("-USD"):
        td_symbol = td_symbol.replace("-USD", "/USD")
    elif "=X" in td_symbol:
        pair = td_symbol.replace("=X", "")
        if len(pair) == 6:
            td_symbol = f"{pair[:3]}/{pair[3:]}"
    elif td_symbol == "GC=F":
        td_symbol = "XAU/USD"
    elif td_symbol == "SI=F":
        td_symbol = "XAG/USD"
    elif td_symbol == "CL=F":
        td_symbol = "WTI/USD"
    elif td_symbol == "^GSPC":
        td_symbol = "SPX"
    elif td_symbol == "^IXIC":
        td_symbol = "IXIC"
    elif td_symbol == "^DJI":
        td_symbol = "DJI"

    try:
        url = f"https://api.twelvedata.com/quote?symbol={urllib.parse.quote(td_symbol)}{exchange_param}&apikey={api_key}"
        req = urllib.request.Request(url, headers={"User-Agent": "AARKAAI/2.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if not isinstance(data, dict) or data.get("status") == "error" or data.get("code") == 400 or not data.get("close"):
            return None

        def _safe_float(val):
            try:
                return round(float(val), 4) if val is not None else None
            except (ValueError, TypeError):
                return None

        price = _safe_float(data.get("close") or data.get("price"))
        prev_close = _safe_float(data.get("previous_close"))
        change = _safe_float(data.get("change"))
        pct_change = _safe_float(data.get("percent_change"))

        if price is None:
            return None

        if change is None and prev_close and price:
            change = round(price - prev_close, 4)
        if pct_change is None and prev_close and change:
            pct_change = round((change / prev_close) * 100, 2)

        vol = None
        try:
            vol = int(float(data.get("volume", 0)))
        except (ValueError, TypeError):
            pass

        currency = data.get("currency") or ("INR" if ".NS" in symbol or exchange_param else "USD")

        return {
            "symbol": symbol,
            "name": data.get("name") or symbol,
            "price": price,
            "previous_close": prev_close,
            "open": _safe_float(data.get("open")),
            "day_high": _safe_float(data.get("high")),
            "day_low": _safe_float(data.get("low")),
            "volume": vol,
            "market_cap": None,
            "currency": currency,
            "change": change,
            "change_percent": pct_change,
            "source": "twelvedata",
        }
    except Exception as exc:
        logger.debug("Twelve Data fetch failed for %s (%s): %s", symbol, td_symbol, exc)
        return None


def _fetch_ticker_data(symbol: str) -> dict:
    """Fetch live data for a single ticker. Primary: Twelve Data API, Fallback: yfinance."""
    # ─── 1. Primary Source: Twelve Data API ────────────────────────────────────
    td_data = _fetch_twelve_data(symbol)
    if td_data and td_data.get("price") is not None:
        logger.info("Market data for %s fetched from Twelve Data (price: %s)", symbol, td_data["price"])
        return td_data

    # ─── 2. Fallback Source: yfinance ──────────────────────────────────────────
    logger.debug("Falling back to yfinance for symbol %s", symbol)
    try:
        tk = yf.Ticker(symbol)
        
        # Try fast_info first to avoid heavy scraper calls and rate limits
        try:
            fast = dict(tk.fast_info)
            price = fast.get("lastPrice") or fast.get("regularMarketPrice")
            prev_close = fast.get("previousClose") or fast.get("regularMarketPreviousClose")
            
            result: dict = {
                "symbol": symbol,
                "name": symbol,  # fallback
                "price": round(price, 4) if price else None,
                "previous_close": round(prev_close, 4) if prev_close else None,
                "open": round(fast.get("open"), 4) if fast.get("open") else None,
                "day_high": round(fast.get("dayHigh"), 4) if fast.get("dayHigh") else None,
                "day_low": round(fast.get("dayLow"), 4) if fast.get("dayLow") else None,
                "volume": fast.get("lastVolume") or fast.get("volume"),
                "market_cap": fast.get("marketCap"),
                "currency": fast.get("currency", "INR" if ".NS" in symbol or symbol.startswith("^N") else "USD"),
                "source": "yfinance",
            }
        except Exception:
            # Fallback to legacy info if fast_info fails
            info = tk.info or {}
            price = (
                info.get("currentPrice")
                or info.get("regularMarketPrice")
                or info.get("regularMarketPreviousClose")
            )
            result = {
                "symbol": symbol,
                "name": info.get("shortName") or info.get("longName", symbol),
                "price": price,
                "previous_close": info.get("previousClose") or info.get("regularMarketPreviousClose"),
                "open": info.get("open") or info.get("regularMarketOpen"),
                "day_high": info.get("dayHigh") or info.get("regularMarketDayHigh"),
                "day_low": info.get("dayLow") or info.get("regularMarketDayLow"),
                "volume": info.get("volume") or info.get("regularMarketVolume"),
                "market_cap": info.get("marketCap"),
                "currency": info.get("currency", "INR" if ".NS" in symbol or symbol.startswith("^N") else "USD"),
                "source": "yfinance",
            }

        # Fallback: use history if price is still empty
        if not result["price"]:
            try:
                hist = tk.history(period="1d")
                if not hist.empty:
                    result["price"] = round(float(hist["Close"].iloc[-1]), 2)
            except Exception:
                pass

        # Compute change
        if result["price"] and result["previous_close"]:
            change = result["price"] - result["previous_close"]
            pct = (change / result["previous_close"]) * 100
            result["change"] = round(change, 2)
            result["change_percent"] = round(pct, 2)

        return result
    except Exception as exc:
        logger.error("yfinance fetch failed for %s: %s", symbol, exc)
        return {"symbol": symbol, "error": str(exc)}


def get_market_data(query: str) -> dict:
    """
    Main entry point.  Extracts tickers and fetches live data.

    Returns
    -------
    dict with keys: tickers, data, summary
    """
    import concurrent.futures

    tickers = extract_tickers(query)
    if not tickers:
        return {"tickers": [], "data": {}, "summary": ""}

    data: dict = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(tickers), 6)) as executor:
        futures = {executor.submit(_fetch_ticker_data, t): t for t in tickers}
        for future in concurrent.futures.as_completed(futures):
            t = futures[future]
            try:
                data[t] = future.result()
            except Exception as exc:
                logger.error("Concurrent fetch failed for %s: %s", t, exc)
                data[t] = {"symbol": t, "error": str(exc)}

    summary = format_finance_context(data)
    return {"tickers": tickers, "data": data, "summary": summary}


def format_finance_context(data: dict) -> str:
    """Produce a human-readable summary for context fusion."""
    lines: list[str] = []
    for symbol, info in data.items():
        if "error" in info:
            lines.append(f"• {symbol}: data unavailable ({info['error']})")
            continue
        name = info.get("name", symbol)
        price = info.get("price", "N/A")
        currency = info.get("currency", "USD")
        change = info.get("change", "")
        pct = info.get("change_percent", "")
        cap = info.get("market_cap")
        cap_str = f", Market Cap: {_format_large_number(cap, currency)}" if cap else ""
        change_str = f", Change: {change} ({pct}%)" if change != "" else ""
        lines.append(f"• {name} ({symbol}): {currency} {price}{change_str}{cap_str}")
    return "\n".join(lines) if lines else "No data available."


def _format_large_number(n: Optional[int], currency: str = "USD") -> str:
    if n is None:
        return "N/A"
    if currency == "INR":
        if n >= 1_000_000_000_000:
            return f"₹{n / 1_000_000_000_000:.2f} Lakh Cr"
        if n >= 10_000_000:
            return f"₹{n / 10_000_000:.2f} Cr"
        if n >= 100_000:
            return f"₹{n / 100_000:.2f} Lakh"
        return f"₹{n:,}"
    else:
        if n >= 1_000_000_000_000:
            return f"${n / 1_000_000_000_000:.2f}T"
        if n >= 1_000_000_000:
            return f"${n / 1_000_000_000:.2f}B"
        if n >= 1_000_000:
            return f"${n / 1_000_000:.2f}M"
        return f"${n:,}"

def get_ohlcv_history(symbol: str, period: str = "1mo", interval: str = "1d") -> dict:
    """Fetch OHLCV candle data via yfinance.
    period: 1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, max
    interval: 1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo
    Returns dict with symbol, period, interval, data (list of candles), stats (high, low, avg_volume)."""
    import yfinance as yf
    try:
        tk = yf.Ticker(symbol)
        hist = tk.history(period=period, interval=interval)
        if hist.empty:
            return {"symbol": symbol, "error": "No data found."}
        data = []
        for index, row in hist.iterrows():
            data.append({
                "date": str(index),
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": int(row["Volume"])
            })
        stats = {
            "high": round(float(hist["High"].max()), 2),
            "low": round(float(hist["Low"].min()), 2),
            "avg_volume": int(hist["Volume"].mean())
        }
        return {"symbol": symbol, "period": period, "interval": interval, "data": data, "stats": stats}
    except Exception as exc:
        logger.error("get_ohlcv_history failed for %s: %s", symbol, exc)
        return {"symbol": symbol, "error": str(exc)}

def get_options_chain(symbol: str) -> dict:
    """Fetch options chain via yfinance. 
    Returns dict with symbol, expiration_dates, calls (list of option data), puts (list),
    summary (total_call_oi, total_put_oi, pcr, max_call_oi_strike, max_put_oi_strike).
    Each option: strike, lastPrice, bid, ask, volume, openInterest, impliedVolatility."""
    import yfinance as yf
    import pandas as pd
    try:
        tk = yf.Ticker(symbol)
        exps = tk.options
        if not exps:
            return {"symbol": symbol, "error": "Options chain not available for this symbol."}
        
        # Get nearest expiry
        chain = tk.option_chain(exps[0])
        calls_df = chain.calls
        puts_df = chain.puts
        
        calls = []
        for _, row in calls_df.iterrows():
            calls.append({
                "strike": float(row.get("strike", 0)),
                "lastPrice": float(row.get("lastPrice", 0)),
                "bid": float(row.get("bid", 0)),
                "ask": float(row.get("ask", 0)),
                "volume": int(row.get("volume", 0) if pd.notna(row.get("volume")) else 0),
                "openInterest": int(row.get("openInterest", 0) if pd.notna(row.get("openInterest")) else 0),
                "impliedVolatility": float(row.get("impliedVolatility", 0))
            })
            
        puts = []
        for _, row in puts_df.iterrows():
            puts.append({
                "strike": float(row.get("strike", 0)),
                "lastPrice": float(row.get("lastPrice", 0)),
                "bid": float(row.get("bid", 0)),
                "ask": float(row.get("ask", 0)),
                "volume": int(row.get("volume", 0) if pd.notna(row.get("volume")) else 0),
                "openInterest": int(row.get("openInterest", 0) if pd.notna(row.get("openInterest")) else 0),
                "impliedVolatility": float(row.get("impliedVolatility", 0))
            })
            
        total_call_oi = sum(c["openInterest"] for c in calls)
        total_put_oi = sum(p["openInterest"] for p in puts)
        pcr = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else 0
        
        max_call = max(calls, key=lambda x: x["openInterest"]) if calls else None
        max_put = max(puts, key=lambda x: x["openInterest"]) if puts else None
        
        summary = {
            "total_call_oi": total_call_oi,
            "total_put_oi": total_put_oi,
            "pcr": pcr,
            "max_call_oi_strike": max_call["strike"] if max_call else None,
            "max_put_oi_strike": max_put["strike"] if max_put else None
        }
        
        return {
            "symbol": symbol,
            "expiration_dates": list(exps),
            "calls": calls,
            "puts": puts,
            "summary": summary
        }
    except Exception as exc:
        logger.error("get_options_chain failed for %s: %s", symbol, exc)
        return {"symbol": symbol, "error": str(exc)}

def get_open_interest_summary(symbol: str) -> dict:
    """OI summary from nearest expiry options chain.
    Returns total_call_oi, total_put_oi, pcr, max_pain_estimate, 
    top_call_oi_strikes (top 5), top_put_oi_strikes (top 5)."""
    data = get_options_chain(symbol)
    if "error" in data:
        return data
        
    calls = data.get("calls", [])
    puts = data.get("puts", [])
    
    top_calls = sorted(calls, key=lambda x: x["openInterest"], reverse=True)[:5]
    top_puts = sorted(puts, key=lambda x: x["openInterest"], reverse=True)[:5]
    
    summary = data.get("summary", {})
    
    # Rough max pain estimate
    strikes = set([c["strike"] for c in calls] + [p["strike"] for p in puts])
    max_pain = 0
    min_pain_val = float('inf')
    
    for strike in strikes:
        pain = 0
        for c in calls:
            if c["strike"] < strike:
                pain += (strike - c["strike"]) * c["openInterest"]
        for p in puts:
            if p["strike"] > strike:
                pain += (p["strike"] - strike) * p["openInterest"]
        if pain < min_pain_val:
            min_pain_val = pain
            max_pain = strike
            
    return {
        "symbol": symbol,
        "total_call_oi": summary.get("total_call_oi"),
        "total_put_oi": summary.get("total_put_oi"),
        "pcr": summary.get("pcr"),
        "max_pain_estimate": max_pain,
        "top_call_oi_strikes": [c["strike"] for c in top_calls],
        "top_put_oi_strikes": [p["strike"] for p in top_puts]
    }

def get_stock_info_extended(symbol: str) -> dict:
    """Extended stock info: 52w high/low, avg volume, shares outstanding, 
    float shares, beta, dividend rate, ex-dividend date."""
    import yfinance as yf
    try:
        tk = yf.Ticker(symbol)
        info = tk.info or {}
        return {
            "symbol": symbol,
            "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
            "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
            "averageVolume": info.get("averageVolume"),
            "sharesOutstanding": info.get("sharesOutstanding"),
            "floatShares": info.get("floatShares"),
            "beta": info.get("beta"),
            "dividendRate": info.get("dividendRate"),
            "exDividendDate": info.get("exDividendDate")
        }
    except Exception as exc:
        logger.error("get_stock_info_extended failed for %s: %s", symbol, exc)
        return {"symbol": symbol, "error": str(exc)}

def format_ohlcv_context(data: dict) -> str:
    """Format OHLCV data as readable context."""
    if "error" in data:
        return f"OHLCV Data Error for {data.get('symbol')}: {data['error']}"
    
    lines = [f"OHLCV History for {data['symbol']} (Period: {data['period']}, Interval: {data['interval']})"]
    stats = data.get("stats", {})
    lines.append(f"Stats - High: {stats.get('high')}, Low: {stats.get('low')}, Avg Volume: {stats.get('avg_volume')}")
    
    history = data.get("data", [])
    if history:
        lines.append("Recent Candles:")
        for c in history[-5:]: # show last 5
            lines.append(f"  {c['date']}: Open {c['open']}, High {c['high']}, Low {c['low']}, Close {c['close']}, Vol {c['volume']}")
    return "\n".join(lines)

def format_options_context(data: dict) -> str:
    """Format options chain as readable context."""
    if "error" in data:
        return f"Options Chain Error for {data.get('symbol')}: {data['error']}"
        
    summary = data.get("summary", {})
    return (f"Options Summary for {data['symbol']}:\n"
            f"Total Call OI: {summary.get('total_call_oi')}\n"
            f"Total Put OI: {summary.get('total_put_oi')}\n"
            f"Put/Call Ratio (PCR): {summary.get('pcr')}\n"
            f"Max Call OI Strike: {summary.get('max_call_oi_strike')}\n"
            f"Max Put OI Strike: {summary.get('max_put_oi_strike')}")


# ─── Categorized Indian Stock Universes (SEBI Market Cap Classification) ─────
# SEBI Rules:
# - Large Cap: 1st - 100th company in full market cap (Nifty 50 / Nifty 100)
# - Mid Cap: 101st - 250th company in full market cap (Nifty Midcap 150)
# - Small Cap: 251st company onwards (Nifty Smallcap 250, typically <= Rs 25,000 Cr)

_NSE_SMALLCAP_UNIVERSE: dict[str, dict] = {
    "CDSL.NS": {"name": "Central Depository Services Ltd", "sector": "Financial Market Infrastructure", "symbol": "CDSL", "catalyst": "Growing retail investor accounts & demat account surge"},
    "ANGELONE.NS": {"name": "Angel One Ltd", "sector": "Fintech / Retail Broking", "symbol": "ANGELONE", "catalyst": "Strong client acquisition, market share gains in options & cash volumes"},
    "KAYNES.NS": {"name": "Kaynes Technology India Ltd", "sector": "Electronics Manufacturing / EMS", "symbol": "KAYNES", "catalyst": "Rapid order book growth in aerospace, automotive, and industrial EMS"},
    "ZENTEC.NS": {"name": "Zen Technologies Ltd", "sector": "Defence / Drone & Anti-Drone Simulators", "symbol": "ZENTEC", "catalyst": "Substantial export orders and domestic MoD simulation & anti-drone contracts"},
    "TITAGARH.NS": {"name": "Titagarh Rail Systems Ltd", "sector": "Railways & Defense Mobility", "symbol": "TITAGARH", "catalyst": "Vande Bharat passenger trains & metro rail wagon execution"},
    "TEJASNET.NS": {"name": "Tejas Networks Ltd (Tata Group)", "sector": "Telecom & Optical Networking", "symbol": "TEJASNET", "catalyst": "BSNL 4G/5G pan-India deployment rollout & indigenous telecom hardware"},
    "INOXWIND.NS": {"name": "Inox Wind Ltd", "sector": "Renewable Energy / Wind Turbines", "symbol": "INOXWIND", "catalyst": "Turnaround with surging order inflows in commercial & industrial wind power"},
    "GRAVITA.NS": {"name": "Gravita India Ltd", "sector": "Circular Economy / Lead & Battery Recycling", "symbol": "GRAVITA", "catalyst": "Formalization of recycling regulations (BWMR) and capacity expansions"},
    "RAILTEL.NS": {"name": "RailTel Corporation of India Ltd", "sector": "Telecom Infrastructure / Railways ICT", "symbol": "RAILTEL", "catalyst": "Railway signaling, Kavach implementation, and edge data center projects"},
    "SONATSOFTW.NS": {"name": "Sonata Software Ltd", "sector": "IT Services / Modernization", "symbol": "SONATSOFTW", "catalyst": "Large deal wins in Microsoft ecosystem and modernization engineering"},
    "KFINTECH.NS": {"name": "KFin Technologies Ltd", "sector": "Financial Technology / Asset Management RTA", "symbol": "KFINTECH", "catalyst": "International client wins and expansion in alternate investment funds (AIF)"},
    "ANANDRATHI.NS": {"name": "Anand Rathi Wealth Ltd", "sector": "Private Wealth Management", "symbol": "ANANDRATHI", "catalyst": "Strong AUM compounding and recurring private client fee growth"},
    "DATAPATTNS.NS": {"name": "Data Patterns (India) Ltd", "sector": "Aerospace & Defence Electronics", "symbol": "DATAPATTNS", "catalyst": "Indigenous radar, electronic warfare, and satellite electronics programs"},
    "CYIENT.NS": {"name": "Cyient Ltd", "sector": "Engineering & Technology Solutions", "symbol": "CYIENT", "catalyst": "Semiconductor turnkey design and aerospace engineering pipeline"},
    "AMBER.NS": {"name": "Amber Enterprises India Ltd", "sector": "HVAC / Consumer Electronics EMS", "symbol": "AMBER", "catalyst": "Backward integration into PCB manufacturing and mobility HVAC"},
    "JYOTICNC.NS": {"name": "Jyoti CNC Automation Ltd", "sector": "Industrial Machinery / CNC Machines", "symbol": "JYOTICNC", "catalyst": "High-margin aerospace & defence precision machining order pipeline"},
    "NEULANDLAB.NS": {"name": "Neuland Laboratories Ltd", "sector": "Active Pharmaceutical Ingredients (API)", "symbol": "NEULANDLAB", "catalyst": "Commercialization of high-value custom manufacturing (CMS) molecules"},
    "MARKSANS.NS": {"name": "Marksans Pharma Ltd", "sector": "Pharmaceutical Formulations", "symbol": "MARKSANS", "catalyst": "US & UK generic product launches and capacity debottlenecking"},
    "SUZLON.NS": {"name": "Suzlon Energy Ltd", "sector": "Renewable Energy Solutions", "symbol": "SUZLON", "catalyst": "Debt-free balance sheet, 3+ GW order block execution in wind energy"},
    "PPLPHARMA.NS": {"name": "Piramal Pharma Ltd", "sector": "CDMO & Healthcare Solutions", "symbol": "PPLPHARMA", "catalyst": "High-margin sterile injectables & antibody-drug conjugate (ADC) contracts"},
    "APARINDS.NS": {"name": "Apar Industries Ltd", "sector": "Conductors, Cables & Specialty Oils", "symbol": "APARINDS", "catalyst": "Global grid transformation, US export surge in premium conductors"},
    "CAMS.NS": {"name": "Computer Age Management Services Ltd", "sector": "Mutual Fund Services / Financial Tech", "symbol": "CAMS", "catalyst": "70%+ domestic mutual fund RTA market share and non-MF business diversification"},
    # Gems & Jewellery
    "VAIBHAVGBL.NS": {"name": "Vaibhav Global Ltd", "sector": "Gems, Jewellery & Lifestyle E-commerce", "symbol": "VAIBHAVGBL", "catalyst": "Omnichannel TV home shopping & digital live shopping network across US, UK, and Germany"},
    "THANGAMAYL.NS": {"name": "Thangamayil Jewellery Ltd", "sector": "Gems & Jewellery Retail", "symbol": "THANGAMAYL", "catalyst": "High density retail branch expansion in Tier-2/3 South Indian cities"},
    "PCJEWELLER.NS": {"name": "PC Jeweller Ltd", "sector": "Gems & Jewellery Manufacturing", "symbol": "PCJEWELLER", "catalyst": "Debt restructuring settlement with banking consortium and operational re-ramp"},
    # Textiles & Apparel
    "TRIDENT.NS": {"name": "Trident Ltd", "sector": "Textiles & Home Furnishings", "symbol": "TRIDENT", "catalyst": "Global home textiles recovery, yarn debottlenecking, and captive solar energy integration"},
    "WELSPUNLIV.NS": {"name": "Welspun Living Ltd", "sector": "Textiles & Advanced Materials", "symbol": "WELSPUNLIV", "catalyst": "Big-box US retail shelf-space expansion, hospitality sector demand, and flooring exports"},
    "GOKEX.NS": {"name": "Gokaldas Exports Ltd", "sector": "Textiles & Apparel Exports", "symbol": "GOKEX", "catalyst": "Free Trade Agreement (FTA) tailwinds, global apparel brand sourcing diversification"},
}

_NSE_MIDCAP_UNIVERSE: dict[str, dict] = {
    "PERSISTENT.NS": {"name": "Persistent Systems Ltd", "sector": "Digital Engineering & Enterprise IT", "symbol": "PERSISTENT", "catalyst": "Enterprise AI integrations and consistent BFSI deal wins"},
    "DIXON.NS": {"name": "Dixon Technologies (India) Ltd", "sector": "Electronics Manufacturing Services", "symbol": "DIXON", "catalyst": "Smartphone manufacturing under PLI and domestic display assembly"},
    "POLYCAB.NS": {"name": "Polycab India Ltd", "sector": "Wires, Cables & Fast-Moving Electricals", "symbol": "POLYCAB", "catalyst": "Real estate construction cycle and institutional infrastructure demand"},
    "MAXHEALTH.NS": {"name": "Max Healthcare Institute Ltd", "sector": "Healthcare & Hospital Networks", "symbol": "MAXHEALTH", "catalyst": "Brownfield bed expansion and high ARPOB operational efficiency"},
    "CUMMINSIND.NS": {"name": "Cummins India Ltd", "sector": "Power Generation & Heavy Engineering", "symbol": "CUMMINSIND", "catalyst": "Data center backup power demand and CPCB IV+ compliant power systems"},
    "BHARATFORG.NS": {"name": "Bharat Forge Ltd", "sector": "Forging, Defence & Auto Components", "symbol": "BHARATFORG", "catalyst": "Artillery gun export execution and aerospace component ramp-up"},
    "FEDERALBNK.NS": {"name": "The Federal Bank Ltd", "sector": "Private Commercial Banking", "symbol": "FEDERALBNK", "catalyst": "Fintech co-lending partnerships and steady asset quality improvement"},
    "ASHOKLEY.NS": {"name": "Ashok Leyland Ltd", "sector": "Commercial Vehicles & Defense Mobility", "symbol": "ASHOKLEY", "catalyst": "Medium and heavy commercial vehicle replacement cycle and bus tenders"},
    "COFORGE.NS": {"name": "Coforge Ltd", "sector": "Information Technology Solutions", "symbol": "COFORGE", "catalyst": "Banking and travel vertical recovery and Cigniti integration synergies"},
    "MPHASIS.NS": {"name": "Mphasis Ltd", "sector": "Cloud & Cognitive IT Services", "symbol": "MPHASIS", "catalyst": "Mortgage business recovery and direct channel client ramp-up"},
    "TATACOMM.NS": {"name": "Tata Communications Ltd", "sector": "Telecommunications & Cloud Networking", "symbol": "TATACOMM", "catalyst": "Digital fabric and enterprise cloud network adoption"},
    "VOLTAS.NS": {"name": "Voltas Ltd (Tata Group)", "sector": "Consumer Air Conditioning & Engineering", "symbol": "VOLTAS", "catalyst": "Record summer AC sales and international engineering project execution"},
    "ASTRAL.NS": {"name": "Astral Ltd", "sector": "Building Materials & Piping Systems", "symbol": "ASTRAL", "catalyst": "Real estate plumbing demand and expansion into bathware and adhesives"},
    "OBEROIRLTY.NS": {"name": "Oberoi Realty Ltd", "sector": "Premium Real Estate", "symbol": "OBEROIRLTY", "catalyst": "High luxury residential pre-sales in Mumbai"},
    "PHOENIXLTD.NS": {"name": "The Phoenix Mills Ltd", "sector": "Retail Destination & Commercial Real Estate", "symbol": "PHOENIXLTD", "catalyst": "Rising retail mall consumption and new mall operationalization"},
    # Gems & Jewellery
    "KALYANKJIL.NS": {"name": "Kalyan Jewellers India Ltd", "sector": "Gems & Jewellery Retail", "symbol": "KALYANKJIL", "catalyst": "Rapid franchise-model showroom expansion across India & Middle East, plus online Candere momentum"},
    "SENCO.NS": {"name": "Senco Gold Ltd", "sector": "Gems & Jewellery Retail", "symbol": "SENCO", "catalyst": "Strong eastern India market dominance, lightweight diamond jewellery growth, and digital gold initiatives"},
    # Textiles & Apparel
    "KPRMILL.NS": {"name": "K.P.R. Mill Ltd", "sector": "Textiles & Apparel Manufacturing", "symbol": "KPRMILL", "catalyst": "Vertically integrated yarn-to-garment manufacturing, ethanol capacity additions, and global retail export contracts"},
    "RAYMOND.NS": {"name": "Raymond Ltd", "sector": "Textiles, Suiting & Lifestyle", "symbol": "RAYMOND", "catalyst": "Corporate restructuring unlocking value in lifestyle and real estate divisions"},
    "PAGEIND.NS": {"name": "Page Industries Ltd", "sector": "Textiles & Innerwear Apparel (Jockey)", "symbol": "PAGEIND", "catalyst": "Premium athleisure brand dominance and expanding women's innerwear distribution footprint"},
}

_NSE_LARGECAP_UNIVERSE: dict[str, dict] = {
    "RELIANCE.NS": {"name": "Reliance Industries Ltd", "sector": "Oil, Telecom & Retail", "symbol": "RELIANCE"},
    "TCS.NS": {"name": "Tata Consultancy Services Ltd", "sector": "IT Services", "symbol": "TCS"},
    "HDFCBANK.NS": {"name": "HDFC Bank Ltd", "sector": "Banking & Financial Services", "symbol": "HDFCBANK"},
    "ICICIBANK.NS": {"name": "ICICI Bank Ltd", "sector": "Banking & Financial Services", "symbol": "ICICIBANK"},
    "INFY.NS": {"name": "Infosys Ltd", "sector": "Digital Services & Consulting", "symbol": "INFY"},
    "BHARTIARTL.NS": {"name": "Bharti Airtel Ltd", "sector": "Telecommunications & Digital Services", "symbol": "BHARTIARTL"},
    "ITC.NS": {"name": "ITC Ltd", "sector": "FMCG, Hotels & Agri-Business", "symbol": "ITC"},
    "SBIN.NS": {"name": "State Bank of India", "sector": "Public Sector Banking", "symbol": "SBIN"},
    "LT.NS": {"name": "Larsen & Toubro Ltd", "sector": "Infrastructure & Heavy Engineering", "symbol": "LT"},
    "HINDUNILVR.NS": {"name": "Hindustan Unilever Ltd", "sector": "Fast-Moving Consumer Goods", "symbol": "HINDUNILVR"},
    "BAJFINANCE.NS": {"name": "Bajaj Finance Ltd", "sector": "Non-Banking Financial Company (NBFC)", "symbol": "BAJFINANCE"},
    "MARUTI.NS": {"name": "Maruti Suzuki India Ltd", "sector": "Passenger Automobile Manufacturing", "symbol": "MARUTI"},
    "ADANIENT.NS": {"name": "Adani Enterprises Ltd", "sector": "Infrastructure & Commodities", "symbol": "ADANIENT"},
    "TITAN.NS": {"name": "Titan Company Ltd (Tata Group)", "sector": "Gems & Jewellery (Tanishq, CaratLane, Mia)", "symbol": "TITAN", "catalyst": "Market leader in branded jewellery with 128+ retail store expansion and high margin wedding collections"},
}

_US_STOCK_UNIVERSE = {
    "LCID": {
        "name": "Lucid Group Inc",
        "symbol": "LCID",
        "exchange": "NASDAQ",
        "sector": "Consumer Discretionary / Electric Vehicles",
        "catalyst": "High initial capital expenditures, factory scaling, and luxury EV unit production costs depressing short-term EPS.",
    },
    "RIVN": {
        "name": "Rivian Automotive Inc",
        "symbol": "RIVN",
        "exchange": "NASDAQ",
        "sector": "Automotive / Commercial & Consumer EV",
        "catalyst": "Massive R&D allocations and manufacturing ramp for next-gen R2 platform keeping GAAP earnings negative.",
    },
    "INTC": {
        "name": "Intel Corporation",
        "symbol": "INTC",
        "exchange": "NASDAQ",
        "sector": "Technology / Semiconductors & Foundries",
        "catalyst": "Multi-billion dollar foundry restructuring, manufacturing facility write-downs, and datacenter market share battle.",
    },
    "F": {
        "name": "Ford Motor Company",
        "symbol": "F",
        "exchange": "NYSE",
        "sector": "Consumer Discretionary / Automobile Manufacturing",
        "catalyst": "Model e electric division operational losses and elevated warranty remediation expenses dampening net income.",
    },
    "GM": {
        "name": "General Motors Company",
        "symbol": "GM",
        "exchange": "NYSE",
        "sector": "Consumer Discretionary / Automobile Manufacturing",
        "catalyst": "Significant investments in Cruise autonomous driving tech and EV battery assembly offsetting traditional combustion cash flow.",
    },
    "PLTR": {
        "name": "Palantir Technologies Inc",
        "symbol": "PLTR",
        "exchange": "NYSE",
        "sector": "Technology / Enterprise AI & Big Data",
        "catalyst": "Recent transition into GAAP profitability driven by AIP commercial adoption, producing modest positive EPS on high multiple.",
    },
    "UBER": {
        "name": "Uber Technologies Inc",
        "symbol": "UBER",
        "exchange": "NYSE",
        "sector": "Consumer Discretionary / Mobility Platform",
        "catalyst": "Platform network effects and delivery cost discipline achieving sustained positive operating cash flow.",
    },
    "SNAP": {
        "name": "Snap Inc",
        "symbol": "SNAP",
        "exchange": "NYSE",
        "sector": "Communication Services / Social Media & AR",
        "catalyst": "Direct response ad platform rebuild and heavy augmented reality cloud infrastructure costs limiting net profit.",
    },
    "WBD": {
        "name": "Warner Bros Discovery Inc",
        "symbol": "WBD",
        "exchange": "NASDAQ",
        "sector": "Communication Services / Entertainment",
        "catalyst": "Amortization of merger debt and secular cord-cutting in legacy linear cable television networks.",
    },
    "BA": {
        "name": "The Boeing Company",
        "symbol": "BA",
        "exchange": "NYSE",
        "sector": "Industrials / Aerospace & Commercial Defense",
        "catalyst": "Commercial airframe delivery delays, FAA regulatory inspections, and defense contract cost overruns.",
    },
    "SOFI": {
        "name": "SoFi Technologies Inc",
        "symbol": "SOFI",
        "exchange": "NASDAQ",
        "sector": "Financial Services / Digital Banking & Fintech",
        "catalyst": "Scaling member deposits and financial services productivity driving nascent positive GAAP EPS.",
    },
    "AAPL": {
        "name": "Apple Inc",
        "symbol": "AAPL",
        "exchange": "NASDAQ",
        "sector": "Technology / Hardware & Digital Ecosystem",
        "catalyst": "High-margin Services division and installed device base supporting robust free cash flow and stable EPS.",
    },
    "MSFT": {
        "name": "Microsoft Corporation",
        "symbol": "MSFT",
        "exchange": "NASDAQ",
        "sector": "Technology / Enterprise Cloud & AI",
        "catalyst": "Azure cloud dominance and commercial Copilot adoption generating compound double-digit earnings growth.",
    },
    "NVDA": {
        "name": "Nvidia Corporation",
        "symbol": "NVDA",
        "exchange": "NASDAQ",
        "sector": "Technology / AI Accelerated Compute",
        "catalyst": "Hyperscale AI datacenter demand driving record gross margins and surging earnings per share.",
    },
}


def is_stock_screener_query(query: str) -> bool:
    """Detect queries asking for stock screening, category discovery, or equity ideas.
    Excludes meta-questions asking about guarantees, architecture, or validation.
    """
    import re
    q_low = query.lower()

    meta_patterns = [
        r"\b(can you guarantee|guarantee that|how do you guarantee|how does (it|the screener)|is (it|this|that) hardcoded|are (these|they) hardcoded|explain how|demonstrate with|demonstrate how|why did you (return|select|give)|verify that)\b",
    ]
    if any(re.search(pat, q_low) for pat in meta_patterns):
        return False
    patterns = [
        r"\bsmall\s*cap[s]?\b",
        r"\bsmallcap[s]?\b",
        r"\bmid\s*cap[s]?\b",
        r"\bmidcap[s]?\b",
        r"\blarge\s*cap[s]?\b",
        r"\blargecap[s]?\b",
        r"\bpenny\s*stock[s]?\b",
        r"\b(bullish|bearish|momentum|breakout|multibagger|growth|dividend|value)\s*stocks?\b",
        r"\bstocks?\s*(?:names?)?\s*(?:which|that)?\s*(?:are\s+)?(bullish|bearish|momentum|breakout|multibagger|growth|dividend|value)\b",
        r"\bstocks?\s+to\s+(buy|watch|invest|trade|hold|accumulate)\b",
        r"\bstocks?\s+(in|of|from)\s+(nse|bse|india|indian\s+market|us|usa|united\s+states|nyse|nasdaq|america)\b",
        r"\b(us|american|nyse|nasdaq)\s+stocks?\b",
        r"\b(what|which)\s+(are\s+the\s+)?(best\s+|top\s+)?stocks?\b",
        r"\bstocks?\s+with\s+(low|high|negative|positive|good|bad)\s+(eps|pe|p/e|dividend|earnings|yield)\b",
        r"\b(low|high|negative|positive)\s+(eps|pe|p/e|earnings|dividend)\s+stocks?\b",
        r"\b(stocks?\s+with\s+)?(low|negative|high)\s+eps\b",
        r"\b(best|top|good|recommend|find|show|give)\s+.*stocks?\b",
        r"\bstock\s*screener\b",
        r"\bshares?\s+in\s+(nse|bse|us|nyse|nasdaq)\b",
        r"\bnifty\s*(smallcap|midcap|100|next\s*50|500)\b",
        r"\bnifty\s*50\s*(stocks?|shares?|constituents?|gainers?|losers?|screener|companies)\b",
        r"\b(s&p|sp500|nasdaq\s*100|dow\s*jones)\s*stocks?\b",
        # Sector-specific stock queries
        r"\b(jewell?er[y]?|gems?|ornaments?|gold)\s*(?:and\s*jewell?er[y]?)?\s*stocks?\b",
        r"\b(textiles?|fabrics?|garments?|apparel)\s*stocks?\b",
        r"\b(defence|defense|railway[s]?|renewable[s]?(?:\s+energy)?|solar|wind|infrastructure|infra|power|pharma|banking|bank|it|software|auto|automobile|chemical[s]?)\s*stocks?\b",
        r"\b(stocks?|shares?)\s+(?:in|of|from|related\s+to|for)\s+(?:the\s+)?(jewell?er[y]?|gems?|textiles?|defence|defense|railway[s]?|solar|renewable|pharma|it|banking|auto|infra)\b",
        r"\b(asked\s+for|looking\s+for|show\s+me|find\s+me|suggest|give\s+me|list)\s+.*stocks?\b",
        r"\b.*jewell?er[y]?\s+stocks?\b",
        r"\b(gems?\s*(?:and|&)\s*jewell?er[y]?)\b",
        # Sector ranking, rotation, and performance discovery
        r"\b(top|best|bullish|bearish|leading|lagging|strongest|weakest)\s+.*sectors?\b",
        r"\bsectors?\s+(in|of|on|across)\s+(nse|bse|india|indian\s+market|us|nyse|nasdaq)\b",
        r"\b(which|what)\s+.*sectors?\b",
        r"\bsectors?\s+.*(performing|bullish|bearish|outperforming|gainers?|losers?|leaders?)\b",
        r"\bsector\s*(screener|ranking|performance|rotation|analysis|leaders?)\b",
        r"\bsectoral\s*(performance|indices|trends?|breakdown)\b",
        r"\btop\s*\d*\s*(bullish|bearish|performing)\s*sectors?\b",
    ]
    return any(re.search(pat, q_low) for pat in patterns)


def screen_stocks(query: str, top_k: int = 5) -> dict:
    """
    Screen real stocks from verified universes (US Equities, NSE Small-Cap, Mid-Cap, Large-Cap, Sectors)
    using live Twelve Data / yfinance market prices, real trailing EPS, P/E ratios, market caps,
    and technical momentum indicators.
    """
    import concurrent.futures
    import re
    from modules.technical import compute_indicators, get_signal

    q_low = query.lower()

    # 1. Identify Target Market & Universe
    is_jewellery = any(w in q_low for w in ["jewel", "jewell", "gem", "gems", "ornament", "gold stock", "gold jewellery"])
    is_textile = any(w in q_low for w in ["textil", "fabric", "garment", "apparel", "cotton", "yarn"])
    is_us = bool(re.search(
        r"\b(u\.s\.|usa|america|american|nyse|nasdaq|sp500|s&p|wall street|united states)\b"
        r"|\bus\s+(?:stock|stocks|equit\w*|market|share|shares|tech|compan\w*)\b",
        q_low,
    ))
    is_low_eps = any(k in q_low for k in ["low eps", "negative eps", "low earnings per share", "declining eps", "lowest eps"])
    is_high_eps = any(k in q_low for k in ["high eps", "strong eps", "highest eps", "strong earnings"])
    is_low_pe = any(k in q_low for k in ["low pe", "low p/e", "cheap", "undervalued", "low valuation"])
    is_dividend = any(k in q_low for k in ["dividend", "high yield", "dividend yield"])
    is_bullish_requested = any(w in q_low for w in ["bullish", "uptrend", "breakout", "momentum", "buy", "growth", "high return", "multibagger"])

    if is_jewellery and is_textile:
        target_category = "gems_jewellery_textiles"
        category_label = "Indian Textiles, Gems & Jewellery Sectors"
        universe = {
            "TITAN.NS": _NSE_LARGECAP_UNIVERSE["TITAN.NS"],
            "KALYANKJIL.NS": _NSE_MIDCAP_UNIVERSE["KALYANKJIL.NS"],
            "SENCO.NS": _NSE_MIDCAP_UNIVERSE["SENCO.NS"],
            "VAIBHAVGBL.NS": _NSE_SMALLCAP_UNIVERSE["VAIBHAVGBL.NS"],
            "THANGAMAYL.NS": _NSE_SMALLCAP_UNIVERSE["THANGAMAYL.NS"],
            "PCJEWELLER.NS": _NSE_SMALLCAP_UNIVERSE["PCJEWELLER.NS"],
            "PAGEIND.NS": _NSE_MIDCAP_UNIVERSE["PAGEIND.NS"],
            "KPRMILL.NS": _NSE_MIDCAP_UNIVERSE["KPRMILL.NS"],
            "RAYMOND.NS": _NSE_MIDCAP_UNIVERSE["RAYMOND.NS"],
            "TRIDENT.NS": _NSE_SMALLCAP_UNIVERSE["TRIDENT.NS"],
            "WELSPUNLIV.NS": _NSE_SMALLCAP_UNIVERSE["WELSPUNLIV.NS"],
            "GOKEX.NS": _NSE_SMALLCAP_UNIVERSE["GOKEX.NS"],
        }
    elif is_jewellery:
        target_category = "gems_jewellery"
        category_label = "Indian Gems & Jewellery Sector"
        universe = {
            "TITAN.NS": _NSE_LARGECAP_UNIVERSE["TITAN.NS"],
            "KALYANKJIL.NS": _NSE_MIDCAP_UNIVERSE["KALYANKJIL.NS"],
            "SENCO.NS": _NSE_MIDCAP_UNIVERSE["SENCO.NS"],
            "VAIBHAVGBL.NS": _NSE_SMALLCAP_UNIVERSE["VAIBHAVGBL.NS"],
            "THANGAMAYL.NS": _NSE_SMALLCAP_UNIVERSE["THANGAMAYL.NS"],
            "PCJEWELLER.NS": _NSE_SMALLCAP_UNIVERSE["PCJEWELLER.NS"],
        }
    elif is_textile:
        target_category = "textiles"
        category_label = "Indian Textiles & Apparel Sector"
        universe = {
            "PAGEIND.NS": _NSE_MIDCAP_UNIVERSE["PAGEIND.NS"],
            "KPRMILL.NS": _NSE_MIDCAP_UNIVERSE["KPRMILL.NS"],
            "RAYMOND.NS": _NSE_MIDCAP_UNIVERSE["RAYMOND.NS"],
            "TRIDENT.NS": _NSE_SMALLCAP_UNIVERSE["TRIDENT.NS"],
            "WELSPUNLIV.NS": _NSE_SMALLCAP_UNIVERSE["WELSPUNLIV.NS"],
            "GOKEX.NS": _NSE_SMALLCAP_UNIVERSE["GOKEX.NS"],
        }
    elif is_us:
        target_category = "us_equity"
        category_label = "US Equities (NYSE & NASDAQ)"
        universe = _US_STOCK_UNIVERSE
    elif any(k in q_low for k in ["small cap", "smallcap", "small-cap", "small caps", "smallcaps"]):
        target_category = "small_cap"
        category_label = "NSE Small-Cap (SEBI Definition: Ranked 251st onwards, Market Cap <= Rs 25,000 Cr)"
        universe = _NSE_SMALLCAP_UNIVERSE
    elif any(k in q_low for k in ["mid cap", "midcap", "mid-cap", "mid caps", "midcaps"]):
        target_category = "mid_cap"
        category_label = "NSE Mid-Cap (SEBI Definition: Ranked 101st to 250th, Market Cap Rs 15,000 - Rs 50,000 Cr)"
        universe = _NSE_MIDCAP_UNIVERSE
    elif any(k in q_low for k in ["large cap", "largecap", "large-cap", "large caps", "nifty 50", "bluechip"]):
        target_category = "large_cap"
        category_label = "NSE Large-Cap (SEBI Definition: Top 100 Companies by Market Cap)"
        universe = _NSE_LARGECAP_UNIVERSE
    else:
        # Default to US if not explicit and EPS mentioned, else NSE small-cap
        if is_low_eps or is_high_eps or is_low_pe:
            target_category = "us_equity"
            category_label = "US Equities (NYSE & NASDAQ)"
            universe = _US_STOCK_UNIVERSE
            is_us = True
        else:
            target_category = "small_cap"
            category_label = "NSE Small-Cap (SEBI Definition: Ranked 251st onwards, Market Cap <= Rs 25,000 Cr)"
            universe = _NSE_SMALLCAP_UNIVERSE

    candidate_symbols = list(universe.keys())

    def _eval_stock(symbol: str):
        try:
            meta = universe[symbol]
            price = None
            prev = None
            eps = None
            pe = None
            mcap = None
            currency = "$" if is_us else "Rs "

            # If US stock, query Twelve Data first for live price
            if is_us:
                td = _fetch_twelve_data(symbol)
                if td and td.get("price"):
                    price = td["price"]
                    prev = td.get("previous_close") or price

            # Retrieve fundamentals from yfinance
            tk = yf.Ticker(symbol)
            fast = getattr(tk, "fast_info", {})
            if not price:
                price = fast.get("lastPrice") or fast.get("regularMarketPrice")
            if not price:
                return None
            if not prev:
                prev = fast.get("previousClose") or price
            mcap = fast.get("marketCap")

            # Fundamental ratios
            try:
                inf = tk.info or {}
                eps = inf.get("trailingEps")
                pe = inf.get("trailingPE")
                if not mcap:
                    mcap = inf.get("marketCap")
            except Exception:
                pass

            chg_pct = ((price - prev) / prev * 100) if prev else 0.0

            # Technical indicators
            ind = compute_indicators(symbol) or {}
            rsi = ind.get("rsi")
            ema50 = ind.get("ema50")
            ema200 = ind.get("ema200")
            signal = get_signal(ind) if ind else "NEUTRAL"

            bullish_score = 0
            if signal == "BULLISH":
                bullish_score += 3
            if ema50 and price > ema50:
                bullish_score += 2
            if ema200 and price > ema200:
                bullish_score += 1
            if rsi and 45 <= rsi <= 70:
                bullish_score += 2
            if chg_pct > 0:
                bullish_score += 1

            # Format market cap
            if mcap:
                if is_us:
                    mcap_fmt = f"${mcap / 1e9:.2f}B" if mcap >= 1e9 else f"${mcap / 1e6:.1f}M"
                else:
                    mcap_fmt = f"Rs {mcap / 1e7:,.1f} Cr"
            else:
                mcap_fmt = "N/A"

            return {
                "symbol": symbol,
                "clean_symbol": meta.get("symbol", symbol.replace(".NS", "")),
                "name": meta["name"],
                "exchange": meta.get("exchange", "NSE"),
                "sector": meta.get("sector", "Diversified"),
                "catalyst": meta.get("catalyst", ""),
                "price": round(float(price), 2),
                "currency": currency,
                "change_percent": round(float(chg_pct), 2),
                "eps": round(float(eps), 2) if eps is not None else None,
                "pe": round(float(pe), 2) if pe is not None else None,
                "mcap_str": mcap_fmt,
                "mcap_numeric": float(mcap) if mcap else 0.0,
                "rsi": rsi,
                "ema50": ema50,
                "signal": signal,
                "bullish_score": bullish_score,
            }
        except Exception as exc:
            logger.debug("Screener failed for %s: %s", symbol, exc)
            return None

    screened = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(candidate_symbols), 8)) as executor:
        results = executor.map(_eval_stock, candidate_symbols)
        for r in results:
            if r is not None:
                screened.append(r)

    # 2. Sort by User Criteria
    if is_low_eps:
        # Sort ascending by EPS (negative or lowest first)
        screened.sort(key=lambda x: (x["eps"] if x.get("eps") is not None else 999))
    elif is_high_eps:
        screened.sort(key=lambda x: (x["eps"] if x.get("eps") is not None else -999), reverse=True)
    elif is_low_pe:
        screened.sort(key=lambda x: (x["pe"] if x.get("pe") and x["pe"] > 0 else 999))
    elif is_bullish_requested:
        screened.sort(key=lambda x: (x["bullish_score"], -(x["rsi"] or 50)), reverse=True)
    else:
        screened.sort(key=lambda x: (x["mcap_numeric"] or 0), reverse=True)

    selected = screened[:top_k]
    if not selected:
        return {"category": target_category, "stocks": [], "summary": "No stocks matched screening criteria."}

    # 3. Format Concise Screener Output
    lines = [
        f"[Verified Institutional Stock Screener Data - {category_label}]",
        "| Company | Ticker | Price | EPS | P/E | Market Cap | RSI |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in selected:
        price_str = f"{s['currency']}{s['price']:,.2f}"
        chg_sign = "+" if s["change_percent"] >= 0 else ""
        eps_str = f"{s['currency']}{s['eps']:.2f}" if s["eps"] is not None else "N/A"
        pe_str = f"{s['pe']:.1f}x" if s["pe"] is not None else "N/A"
        rsi_val = f"{s['rsi']:.1f}" if s.get("rsi") is not None else "N/A"
        lines.append(
            f"| {s['name']} | {s['clean_symbol']} | {price_str} ({chg_sign}{s['change_percent']}%) "
            f"| {eps_str} | {pe_str} | {s['mcap_str']} | {rsi_val} |"
        )

    return {
        "category": target_category,
        "stocks": selected,
        "summary": "\n".join(lines)
    }


# ─── Live Deterministic Currency Converter ───────────────────────────────────

_CURRENCY_ALIASES: dict[str, str] = {
    "usd": "USD", "us dollar": "USD", "us dollars": "USD", "dollar": "USD", "dollars": "USD", "$": "USD",
    "inr": "INR", "rupee": "INR", "rupees": "INR", "rs": "INR", "rs.": "INR", "₹": "INR",
    "eur": "EUR", "euro": "EUR", "euros": "EUR", "€": "EUR",
    "gbp": "GBP", "pound": "GBP", "pounds": "GBP", "£": "GBP",
    "jpy": "JPY", "yen": "JPY", "¥": "JPY",
    "aud": "AUD", "cad": "CAD", "chf": "CHF", "sgd": "SGD", "aed": "AED", "cny": "CNY",
}

_CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$", "INR": "₹", "EUR": "€", "GBP": "£", "JPY": "¥",
    "AUD": "A$", "CAD": "C$", "CHF": "CHF ", "SGD": "S$", "AED": "AED ", "CNY": "¥",
}

_MAGNITUDE_WORDS: dict[str, float] = {
    "k": 1e3, "thousand": 1e3,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
    "m": 1e6, "million": 1e6, "mn": 1e6,
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
    "b": 1e9, "billion": 1e9, "bn": 1e9,
}


def _format_indian_number(n: float) -> str:
    """Format a number in Indian numbering system (e.g. 9,29,30,000.00)."""
    neg = n < 0
    n = abs(n)
    whole = int(round(n))
    frac = round(n - int(n), 2)
    s = str(int(n))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    else:
        formatted = s
    if abs(n - int(n)) >= 0.005:
        formatted = f"{formatted}.{int(round(frac * 100)):02d}"
    return f"-{formatted}" if neg else formatted


def _fetch_live_fx_rate(src: str, dst: str) -> Optional[float]:
    """Fetch live spot FX rate src -> dst via yfinance (with inverse fallback)."""
    if src == dst:
        return 1.0
    if yf is None:
        return None
    for sym, invert in ((f"{src}{dst}=X", False), (f"{dst}{src}=X", True)):
        try:
            hist = yf.Ticker(sym).history(period="5d")
            if not hist.empty:
                hist = hist.dropna(subset=["Close"])
                if not hist.empty:
                    val = float(hist["Close"].iloc[-1])
                    if val > 0:
                        return (1.0 / val) if invert else val
        except Exception as exc:
            logger.debug("FX fetch failed for %s: %s", sym, exc)
    return None


def parse_and_convert_currency(query: str) -> Optional[dict]:
    """
    Detect and deterministically compute live FX currency conversion queries
    (e.g. '$1,000,000 USD to INR', '1 million usd in inr', 'usd to inr').
    Returns a dict with live rate and concise formatted answer, or None if not an FX conversion query.
    """
    if not query or len(query) > 240:
        return None
    q_clean = query.strip()
    q_low = q_clean.lower()

    # Pattern: optional amount + source currency + ("to" | "in" | "into" | "=") + target currency
    curr_pat = r"(?:us\s+dollars?|dollars?|rupees?|euros?|pounds?|usd|inr|eur|gbp|jpy|aud|cad|chf|sgd|aed|cny|rs\.?)"
    mag_pat = r"(?:thousand|million|billion|lakhs?|lacs?|crores?|mn|bn|cr|k|m|b)"
    pattern = re.compile(
        rf"(?:(?P<sym>[\$₹€£¥])\s*)?"
        rf"(?:(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<mag>{mag_pat})?\s*)?"
        rf"(?P<src>{curr_pat})?\s+"
        rf"(?:to|in|into|=|equals?)\s+"
        rf"(?P<dst>{curr_pat})\b",
        re.IGNORECASE,
    )
    m = pattern.search(q_clean)
    if not m:
        return None

    src_raw = (m.group("src") or m.group("sym") or "").strip().lower()
    dst_raw = (m.group("dst") or "").strip().lower()
    src = _CURRENCY_ALIASES.get(src_raw)
    dst = _CURRENCY_ALIASES.get(dst_raw)
    if not src or not dst or src == dst:
        return None

    num_str = m.group("num")
    mag_str = (m.group("mag") or "").strip().lower()
    amount = float(num_str.replace(",", "")) if num_str else 1.0
    if mag_str:
        amount *= _MAGNITUDE_WORDS.get(mag_str, 1.0)

    rate = _fetch_live_fx_rate(src, dst)
    if rate is None:
        return None

    converted = amount * rate
    src_sym = _CURRENCY_SYMBOLS.get(src, f"{src} ")
    dst_sym = _CURRENCY_SYMBOLS.get(dst, f"{dst} ")

    amt_str = f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"
    if dst == "INR":
        conv_str = f"{dst_sym}{_format_indian_number(converted)}"
        extra = ""
        if converted >= 1e7:
            extra = f" ({dst_sym}{converted / 1e7:,.2f} Crore)"
        elif converted >= 1e5:
            extra = f" ({dst_sym}{converted / 1e5:,.2f} Lakh)"
        answer = (
            f"**{src_sym}{amt_str} {src} = {conv_str} {dst}**{extra}\n"
            f"- Live Rate: `1 {src} = {dst_sym}{rate:,.4f} {dst}`"
        )
    else:
        conv_str = f"{dst_sym}{converted:,.2f}"
        answer = (
            f"**{src_sym}{amt_str} {src} = {conv_str} {dst}**\n"
            f"- Live Rate: `1 {src} = {dst_sym}{rate:,.4f} {dst}`"
        )

    return {
        "amount": amount,
        "from_currency": src,
        "to_currency": dst,
        "rate": round(rate, 6),
        "converted": round(converted, 2),
        "answer": answer,
    }

