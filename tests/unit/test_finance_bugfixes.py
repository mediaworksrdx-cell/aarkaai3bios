"""
Regression tests for Phase 1 core finance bug fixes and simplified templates.
"""
from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from modules import (
    finance,
    finance_calc,
    finance_parser,
    finance_verifier,
    fno_analytics,
    portfolio,
)
from modules.agents.finance import FinanceAgent
from modules.agents.trading import TradingAgent
from modules.tools.finance_code_tool import check_code_safety
from modules.tools.financial_calculator_tool import FinancialCalculatorTool
from modules.tools.financial_data_tool import FinancialDataTool
from modules.tools.market_data_tool import MarketDataTool


# ── 1. finance_calc: bond_ytm (frequency >= 2), irr/xirr >=54 periods, payoff ─

def test_bond_ytm_semiannual_and_quarterly():
    res = finance_calc.bond_ytm(950.0, 1000.0, 0.05, 5.0, 2)
    ytm = res.outputs["ytm"]
    recheck = finance_calc.bond_price(1000.0, 0.05, ytm, 5.0, 2).outputs["price"]
    assert abs(recheck - 950.0) < 1e-6

    res_q = finance_calc.bond_ytm(1020.0, 1000.0, 0.06, 3.0, 4)
    recheck_q = finance_calc.bond_price(1000.0, 0.06, res_q.outputs["ytm"], 3.0, 4).outputs["price"]
    assert abs(recheck_q - 1020.0) < 1e-6


def test_irr_and_xirr_long_horizon_no_underflow():
    # 60 monthly periods (previously crashed with ZeroDivisionError at t>=54)
    cfs = [-1000.0] + [25.0] * 60
    res = finance_calc.irr(cfs)
    r = res.outputs["irr"]
    assert 0.01 < r < 0.03
    npv_at_irr = sum(cf / (1.0 + r) ** t for t, cf in enumerate(cfs))
    assert abs(npv_at_irr) < 1e-6

    # XIRR over 60 years
    dates = [date(2000 + i, 1, 1) for i in range(61)]
    xres = finance_calc.xirr(cfs, dates, 365.0)
    assert 0.01 < xres.outputs["xirr"] < 0.03


def test_option_strategy_breakeven_on_highest_strike():
    legs = [
        {"type": "call", "strike": 100.0, "premium": 10.0, "quantity": 1.0},
        {"type": "call", "strike": 110.0, "premium": 0.0, "quantity": -1.0},
    ]
    res = finance_calc.option_strategy_payoff(legs)
    assert res.outputs.get("breakeven_1") == 110.0


# ── 2. finance.py: INR Lakh Cr divisor, RSI None formatting, "us" word boundary

def test_format_large_number_inr_lakh_crore():
    assert finance._format_large_number(20_000_000_000_000, "INR") == "₹20.00 Lakh Cr"
    assert finance._format_large_number(1_500_000_000_000, "INR") == "₹1.50 Lakh Cr"
    assert finance._format_large_number(500_000_000_000, "INR") == "₹50000.00 Cr"


def test_screen_stocks_none_rsi_and_us_word_boundary():
    fake_tk = MagicMock()
    fake_tk.fast_info = {"lastPrice": 1500.0, "previousClose": 1480.0, "marketCap": 5e10}
    fake_tk.info = {"trailingEps": 45.0, "trailingPE": 33.3, "marketCap": 5e10}

    with patch("modules.finance.yf") as mock_yf, \
         patch("modules.technical.compute_indicators", return_value=None):
        mock_yf.Ticker.return_value = fake_tk
        # "industrial" contains "us" substring — must NOT route to US equities
        res = finance.screen_stocks("top industrial small cap stocks for us", top_k=2)
        assert res["category"] == "small_cap"
        assert "N/A" in res["summary"]
        # Simplified template: no bloated provenance audit table
        assert "Field-Level Data Lineage" not in res["summary"]
        assert "CRITICAL ENFORCEMENT RULES" not in res["summary"]


# ── 3. agents/finance.py & agents/trading.py: live quote + simplified template

def test_finance_agent_live_quote_handler():
    agent = FinanceAgent()
    mock_payload = {
        "tickers": ["AAPL"],
        "data": {
            "AAPL": {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "price": 195.5,
                "currency": "USD",
                "change": 2.5,
                "change_percent": 1.29,
            }
        },
        "summary": "• Apple Inc. (AAPL): USD 195.5, Change: 2.5 (1.29%)",
    }
    with patch("modules.finance.get_market_data", return_value=mock_payload):
        out = agent._handle_live_market_data_query("What is the current price of Apple?")
        assert out is not None
        assert "AAPL" in out
        assert "195.5" in out


def test_market_datetime_handlers_no_ist_on_nyse():
    fa = FinanceAgent()
    ta = TradingAgent()
    for agent in (fa, ta):
        out = agent._handle_market_datetime_query("What are NYSE trading hours?")
        assert out is not None
        assert "America/New_York" in out
        assert "IST" not in out


# ── 4. financial_data_tool.py: default statement_type matches fundamentals.py

def test_financial_data_tool_default_statement_type():
    tool = FinancialDataTool()
    with patch("modules.fundamentals.get_financial_statements", return_value={"annual": {"2024": {"Revenue": 100}}, "quarterly": {}}) as mock_fn:
        out = tool.execute({"action": "financials", "symbol": "AAPL"})
        mock_fn.assert_called_once_with("AAPL", "income")
        assert "Invalid statement_type" not in out


# ── 5. finance_parser.py: detect_concepts('payback') & scaled _number_list

def test_detect_concepts_payback_no_keyerror():
    concepts = finance_parser.detect_concepts("what is payback period?")
    assert "payback" in concepts


def test_number_list_respects_crore_lakh_multipliers():
    parsed = finance_parser.parse("NPV of cash flows -1 crore, 50 lakh, 60 lakh, 40 lakh at 10%")
    assert parsed is not None and parsed.complete
    assert parsed.kwargs["cash_flows"] == [-1e7, 5e6, 6e6, 4e6]


# ── 6. fno_analytics.py: string keys in max_pain & case-insensitive option_type

def test_compute_max_pain_string_keys():
    res = fno_analytics.compute_max_pain({
        "100": {"call_oi": 10, "put_oi": 5},
        "110": {"call_oi": 5, "put_oi": 10},
    })
    assert res["max_pain_strike"] in (100.0, 110.0)


def test_black_scholes_and_greeks_case_insensitive_at_expiry():
    assert fno_analytics.black_scholes_price(120, 100, 0, 0.05, 0.2, "CALL") == 20.0
    assert fno_analytics.black_scholes_price(80, 100, 0, 0.05, 0.2, "PUT") == 20.0
    g_call = fno_analytics.compute_greeks(120, 100, 0, 0.05, 0.2, "CALL")
    g_put = fno_analytics.compute_greeks(80, 100, 0, 0.05, 0.2, "PUT")
    assert g_call["delta"] == 1.0
    assert g_put["delta"] == -1.0


# ── 7. market_data_tool.py: action="iv" computes real IV from chain

def test_market_data_tool_iv_action():
    tool = MarketDataTool()
    mock_chain = {
        "symbol": "AAPL",
        "calls": [{"strike": 100, "impliedVolatility": 0.25}],
        "puts": [{"strike": 100, "impliedVolatility": 0.35}],
    }
    with patch("modules.finance.get_options_chain", return_value=mock_chain):
        out = tool.execute({"action": "iv", "symbol": "AAPL"})
        assert "30.00%" in out
        assert "N/A" not in out


# ── 8. financial_calculator_tool.py: xirr parses JSON ISO date strings

def test_financial_calculator_tool_xirr_iso_dates():
    tool = FinancialCalculatorTool()
    out = tool.execute({
        "action": "xirr",
        "cash_flows": [-100.0, 120.0],
        "dates": ["2025-01-01", "2026-01-01"],
        "day_count": 365,
        "_user_id": "test_user",
    })
    data = json.loads(out)
    assert abs(data["outputs"]["xirr_pct"] - 20.0) < 0.01


# ── 9. finance_verifier.py: catches hallucinated primary output & simple format

def test_finance_verifier_catches_partial_mismatch():
    res = finance_calc.cagr(100, 200, 5)
    draft = "The CAGR over 5 years is 99.99% because the total growth was 2 times."
    verified = finance_verifier.verify_and_reconcile("cagr from 100 to 200 in 5 years", draft, res)
    assert "14.87%" in verified
    # Simplified template: no verbose multi-section headers
    assert "Step-by-Step Derivation" not in verified
    assert "Analytical Context" not in verified


# ── 10. finance_code_tool.py: AST blocks __builtins__ subscript & pathlib

def test_finance_code_tool_ast_blocks_bypasses():
    safe1, v1 = check_code_safety("__builtins__['__import__']('os').system('id')")
    assert not safe1 and v1

    safe2, v2 = check_code_safety("import pathlib; pathlib.Path('/etc/passwd').read_text()")
    assert not safe2 and v2

    safe3, v3 = check_code_safety("().__class__.__base__.__subclasses__()")
    assert not safe3 and v3

    # Legitimate finance math remains allowed
    safe_ok, v_ok = check_code_safety("import math\nprint(math.sqrt(252) * 0.01)")
    assert safe_ok and not v_ok


# ── 11. portfolio.py: None price safety & sell cost-basis preservation

def test_portfolio_none_price_and_sell_preserves_avg_cost(monkeypatch):
    # Use isolated in-memory sqlite DB for portfolio tests
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from database import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine)
    monkeypatch.setattr(portfolio, "SessionLocal", TestSession)

    # Reject negative quantity on new holding
    err = portfolio.add_holding("u1", "AAPL", -5, 100.0)
    assert err["status"] == "error"

    # Buy 10 @ 100
    r1 = portfolio.add_holding("u1", "AAPL", 10, 100.0)
    assert r1["status"] == "success"
    assert r1["holding"]["avg_price"] == 100.0

    # Partial sell 4 @ 150 -> avg_price must stay 100.0, qty becomes 6
    r2 = portfolio.add_holding("u1", "AAPL", -4, 150.0)
    assert r2["status"] == "success"
    assert r2["holding"]["quantity"] == 6
    assert r2["holding"]["avg_price"] == 100.0

    # Oversell rejected
    r3 = portfolio.add_holding("u1", "AAPL", -10, 150.0)
    assert r3["status"] == "error"

    # Price fetch returning None must not crash or report -100% P&L
    monkeypatch.setattr(portfolio, "get_current_price", lambda sym: None)
    holdings = portfolio.get_holdings("u1")
    assert len(holdings) == 1
    assert holdings[0]["current_price"] is None
    assert holdings[0]["pnl"] is None
    assert holdings[0]["pnl_pct"] is None

    summary = portfolio.get_portfolio_summary("u1")
    assert summary["total_invested"] == 600.0
    assert summary["total_pnl"] == 0.0
    assert summary["total_pnl_pct"] == 0.0


def test_technical_summary_includes_support_resistance_and_pivots():
    from modules import technical

    sample_ind = {
        "symbol": "NVDA", "current_price": 138.50, "prev_close": 137.00,
        "pivot_point": 137.20, "support_1": 135.10, "support_2": 133.40, "support_3": 131.30,
        "resistance_1": 139.30, "resistance_2": 141.00, "resistance_3": 143.10,
        "swing_low_20d": 130.00, "swing_high_20d": 145.00,
        "swing_low_50d": 120.50, "swing_high_50d": 149.75,
        "rsi": 58.2, "macd": 1.2, "macd_signal": 0.9, "macd_histogram": 0.3, "macd_crossover": "none",
        "ema20": 136.0, "ema50": 132.0, "ema200": 118.0,
        "bb_lower": 129.0, "bb_upper": 144.0, "bb_position": 0.63,
        "atr": 3.5, "volume": 45000000, "volume_ratio": 1.1,
    }
    summary = technical.format_technical_summary("NVDA", sample_ind, "BULLISH")
    assert "Pivot Point: $137.2" in summary
    assert "Support Levels: S1=$135.1 | S2=$133.4 | S3=$131.3" in summary
    assert "Resistance Levels: R1=$139.3 | R2=$141.0 | R3=$143.1" in summary
    assert "20D Swing Range: Low $130.0" in summary
    assert "50D Swing Range: Low $120.5" in summary


def test_external_models_receive_live_market_and_support_resistance_context(monkeypatch):
    from unittest.mock import MagicMock
    import _pipeline_legacy as pl
    from modules import technical

    sample_ind = {
        "symbol": "NVDA", "current_price": 138.50, "prev_close": 137.00,
        "pivot_point": 137.20, "support_1": 135.10, "support_2": 133.40, "support_3": 131.30,
        "resistance_1": 139.30, "resistance_2": 141.00, "resistance_3": 143.10,
        "swing_low_20d": 130.00, "swing_high_20d": 145.00,
        "swing_low_50d": 120.50, "swing_high_50d": 149.75,
        "rsi": 58.2, "macd": 1.2, "macd_signal": 0.9, "macd_histogram": 0.3, "macd_crossover": "none",
        "ema20": 136.0, "ema50": 132.0, "ema200": 118.0,
        "bb_lower": 129.0, "bb_upper": 144.0, "bb_position": 0.63,
        "atr": 3.5, "volume": 45000000, "volume_ratio": 1.1,
    }
    mock_fin = MagicMock()
    mock_fin.is_stock_screener_query.return_value = False
    mock_fin.extract_tickers.return_value = ["NVDA"]
    mock_fin.get_market_data.return_value = {"summary": "NVDA: $138.50 (+1.09%)"}
    mock_web = MagicMock()

    monkeypatch.setattr(technical, "compute_indicators", lambda sym, period="1y": sample_ind)
    ctx, srcs = pl._build_external_live_context("what is NVDA current support level?", mock_fin, mock_web)

    assert "[Live Market Data]" in ctx
    assert "NVDA: $138.50" in ctx
    assert "[Technical Analysis & Support/Resistance]" in ctx
    assert "Support Levels: S1=$135.1" in ctx
    assert "finance" in srcs
    assert "technical" in srcs
