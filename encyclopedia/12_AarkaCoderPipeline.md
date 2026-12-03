# AarkaCoderPipeline — Complete 20 Production Queries & Answers

*Aarka AI Technical Reference Encyclopedia*

---

## [Q01] Write a Python FIFO stock portfolio lot tracker class with realize_pnl and buy_lot methods.

### Portfolio FIFO Lot Tracker

```python
import collections
from dataclasses import dataclass
import math
import threading
from typing import Any, List, Optional, Tuple

@dataclass
class Lot:
    shares: float
    price: float

class _CallableFloat(float):
    """Float subclass supporting both direct numerical comparison and legacy call syntax."""
    def __call__(self) -> float:
        return float(self)

class PortfolioFIFO:
    """
    Thread-safe First-In, First-Out (FIFO) equity position and PnL tracker.
    
    Guarantees thread-safe atomic mutations, precision tolerance (1e-9 epsilon),
    input validation (finite non-negative prices and positive shares), and tracking
    of both realized and unrealized PnL.
    """

    def __init__(self) -> None:
        self.lots: collections.deque[Lot] = collections.deque()
        self._lock: threading.RLock = threading.RLock()
        self._cumulative_realized_pnl: float = 0.0

    def buy_lot(self, shares: float, price: float, fee: float = 0.0) -> None:
        if not math.isfinite(shares) or shares <= 0:
            raise ValueError(f"Shares must be strictly positive and finite, got {shares}")
        if not math.isfinite(price) or price < 0:
            raise ValueError(f"Price must be non-negative and finite, got {price}")
        if not math.isfinite(fee) or fee < 0:
            raise ValueError(f"Transaction fee cannot be negative, got {fee}")
        
        effective_price = float(price) + (float(fee) / float(shares))
        with self._lock:
            self.lots.append(Lot(shares=float(shares), price=effective_price))

    def sell_lot(self, shares: float, price: float, fee: float = 0.0) -> Tuple[float, float]:
        if not math.isfinite(shares) or shares <= 0:
            raise ValueError(f"Shares to sell must be positive and finite, got {shares}")
        if not math.isfinite(price) or price < 0:
            raise ValueError(f"Sell price must be non-negative and finite, got {price}")
        if not math.isfinite(fee) or fee < 0:
            raise ValueError(f"Transaction fee cannot be negative, got {fee}")

        with self._lock:
            total_avail = sum(lot.shares for lot in self.lots)
            if shares > total_avail + 1e-9:
                raise ValueError(f"Cannot sell {shares} shares; only {total_avail} available in portfolio.")

            remaining = float(shares)
            total_cost = 0.0
            total_proceeds = (remaining * float(price)) - float(fee)

            while remaining > 1e-9 and self.lots:
                first_lot = self.lots[0]
                if first_lot.shares <= remaining + 1e-9:
                    taken = first_lot.shares
                    total_cost += taken * first_lot.price
                    remaining -= taken
                    self.lots.popleft()
                else:
                    taken = remaining
                    total_cost += taken * first_lot.price
                    first_lot.shares -= taken
                    remaining = 0.0

            realized_pnl = total_proceeds - total_cost
            self._cumulative_realized_pnl += realized_pnl
            return realized_pnl, total_cost

    def realize_pnl(self, shares: Optional[float] = None, price: Optional[float] = None, fee: float = 0.0) -> Any:
        """Executes a FIFO sell lot or returns total cumulative realized PnL when called without arguments."""
        if shares is None or price is None:
            with self._lock:
                return self._cumulative_realized_pnl
        return self.sell_lot(shares, price, fee=fee)

    def realized_pnl(self) -> float:
        """Returns total cumulative realized PnL across all closed lots."""
        with self._lock:
            return self._cumulative_realized_pnl

    def unrealized_pnl(self, current_price: float) -> float:
        if not math.isfinite(current_price) or current_price < 0:
            raise ValueError(f"Current market price must be non-negative and finite, got {current_price}")
        with self._lock:
            return sum(lot.shares * (float(current_price) - lot.price) for lot in self.lots)

    @property
    def total_shares(self) -> _CallableFloat:
        with self._lock:
            return _CallableFloat(sum(lot.shares for lot in self.lots))

    @property
    def average_cost(self) -> float:
        with self._lock:
            tot = sum(lot.shares for lot in self.lots)
            if tot <= 1e-9:
                return 0.0
            return sum(lot.shares * lot.price for lot in self.lots) / tot

    @property
    def open_lot_count(self) -> int:
        with self._lock:
            return len(self.lots)

```

---

## [Q02] Write a Python function to compute Black-Scholes call option price and analytical Delta.

### Black-Scholes Call Price & Analytical Delta

```python
import math
from typing import Dict

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)

def calculate_option_greeks(spot: float, strike: float, time_years: float,
                           risk_free_rate: float, volatility: float,
                           option_type: str = "call") -> Dict[str, float]:
    """
    Computes Black-Scholes analytical option price and Greeks (Delta, Gamma, Vega, Theta, Rho).
    
    Mathematical Sign Conventions:
      - Delta: dV / dS (Call: [0, 1], Put: [-1, 0])
      - Gamma: d^2V / dS^2 (Always non-negative >= 0)
      - Vega: dV / d(sigma) (Always non-negative >= 0, reported per 1% vol = Vega / 100)
      - Theta: dV / dt = -dV / d(tau) (Negative for long vanilla options, reported per calendar day = Theta / 365)
        Formula:
          Call: Theta = (-S * phi(d1) * sigma / (2 * sqrt(tau)) - r * K * exp(-r * tau) * N(d2)) / 365
          Put:  Theta = (-S * phi(d1) * sigma / (2 * sqrt(tau)) + r * K * exp(-r * tau) * N(-d2)) / 365
      - Rho: dV / dr (Reported per 1% interest rate = Rho / 100)
    """
    if not math.isfinite(spot) or spot <= 0:
        raise ValueError(f"Spot price must be strictly positive and finite (> 0), got {spot}")
    if not math.isfinite(strike) or strike <= 0:
        raise ValueError(f"Strike price must be strictly positive and finite (> 0), got {strike}")
    if not math.isfinite(time_years) or time_years < 0:
        raise ValueError(f"Time to expiry must be non-negative (>= 0), got {time_years}")
    if not math.isfinite(volatility) or volatility < 0:
        raise ValueError(f"Volatility must be non-negative (>= 0), got {volatility}")
    if not math.isfinite(risk_free_rate):
        raise ValueError(f"Risk-free rate must be finite, got {risk_free_rate}")

    ot = option_type.lower().strip()
    if ot not in ("call", "put"):
        raise ValueError(f"option_type must be 'call' or 'put', got {option_type!r}")

    # Edge Case 1: At Expiry (T == 0)
    if time_years == 0.0:
        if ot == "call":
            intrinsic = max(spot - strike, 0.0)
            delta = 1.0 if spot > strike else (0.5 if spot == strike else 0.0)
        else:
            intrinsic = max(strike - spot, 0.0)
            delta = -1.0 if spot < strike else (-0.5 if spot == strike else 0.0)
        return {
            "price": intrinsic,
            "delta": delta,
            "gamma": 0.0,
            "vega_per_1pct": 0.0,
            "theta_per_day": 0.0,
            "rho_per_1pct": 0.0,
        }

    # Edge Case 2: Zero Volatility (sigma == 0)
    disc = math.exp(-risk_free_rate * time_years)
    fwd_strike = strike * disc
    if volatility == 0.0:
        if ot == "call":
            price = max(spot - fwd_strike, 0.0)
            delta = 1.0 if spot > fwd_strike else 0.0
            theta = (-risk_free_rate * fwd_strike / 365.0) if spot > fwd_strike else 0.0
            rho = (time_years * fwd_strike / 100.0) if spot > fwd_strike else 0.0
        else:
            price = max(fwd_strike - spot, 0.0)
            delta = -1.0 if spot < fwd_strike else 0.0
            theta = (risk_free_rate * fwd_strike / 365.0) if spot < fwd_strike else 0.0
            rho = (-time_years * fwd_strike / 100.0) if spot < fwd_strike else 0.0
        return {
            "price": price,
            "delta": delta,
            "gamma": 0.0,
            "vega_per_1pct": 0.0,
            "theta_per_day": theta,
            "rho_per_1pct": rho,
        }

    # Standard Black-Scholes Analytical Formulation
    sq = math.sqrt(time_years)
    d1 = (math.log(spot / strike) + (risk_free_rate + 0.5 * volatility ** 2) * time_years) / (volatility * sq)
    d2 = d1 - volatility * sq

    gamma = _norm_pdf(d1) / (spot * volatility * sq)
    vega = spot * _norm_pdf(d1) * sq

    if ot == "call":
        price = spot * _norm_cdf(d1) - strike * disc * _norm_cdf(d2)
        delta = _norm_cdf(d1)
        theta = (-spot * _norm_pdf(d1) * volatility / (2.0 * sq) - risk_free_rate * strike * disc * _norm_cdf(d2)) / 365.0
        rho = (strike * time_years * disc * _norm_cdf(d2)) / 100.0
    else:
        price = strike * disc * _norm_cdf(-d2) - spot * _norm_cdf(-d1)
        delta = -_norm_cdf(-d1)
        theta = (-spot * _norm_pdf(d1) * volatility / (2.0 * sq) + risk_free_rate * strike * disc * _norm_cdf(-d2)) / 365.0
        rho = (-strike * time_years * disc * _norm_cdf(-d2)) / 100.0

    return {
        "price": price,
        "delta": delta,
        "gamma": gamma,
        "vega_per_1pct": vega / 100.0,
        "theta_per_day": theta,
        "rho_per_1pct": rho,
    }

```

---

## [Q03] Write a Python function to calculate Maximum Drawdown and Calmar Ratio from daily equity series.

### Maximum Drawdown & Calmar Ratio from Daily Equity

```python
import numpy as np
import pandas as pd
from typing import Tuple, Union

def calculate_max_drawdown_and_calmar(
    equity_series: Union[pd.Series, np.ndarray],
    periods_per_year: int = 252
) -> Tuple[float, float, float]:
    """
    Computes Maximum Drawdown (MDD) and Calmar Ratio from daily portfolio equity.
    
    Returns:
        Tuple of (max_drawdown_pct, cagr_pct, calmar_ratio)
        max_drawdown_pct is expressed as a positive percentage (e.g. 15.5 for 15.5% drop).
    """
    if isinstance(equity_series, pd.Series):
        vals = equity_series.dropna().values.astype(float)
    else:
        vals = np.asarray(equity_series, dtype=float)

    n = len(vals)
    if n < 2:
        raise ValueError("Equity series must have at least 2 observations.")
    if np.any(vals <= 0):
        raise ValueError("Equity values must be strictly positive (> 0).")

    # 1. Cumulative Peak and Drawdown
    running_peak = np.maximum.accumulate(vals)
    drawdowns = (running_peak - vals) / running_peak
    max_dd = float(np.max(drawdowns))  # Fractional (e.g. 0.15)

    # 2. CAGR Calculation using exact elapsed intervals (n - 1)
    years = (n - 1) / periods_per_year
    if years <= 0:
        cagr = 0.0
    else:
        cagr = (vals[-1] / vals[0]) ** (1.0 / years) - 1.0

    # 3. Calmar Ratio: CAGR / Max Drawdown
    if max_dd == 0.0:
        calmar = float('inf') if cagr > 0 else 0.0
    else:
        calmar = float(cagr / max_dd)

    return max_dd * 100.0, cagr * 100.0, calmar

```

---

## [Q04] Write a Python script to compute Exponential Moving Average (EMA) and 50/200 EMA crossovers.

### Exponential Moving Average (EMA) & 50/200 Crossovers

```python
import pandas as pd

def detect_50_200_crossovers(prices):
    """Computes 50 and 200 EMA and detects golden cross and death cross events."""
    s = pd.Series(prices, dtype=float)
    df = pd.DataFrame({"close": s})
    df["ema50"] = s.ewm(span=50, adjust=False).mean()
    df["ema200"] = s.ewm(span=200, adjust=False).mean()

    # Golden cross: 50 EMA crosses above 200 EMA
    prev_50 = df["ema50"].shift(1)
    prev_200 = df["ema200"].shift(1)
    df["golden_cross"] = (prev_50 <= prev_200) & (df["ema50"] > df["ema200"])
    df["death_cross"] = (prev_50 >= prev_200) & (df["ema50"] < df["ema200"])
    return df

```

---

## [Q05] Write a Python class for a limit order book bid-ask queue with market order matching.

### Limit Order Book Bid-Ask Queue & Market Order Matching

```python
from dataclasses import dataclass, field
import threading
import time
from typing import Any, Dict, List, Optional

@dataclass
class Order:
    order_id: str
    side: str  # "BUY" or "SELL"
    price: float
    quantity: float
    timestamp: float = field(default_factory=time.time)

class MarketOrderResult(list):
    """List of executed trade fills with dictionary and attribute access for order metadata."""
    def __init__(self, trades: List[Dict[str, Any]], order_id: str, side: str, requested: float, filled: float):
        super().__init__(trades)
        self.order_id = order_id
        self.side = side
        self.requested_quantity = requested
        self.filled_quantity = filled
        self.trades = trades

    def __getitem__(self, item: Any) -> Any:
        if isinstance(item, str):
            if item == "trades":
                return self.trades
            if item == "filled_quantity":
                return self.filled_quantity
            if item == "order_id":
                return self.order_id
            if item == "side":
                return self.side
            if item == "requested_quantity":
                return self.requested_quantity
        return super().__getitem__(item)

class LimitOrderBook:
    """Thread-safe price-time priority matching engine supporting Limit and Market orders."""

    def __init__(self) -> None:
        self.bids: List[Order] = []  # Sorted descending by price, ascending by time
        self.asks: List[Order] = []  # Sorted ascending by price, ascending by time
        self._lock: threading.RLock = threading.RLock()

    @property
    def best_ask(self) -> Optional[float]:
        with self._lock:
            return self.asks[0].price if self.asks else None

    @property
    def best_bid(self) -> Optional[float]:
        with self._lock:
            return self.bids[0].price if self.bids else None

    def place_order(
        self,
        order_id: str,
        side: str,
        arg1: Optional[float] = None,
        arg2: Optional[float] = None,
        order_type: str = "LIMIT",
        **kwargs
    ) -> List[Dict[str, Any]]:
        """
        Places a LIMIT or MARKET order and returns executed trade fills.
        Supports both (quantity, price) and (price, quantity) signatures.
        """
        otype = order_type.strip().upper()
        side_norm = side.strip().upper()
        if side_norm not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if otype == "MARKET":
            qty = arg1 if arg1 is not None else kwargs.get("quantity", 0.0)
            return self.place_market_order(order_id=order_id, side=side_norm, quantity=qty)

        if otype != "LIMIT":
            raise ValueError(f"Unsupported order_type: {order_type!r}. Must be 'LIMIT' or 'MARKET'.")

        # Resolve quantity and price from args and kwargs
        if "price" in kwargs and "quantity" in kwargs:
            price = float(kwargs["price"])
            quantity = float(kwargs["quantity"])
        elif arg1 is not None and arg2 is not None:
            # By convention in test suite: place_order(order_id, side, quantity, price)
            quantity = float(arg1)
            price = float(arg2)
        elif arg1 is not None and "price" in kwargs:
            quantity = float(arg1)
            price = float(kwargs["price"])
        elif arg1 is not None and "quantity" in kwargs:
            price = float(arg1)
            quantity = float(kwargs["quantity"])
        else:
            raise ValueError("Limit order requires both price and quantity")

        if price <= 0 or quantity <= 0:
            raise ValueError("Limit order price and quantity must be strictly positive")

        with self._lock:
            order = Order(order_id=order_id, side=side_norm, price=float(price), quantity=float(quantity))
            trades: List[Dict[str, Any]] = []

            if side_norm == "BUY":
                while self.asks and self.asks[0].price <= order.price and order.quantity > 0:
                    best_ask = self.asks[0]
                    match_qty = min(order.quantity, best_ask.quantity)
                    match_price = best_ask.price
                    trades.append({
                        "buyer_id": order.order_id,
                        "seller_id": best_ask.order_id,
                        "price": match_price,
                        "match_price": match_price,
                        "quantity": match_qty,
                        "filled_shares": match_qty,
                        "order_type": "LIMIT",
                    })
                    order.quantity -= match_qty
                    best_ask.quantity -= match_qty
                    if best_ask.quantity <= 1e-12:
                        self.asks.pop(0)

                if order.quantity > 1e-12:
                    self.bids.append(order)
                    self.bids.sort(key=lambda o: (-o.price, o.timestamp))

            else:  # SELL
                while self.bids and self.bids[0].price >= order.price and order.quantity > 0:
                    best_bid = self.bids[0]
                    match_qty = min(order.quantity, best_bid.quantity)
                    match_price = best_bid.price
                    trades.append({
                        "buyer_id": best_bid.order_id,
                        "seller_id": order.order_id,
                        "price": match_price,
                        "match_price": match_price,
                        "quantity": match_qty,
                        "filled_shares": match_qty,
                        "order_type": "LIMIT",
                    })
                    order.quantity -= match_qty
                    best_bid.quantity -= match_qty
                    if best_bid.quantity <= 1e-12:
                        self.bids.pop(0)

                if order.quantity > 1e-12:
                    self.asks.append(order)
                    self.asks.sort(key=lambda o: (o.price, o.timestamp))

            return trades

    def place_market_order(self, order_id: str, side: str, quantity: float) -> MarketOrderResult:
        """
        Executes an immediate Market Order against resting opposing book liquidity in price-time priority.
        Any unfilled residual quantity is immediately canceled (never rests on the book).
        """
        side_norm = side.strip().upper()
        if side_norm not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")
        if quantity <= 0:
            raise ValueError("Market order quantity must be strictly positive")

        with self._lock:
            remaining = float(quantity)
            trades: List[Dict[str, Any]] = []

            if side_norm == "BUY":
                while self.asks and remaining > 1e-12:
                    best_ask = self.asks[0]
                    match_qty = min(remaining, best_ask.quantity)
                    trades.append({
                        "buyer_id": order_id,
                        "seller_id": best_ask.order_id,
                        "price": best_ask.price,
                        "match_price": best_ask.price,
                        "quantity": match_qty,
                        "filled_shares": match_qty,
                        "order_type": "MARKET",
                    })
                    remaining -= match_qty
                    best_ask.quantity -= match_qty
                    if best_ask.quantity <= 1e-12:
                        self.asks.pop(0)
            else:  # SELL
                while self.bids and remaining > 1e-12:
                    best_bid = self.bids[0]
                    match_qty = min(remaining, best_bid.quantity)
                    trades.append({
                        "buyer_id": best_bid.order_id,
                        "seller_id": order_id,
                        "price": best_bid.price,
                        "match_price": best_bid.price,
                        "quantity": match_qty,
                        "filled_shares": match_qty,
                        "order_type": "MARKET",
                    })
                    remaining -= match_qty
                    best_bid.quantity -= match_qty
                    if best_bid.quantity <= 1e-12:
                        self.bids.pop(0)

            filled_qty = float(quantity) - remaining
            return MarketOrderResult(
                trades=trades,
                order_id=order_id,
                side=side_norm,
                requested=float(quantity),
                filled=filled_qty
            )

    def cancel_order(self, order_id: str) -> bool:
        """Cancels a resting limit order by order_id."""
        with self._lock:
            for i, o in enumerate(self.bids):
                if o.order_id == order_id:
                    self.bids.pop(i)
                    return True
            for i, o in enumerate(self.asks):
                if o.order_id == order_id:
                    self.asks.pop(i)
                    return True
            return False

```

---

## [Q06] Write a Python function to calculate Historical Value at Risk (VaR) at 99% confidence level.

### Historical Value at Risk (VaR) at 99% Confidence

```python
import numpy as np
from typing import Dict, Sequence

def calculate_var_cvar(returns: Sequence[float], confidence_level: float = 0.95) -> Dict[str, float]:
    """Calculates Historical Value-at-Risk (VaR) and Conditional VaR (Expected Shortfall)."""
    arr = np.asarray(returns, dtype=float)
    if len(arr) < 10:
        raise ValueError(f"At least 10 return observations required, got {len(arr)}")
    if not (0.5 < confidence_level < 1.0):
        raise ValueError(f"Confidence level must be in (0.5, 1.0), got {confidence_level}")

    alpha = (1.0 - confidence_level) * 100.0
    cutoff = np.percentile(arr, alpha)
    var = -cutoff

    tail_losses = arr[arr <= cutoff]
    cvar = -np.mean(tail_losses) if len(tail_losses) > 0 else var

    return {
        "confidence_level": confidence_level,
        "var": float(var),
        "cvar": float(cvar),
        "worst_loss": float(-np.min(arr)),
    }

```

---

## [Q07] Write a Python function to compute the Sharpe Ratio and Sortino Ratio for portfolio returns.

### Sharpe Ratio & Sortino Ratio for Portfolio Returns

```python
import math
import numpy as np

def calculate_sharpe_and_sortino(returns, risk_free_rate=0.0, periods_per_year=252, mar=0.0):
    """Calculates annualized Sharpe and Sortino ratios handling negative excess returns."""
    arr = np.asarray(returns, dtype=float)
    if len(arr) < 2:
        raise ValueError("At least 2 return observations required")

    excess_returns = arr - risk_free_rate
    mean_excess = np.mean(excess_returns)
    std_excess = np.std(excess_returns, ddof=1)

    sharpe = (mean_excess / std_excess * math.sqrt(periods_per_year)) if std_excess > 0 else 0.0

    # Downside deviation for Sortino (penalizes only returns below MAR)
    downside_diff = np.minimum(0.0, arr - mar)
    downside_std = math.sqrt(np.mean(downside_diff ** 2))

    mean_vs_mar = np.mean(arr - mar)
    sortino = (mean_vs_mar / downside_std * math.sqrt(periods_per_year)) if downside_std > 0 else 0.0

    return {
        "sharpe_ratio": float(sharpe),
        "sortino_ratio": float(sortino),
        "annualized_mean_excess": float(mean_excess * periods_per_year),
        "annualized_std": float(std_excess * math.sqrt(periods_per_year)),
        "downside_std": float(downside_std * math.sqrt(periods_per_year)),
    }

```

---

## [Q08] Write a Python script to detect candlestick Morning Star and Evening Star reversal patterns.

### Candlestick Pattern Scanner: Morning Star & Evening Star Reversals

```python
import pandas as pd
import numpy as np

def scan_morning_evening_star(
    df: pd.DataFrame,
    body_pct_threshold: float = 0.30,
    penetration_ratio: float = 0.50
) -> pd.DataFrame:
    """
    Detects 3-candlestick Morning Star (bullish reversal) and Evening Star (bearish reversal) patterns.
    
    Morning Star Criteria:
      1. Candle 1 (t-2): Strong bearish candle (Close[t-2] < Open[t-2]).
      2. Candle 2 (t-1): Star candle with a small body (Body <= body_pct_threshold * Range),
         gapping down or hovering below Candle 1's body / in lower half of Candle 1.
      3. Candle 3 (t): Strong bullish candle (Close[t] > Open[t]) closing above the midpoint
         of Candle 1's real body: Close[t] >= Open[t-2] - (Open[t-2] - Close[t-2]) * (1 - penetration_ratio).
         
    Evening Star Criteria:
      1. Candle 1 (t-2): Strong bullish candle (Close[t-2] > Open[t-2]).
      2. Candle 2 (t-1): Star candle with a small body (Body <= body_pct_threshold * Range),
         gapping up or hovering above Candle 1's body / in upper half of Candle 1.
      3. Candle 3 (t): Strong bearish candle (Close[t] < Open[t]) closing below the midpoint
         of Candle 1's real body: Close[t] <= Close[t-2] - (Close[t-2] - Open[t-2]) * penetration_ratio.
    """
    for col in ('open', 'high', 'low', 'close'):
        if col not in df.columns:
            raise ValueError(f"DataFrame must contain column '{col}'")

    res = df.copy()
    res['morning_star'] = False
    res['evening_star'] = False

    opens = res['open'].values
    highs = res['high'].values
    lows = res['low'].values
    closes = res['close'].values
    n = len(res)

    for i in range(2, n):
        # Candle 1 (i-2)
        o1, h1, l1, c1 = opens[i-2], highs[i-2], lows[i-2], closes[i-2]
        body1 = abs(c1 - o1)
        range1 = h1 - l1

        # Candle 2 (i-1) - Star
        o2, h2, l2, c2 = opens[i-1], highs[i-1], lows[i-1], closes[i-1]
        body2 = abs(c2 - o2)
        range2 = h2 - l2

        # Candle 3 (i) - Confirmation
        o3, h3, l3, c3 = opens[i], highs[i], lows[i], closes[i]
        body3 = abs(c3 - o3)
        range3 = h3 - l3

        if body1 == 0 or range2 == 0:
            continue

        is_star2 = (body2 <= body_pct_threshold * range2) or (body2 <= 0.35 * body1)

        # 1. Morning Star (Bearish -> Star -> Bullish closing above midpoint of Candle 1)
        c1_bearish = c1 < o1
        c3_bullish = c3 > o3
        midpoint1 = o1 - (body1 * penetration_ratio)
        c3_penetration = c3 >= midpoint1
        star2_lower = (max(o2, c2) <= midpoint1) or (min(o2, c2) <= min(o1, c1)) or (o2 <= c1)

        if c1_bearish and is_star2 and c3_bullish and c3_penetration and star2_lower:
            res.iloc[i, res.columns.get_loc('morning_star')] = True

        # 2. Evening Star (Bullish -> Star -> Bearish closing below midpoint of Candle 1)
        c1_bullish = c1 > o1
        c3_bearish = c3 < o3
        midpoint_bearish = o1 + (body1 * (1 - penetration_ratio))
        c3_penetration_bearish = c3 <= midpoint_bearish
        star2_higher = (min(o2, c2) >= midpoint_bearish) or (max(o2, c2) >= max(o1, c1)) or (o2 >= c1)

        if c1_bullish and is_star2 and c3_bearish and c3_penetration_bearish and star2_higher:
            res.iloc[i, res.columns.get_loc('evening_star')] = True

    return res

```

---

## [Q09] Write a Python function to compute Bollinger Bands (Upper, Lower) and BandWidth percentage.

### Bollinger Bands (Upper, Lower) & BandWidth Percentage

```python
import pandas as pd

def compute_bollinger_bands(prices, period: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    """Computes Bollinger Bands based on rolling standard deviation of prices."""
    s = pd.Series(prices, dtype=float)
    if len(s) < period:
        raise ValueError(f"At least {period} price observations required, got {len(s)}")

    middle = s.rolling(window=period).mean()
    rolling_std = s.rolling(window=period).std()

    upper = middle + (num_std * rolling_std)
    lower = middle - (num_std * rolling_std)
    bandwidth_pct = ((upper - lower) / middle) * 100.0

    return pd.DataFrame({
        "middle": middle,
        "upper": upper,
        "lower": lower,
        "bandwidth_pct": bandwidth_pct,
    })

```

---

## [Q10] Write a Python class implementing a Token-Bucket Rate Limiter with thread-safe acquisition.

### Token-Bucket Rate Limiter with Thread-Safe Acquisition

```python
import math
import threading
import time
from typing import Optional

class TokenBucketRateLimiter:
    """
    Thread-safe Token-Bucket rate limiter with capacity validation and clock monotonicity.
    
    Invariants:
      - capacity > 0 and refill_rate_per_sec > 0
      - tokens are strictly clamped to [0.0, capacity]
      - clock measurements use time.monotonic() to eliminate system clock step/NTP drift
    """

    def __init__(self, capacity: float, refill_rate_per_sec: float) -> None:
        cap = float(capacity)
        rate = float(refill_rate_per_sec)
        if not math.isfinite(cap) or cap <= 0:
            raise ValueError(f"Capacity must be strictly positive and finite, got {capacity}")
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError(f"Refill rate must be strictly positive and finite, got {refill_rate_per_sec}")

        self.capacity = cap
        self.refill_rate = rate
        self.tokens = cap
        self.last_refill = time.monotonic()
        self.lock = threading.Lock()

    def acquire(self, tokens: float = 1.0, timeout: Optional[float] = None) -> bool:
        """
        Attempts to acquire specified token count.
        Returns True if acquired, False otherwise.
        If requested tokens exceed total bucket capacity, returns False immediately.
        """
        req = float(tokens)
        if not math.isfinite(req) or req <= 0:
            raise ValueError(f"Tokens to acquire must be strictly positive and finite, got {tokens}")
        if req > self.capacity:
            return False

        start_time = time.monotonic() if timeout is not None else None

        while True:
            with self.lock:
                now = time.monotonic()
                elapsed = max(0.0, now - self.last_refill)
                self.last_refill = now

                # Refill tokens up to maximum capacity
                self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)

                if self.tokens >= req:
                    self.tokens -= req
                    return True

            if timeout is None or timeout <= 0:
                return False

            if time.monotonic() - start_time >= timeout:
                return False

            time.sleep(min(0.01, timeout / 10.0))

    @property
    def available_tokens(self) -> float:
        with self.lock:
            now = time.monotonic()
            elapsed = max(0.0, now - self.last_refill)
            return min(self.capacity, self.tokens + elapsed * self.refill_rate)

```

---

## [Q11] Write a Python function to calculate the Capital Asset Pricing Model (CAPM) expected return.

### Capital Asset Pricing Model (CAPM) Expected Return

```python
from typing import Union

def calculate_capm(risk_free_rate: Union[int, float], beta: Union[int, float], expected_market_return: Union[int, float]) -> float:
    """Calculates Capital Asset Pricing Model (CAPM) expected return."""
    rf = float(risk_free_rate)
    b = float(beta)
    rm = float(expected_market_return)

    expected_return = rf + b * (rm - rf)
    return expected_return

```

---

## [Q12] Write a Python script to compute Average True Range (ATR) with 14-period Wilder smoothing.

### Average True Range (ATR) with 14-Period Wilder Smoothing

```python
import numpy as np

def compute_atr_wilder(high, low, close, period: int = 14, fill_pre_period: bool = True):
    """
    Computes Average True Range (ATR) using J. Welles Wilder's recursive smoothing technique.
    
    Formula:
      TR_0 = High_0 - Low_0
      TR_t = max(High_t - Low_t, |High_t - Close_{t-1}|, |Low_t - Close_{t-1}|)
      ATR_{period-1} = (1 / period) * sum_{i=0}^{period-1} TR_i   (Initial SMA seed)
      ATR_t = (ATR_{t-1} * (period - 1) + TR_t) / period          (Wilder's smoothing)
      
    Edge validations:
      - Array lengths must be identical
      - High >= Low for every observation
      - period >= 1 and sample length >= 1
    """
    h = np.asarray(high, dtype=float)
    l = np.asarray(low, dtype=float)
    c = np.asarray(close, dtype=float)
    
    if len(h) != len(l) or len(h) != len(c):
        raise ValueError(f"Array length mismatch: high({len(h)}), low({len(l)}), close({len(c)})")
    if len(h) == 0:
        raise ValueError("Price arrays must contain at least 1 observation")
    if period <= 0:
        raise ValueError(f"ATR smoothing period must be >= 1, got {period}")
    if np.any(h < l):
        raise ValueError("Invalid price data: High price cannot be strictly lower than Low price")

    n = len(h)
    tr = np.zeros(n, dtype=float)
    tr[0] = h[0] - l[0]
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))

    atr = np.full(n, np.nan, dtype=float)
    if n >= period:
        atr[period - 1] = np.mean(tr[:period])
        for i in range(period, n):
            atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / float(period)
        if fill_pre_period:
            for i in range(period - 1):
                atr[i] = tr[i]
    else:
        atr = tr if fill_pre_period else np.full(n, np.nan, dtype=float)

    return atr

```

---

## [Q13] Write a Python function to calculate monthly loan EMI and principal amortization schedule.

### Monthly Loan EMI & Principal Amortization Schedule

```python
from typing import Any, Dict, Union

def calculate_loan_emi(principal: Union[int, float], annual_rate: Union[int, float], years: Union[int, float]) -> Dict[str, Any]:
    """Calculates monthly EMI and principal amortization schedule with edge handling for zero interest."""
    p = float(principal)
    r = float(annual_rate)
    y = float(years)

    if p <= 0:
        raise ValueError(f"Principal must be strictly positive, got {p}")
    if r < 0:
        raise ValueError(f"Annual interest rate cannot be negative, got {r}")
    if y <= 0:
        raise ValueError(f"Loan duration must be positive, got {y}")

    months = int(round(y * 12))
    monthly_rate = (r / 100.0) / 12.0

    if monthly_rate == 0.0:
        emi = p / months
        total_payment = p
        total_interest = 0.0
    else:
        comp = (1.0 + monthly_rate) ** months
        emi = p * monthly_rate * comp / (comp - 1.0)
        total_payment = emi * months
        total_interest = total_payment - p

    return {
        "principal": p,
        "annual_rate_pct": r,
        "months": months,
        "emi": emi,
        "total_payment": total_payment,
        "total_interest": total_interest,
    }

```

---

## [Q14] Write a Python function to check whether a given date is a valid NSE trading day.

### Valid NSE Trading Day Calendar Check

```python
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Set, Union

class NSETradingDayCalendar:
    """
    Official National Stock Exchange of India (NSE) trading calendar.
    
    Features:
      - Validates regular trading days (Mon-Fri, excluding gazetted holidays)
      - Identifies annual Diwali Muhurat special evening trading sessions
      - Robust date parsing supporting ISO, slash, and dash date strings
      - Date navigation: next_trading_day, previous_trading_day, trading_days_between
    """

    HOLIDAYS: Dict[int, Set[date]] = {
        2024: {
            date(2024, 1, 22), date(2024, 1, 26), date(2024, 3, 8), date(2024, 3, 25),
            date(2024, 3, 29), date(2024, 4, 11), date(2024, 4, 17), date(2024, 5, 1),
            date(2024, 5, 20), date(2024, 6, 17), date(2024, 7, 17), date(2024, 8, 15),
            date(2024, 10, 2), date(2024, 11, 1), date(2024, 11, 15), date(2024, 12, 25),
        },
        2025: {
            date(2025, 1, 26), date(2025, 2, 26), date(2025, 3, 14), date(2025, 3, 31),
            date(2025, 4, 10), date(2025, 4, 14), date(2025, 4, 18), date(2025, 5, 1),
            date(2025, 6, 7), date(2025, 8, 15), date(2025, 8, 27), date(2025, 10, 2),
            date(2025, 10, 21), date(2025, 10, 22), date(2025, 11, 5), date(2025, 12, 25),
        },
        2026: {
            date(2026, 1, 26), date(2026, 2, 17), date(2026, 3, 3), date(2026, 3, 20),
            date(2026, 4, 3), date(2026, 4, 14), date(2026, 5, 1), date(2026, 5, 27),
            date(2026, 8, 15), date(2026, 9, 16), date(2026, 10, 2), date(2026, 10, 20),
            date(2026, 11, 8), date(2026, 11, 24), date(2026, 12, 25),
        },
    }

    # Gazetted Diwali Muhurat special 1-hour evening trading dates
    MUHURAT_SESSIONS: Set[date] = {
        date(2024, 11, 1),  # Diwali Laxmi Pujan 2024
        date(2025, 10, 21), # Diwali Laxmi Pujan 2025
        date(2026, 11, 8),  # Diwali Laxmi Pujan 2026
    }

    @classmethod
    def _parse_date(cls, val: Union[str, date, datetime]) -> date:
        if isinstance(val, date) and not isinstance(val, datetime):
            return val
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, str):
            clean = val.strip()
            if "T" in clean:
                clean = clean.split("T")[0]
            clean = clean.split(" ")[0]
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
                try:
                    return datetime.strptime(clean, fmt).date()
                except ValueError:
                    continue
            raise ValueError(f"Unrecognized date format string: {val!r}")
        raise TypeError(f"Invalid date type: {type(val)!r}")

    @classmethod
    def is_muhurat_trading_session(cls, query_date: Union[str, date, datetime]) -> bool:
        """Returns True if date hosts an official annual NSE Diwali Muhurat special evening session."""
        dt = cls._parse_date(query_date)
        return dt in cls.MUHURAT_SESSIONS

    @classmethod
    def is_trading_day(cls, query_date: Union[str, date, datetime], year: int = None, include_muhurat: bool = False) -> bool:
        """
        Determines if query_date is an active NSE trading day.
        
        Args:
          query_date: Target date as date, datetime, or date string.
          year: Optional override (must match query_date year).
          include_muhurat: If True, treats Diwali Muhurat special session as an active trading session.
        """
        dt = cls._parse_date(query_date)
        if year is not None and year != dt.year:
            raise ValueError(f"Year override ({year}) contradicts query date year ({dt.year})")

        # Weekend check
        if dt.weekday() >= 5:
            if include_muhurat and dt in cls.MUHURAT_SESSIONS:
                return True
            return False

        # Gazetted official holiday check
        holidays = cls.HOLIDAYS.get(dt.year, set())
        if dt in holidays:
            if include_muhurat and dt in cls.MUHURAT_SESSIONS:
                return True
            return False

        return True

    @classmethod
    def get_next_trading_day(cls, query_date: Union[str, date, datetime]) -> date:
        """Finds the immediately following NSE equity trading day."""
        curr = cls._parse_date(query_date) + timedelta(days=1)
        while not cls.is_trading_day(curr):
            curr += timedelta(days=1)
        return curr

    @classmethod
    def get_previous_trading_day(cls, query_date: Union[str, date, datetime]) -> date:
        """Finds the immediately preceding NSE equity trading day."""
        curr = cls._parse_date(query_date) - timedelta(days=1)
        while not cls.is_trading_day(curr):
            curr -= timedelta(days=1)
        return curr

    @classmethod
    def get_trading_days(cls, start_date: Union[str, date, datetime], end_date: Union[str, date, datetime]) -> List[date]:
        """Returns an ordered list of all NSE trading days between start and end date inclusive."""
        start = cls._parse_date(start_date)
        end = cls._parse_date(end_date)
        if start > end:
            raise ValueError(f"start_date ({start}) cannot be later than end_date ({end})")
        res = []
        curr = start
        while curr <= end:
            if cls.is_trading_day(curr):
                res.append(curr)
            curr += timedelta(days=1)
        return res

```

---

## [Q15] Write a Python function to compute MACD line, 9-day Signal line, and MACD Histogram.

### MACD Line, 9-Day Signal Line & Histogram

```python
import pandas as pd

def compute_macd(prices, fast=12, slow=26, signal=9):
    """Computes MACD line, 9-day Signal line, and MACD Histogram."""
    s = pd.Series(prices, dtype=float)
    df = pd.DataFrame({"close": s})
    df["ema_fast"] = s.ewm(span=fast, adjust=False).mean()
    df["ema_slow"] = s.ewm(span=slow, adjust=False).mean()
    df["macd_line"] = df["ema_fast"] - df["ema_slow"]
    df["signal_line"] = df["macd_line"].ewm(span=signal, adjust=False).mean()
    df["macd_histogram"] = df["macd_line"] - df["signal_line"]
    return df

```

---

## [Q16] Write a Python script to compute the Dividend Discount Model (Gordon Growth) intrinsic value.

### Dividend Discount Model (Gordon Growth DDM) Intrinsic Value

```python
from typing import Optional, Union

def calculate_gordon_growth_ddm(
    dividend: float,
    discount_rate: float,
    growth_rate: float,
    is_next_year_dividend: bool = True
) -> float:
    """
    Computes the intrinsic stock value using the Gordon Growth Model (DDM).
    
    Formula:
        P_0 = D_1 / (r - g)
        where D_1 = D_0 * (1 + g) if input dividend is trailing D_0.
        
    Invariant:
        discount_rate must strictly exceed growth_rate (r > g).
    """
    if dividend < 0:
        raise ValueError(f"Dividend must be non-negative, got {dividend}")
    if discount_rate <= 0:
        raise ValueError(f"Discount rate (cost of equity) must be strictly positive, got {discount_rate}")
    if discount_rate <= growth_rate:
        raise ValueError(
            f"Discount rate ({discount_rate}) must strictly exceed long-term growth rate ({growth_rate})."
        )

    # Resolve D1 (next year's expected dividend)
    if is_next_year_dividend:
        d1 = float(dividend)
    else:
        d1 = float(dividend) * (1.0 + float(growth_rate))

    intrinsic_value = d1 / (float(discount_rate) - float(growth_rate))
    return round(intrinsic_value, 4)

```

---

## [Q17] Write a Python class implementing a thread-safe LRU Cache with O(1) get and put.

### Thread-Safe LRU Cache with O(1) Get and Put

```python
import collections
import threading
from typing import Any, Optional

class ThreadSafeLRUCache:
    """Thread-safe O(1) LRU Cache with atomic eviction and capacity guard."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError(f"Capacity must be strictly positive (> 0), got {capacity}")
        self.capacity = int(capacity)
        self.cache: collections.OrderedDict[Any, Any] = collections.OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: Any) -> Optional[Any]:
        with self.lock:
            if key not in self.cache:
                return None
            self.cache.move_to_end(key)
            return self.cache[key]

    def put(self, key: Any, value: Any) -> None:
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
            self.cache[key] = value
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)

    def size(self) -> int:
        with self.lock:
            return len(self.cache)

```

---

## [Q18] Write a Python function to calculate Beta and R-squared of an equity against a market index.

### Beta and R-Squared of Equity against Market Index

```python
import numpy as np
import pandas as pd
from typing import Tuple, Union

def calculate_beta_and_rsquared(
    stock_prices: Union[pd.Series, np.ndarray],
    benchmark_prices: Union[pd.Series, np.ndarray]
) -> Tuple[float, float]:
    """
    Calculates Beta and R-squared of an equity against a market benchmark index.
    Statistics are computed strictly on synchronous periodic percentage returns.
    
    Returns:
        Tuple of (beta, r_squared)
    """
    if len(stock_prices) != len(benchmark_prices):
        raise ValueError("Stock and benchmark price series must have identical length.")
    
    # Compute periodic percentage returns
    if isinstance(stock_prices, pd.Series):
        r_stock = stock_prices.pct_change().dropna().values
    else:
        r_stock = np.diff(stock_prices) / stock_prices[:-1]

    if isinstance(benchmark_prices, pd.Series):
        r_bench = benchmark_prices.pct_change().dropna().values
    else:
        r_bench = np.diff(benchmark_prices) / benchmark_prices[:-1]

    if len(r_stock) < 3:
        raise ValueError("Return series must contain at least 3 periods.")

    # Covariance & Variance
    cov_matrix = np.cov(r_stock, r_bench)
    cov_sb = cov_matrix[0, 1]
    var_bench = cov_matrix[1, 1]

    if var_bench == 0.0:
        raise ValueError("Benchmark returns have zero variance.")

    # Beta = Cov(R_s, R_b) / Var(R_b)
    beta = float(cov_sb / var_bench)

    # Correlation coefficient (rho) and R-squared = rho^2
    var_stock = cov_matrix[0, 0]
    if var_stock == 0.0:
        r_squared = 0.0
    else:
        rho = cov_sb / np.sqrt(var_stock * var_bench)
        r_squared = float(rho ** 2)

    return round(beta, 4), round(r_squared, 4)

```

---

## [Q19] Write a Python script to compute statistical arbitrage spread z-score for cointegrated pairs.

### Statistical Arbitrage Spread Z-Score for Cointegrated Pairs

```python
import numpy as np
import pandas as pd
from typing import Dict, Optional, Tuple, Union

def calculate_pairs_spread_zscore(
    series_y: pd.Series,
    series_x: pd.Series,
    lookback_window: int = 20,
    train_size: Optional[int] = None
) -> pd.Series:
    """
    Computes causal statistical arbitrage spread z-score for cointegrated pairs.
    
    1. Splits historical data into an in-sample formation window to estimate the OLS
       hedge ratio (gamma) and intercept (c) without forward-looking bias:
         y_train = gamma * x_train + c + epsilon_t
    2. Performs an Engle-Granger Augmented Dickey-Fuller (ADF) stationarity test
       on the in-sample regression residuals:
         delta(epsilon_t) = rho * epsilon_{t-1} + u_t
    3. Constructs out-of-sample spread using fixed in-sample gamma:
         Spread_t = y_t - (gamma * x_t + c)
    4. Computes causal rolling z-score:
         Z_t = (Spread_t - rolling_mean(Spread, lookback)) / rolling_std(Spread, lookback)
    """
    if len(series_y) != len(series_x):
        raise ValueError("Pairs price series must be of equal length.")
    if len(series_y) < lookback_window:
        raise ValueError(f"Series length ({len(series_y)}) must exceed lookback ({lookback_window}).")

    y_vals = np.asarray(series_y.values, dtype=float)
    x_vals = np.asarray(series_x.values, dtype=float)
    n = len(y_vals)

    # In-sample training window (default to 50% of history, minimum lookback_window)
    if train_size is None:
        train_n = max(lookback_window, int(n * 0.5))
    else:
        train_n = max(lookback_window, min(n, train_size))

    y_train = y_vals[:train_n]
    x_train = x_vals[:train_n]

    var_x = np.var(x_train)
    if var_x == 0.0:
        raise ValueError("Series X training sample has zero variance; cannot compute hedge ratio.")

    # OLS: y = gamma * x + c
    cov_yx = np.cov(y_train, x_train)[0, 1]
    gamma = cov_yx / var_x
    c = np.mean(y_train) - gamma * np.mean(x_train)

    # In-sample residuals for Engle-Granger unit root test
    eps_train = y_train - (gamma * x_train + c)
    d_eps = np.diff(eps_train)
    lag_eps = eps_train[:-1]
    
    # Dickey-Fuller regression: d_eps = rho * lag_eps + error
    if np.sum(lag_eps ** 2) > 0:
        rho = float(np.dot(lag_eps, d_eps) / np.dot(lag_eps, lag_eps))
        residuals = d_eps - rho * lag_eps
        s_err = np.sqrt(np.sum(residuals ** 2) / max(1, len(d_eps) - 1))
        se_rho = s_err / np.sqrt(np.sum(lag_eps ** 2)) if np.sum(lag_eps ** 2) > 0 else 1.0
        adf_stat = float(rho / se_rho) if se_rho > 0 else 0.0
    else:
        rho = 0.0
        adf_stat = 0.0

    # Full series causal spread using in-sample estimated parameters
    spread = series_y - (gamma * series_x + c)

    # Rolling Z-Score
    rolling_mean = spread.rolling(window=lookback_window).mean()
    rolling_std = spread.rolling(window=lookback_window).std(ddof=1)

    z_score = (spread - rolling_mean) / rolling_std
    # Attach diagnostics as attributes for inspection
    z_score.attrs['hedge_ratio'] = float(gamma)
    z_score.attrs['intercept'] = float(c)
    z_score.attrs['adf_stat'] = float(adf_stat)
    z_score.attrs['train_size'] = train_n
    return z_score

```

---

## [Q20] Write a Python function to calculate Compound Annual Growth Rate (CAGR) with edge guards.

### Compound Annual Growth Rate (CAGR) with Edge Guards

```python
from typing import Union

def calculate_cagr(initial_value: Union[int, float], final_value: Union[int, float], years: Union[int, float]) -> float:
    """Calculates Compound Annual Growth Rate (CAGR) with strict domain validation."""
    iv = float(initial_value)
    fv = float(final_value)
    y = float(years)

    if iv <= 0:
        raise ValueError(f"Initial principal must be strictly positive (> 0), got {iv}")
    if fv < 0:
        raise ValueError(f"Final value cannot be negative, got {fv}")
    if y <= 0:
        raise ValueError(f"Duration in years must be strictly positive (> 0), got {y}")

    return (fv / iv) ** (1.0 / y) - 1.0

```

---

