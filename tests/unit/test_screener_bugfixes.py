"""
Regression tests for Phase 1 finance screener bugfixes & simplified output template.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from modules.screener.agent import ScreenerAgent
from modules.screener.backtest_engine import BacktestEngine
from modules.screener.data_fetcher import DataFetcher, StockSnapshot
from modules.screener.fno_engine import FnOEngine
from modules.screener.forecast_engine import ForecastEngine
from modules.screener.fundamental_engine import FundamentalEngine
from modules.screener.institutional_engine import InstitutionalEngine
from modules.screener.momentum_engine import MomentumEngine
from modules.screener.regime_engine import RegimeEngine
from modules.screener.risk_engine import RiskEngine
from modules.screener.schemas import (
    ConvictionLevel,
    DataQuality,
    MarketRegime,
    ScoreBreakdown,
    ScreenRequest,
    ScreenResponse,
    ScreenResult,
    SignalType,
)
from modules.screener.sector_engine import SectorMetric, SectorScreenResponse
from modules.screener.smc_engine import SMCEngine
from modules.screener.strategies import (
    BreakoutVolumeSurge,
    BullishRSIDivergence,
    HammerEngulfingReversal,
    OverboughtReversal,
    VWAPReclaimReversal,
)
from modules.screener.universe import UniverseManager


# ─── 1. DataFetcher Fixes ────────────────────────────────────────────────────


class TestDataFetcherBugfixes:
    def setup_method(self):
        DataFetcher().invalidate_cache()

    def test_no_fabricated_reliance_or_sunpharma_on_price_failure(self):
        fetcher = DataFetcher()
        with patch("modules.screener.data_fetcher._fetch_ticker_data", return_value=None):
            assert fetcher.fetch_single("RELIANCE.NS") is None
            assert fetcher.fetch_single("SUNPHARMA.NS") is None

    def test_reliance_52w_not_overwritten_and_de_normalized_and_1y_indicators(self):
        fetcher = DataFetcher()
        mock_ticker = MagicMock()
        mock_ticker.info = {
            "trailingEps": 70.0,
            "trailingPE": 20.0,
            "debtToEquity": 42.0,  # yfinance percentage (0.42x)
            "fiftyTwoWeekHigh": 1600.0,
            "fiftyTwoWeekLow": 1200.0,
        }
        mock_ticker.history.return_value = pd.DataFrame({"Close": [1400.0]})

        mock_indicators = {
            "current_price": 1450.0,
            "rsi": 58.0,
            "ema50": 1400.0,
            "ema200": 1350.0,
            "macd": 5.0,
        }

        with patch("modules.screener.data_fetcher._fetch_ticker_data", return_value={"price": 1450.0, "previous_close": 1440.0, "change_percent": 0.69}), \
             patch("modules.screener.data_fetcher.yf.Ticker", return_value=mock_ticker), \
             patch("modules.screener.data_fetcher.compute_extended_indicators", return_value=dict(mock_indicators)) as mock_ext:
            snap = fetcher.fetch_single("RELIANCE.NS")

        assert snap is not None
        # 1y fetch requested so ema200 is computed
        mock_ext.assert_called_once_with("RELIANCE.NS", "1y")
        # 52w high/low preserved from live info, NOT overwritten to 1310/1050
        assert snap.high_52w == 1600.0
        assert snap.low_52w == 1200.0
        # debtToEquity percentage normalized to ratio
        assert snap.debt_equity == pytest.approx(0.42)
        # price populated alongside current_price
        assert snap.indicators["price"] == 1450.0
        assert snap.indicators["current_price"] == 1450.0
        # Provenance ema_50 / ema_200 populated
        assert snap.provenance.get("ema_50").value == 1400.0
        assert snap.provenance.get("ema_200").value == 1350.0

    def test_cache_respects_include_options_and_bse_currency(self):
        fetcher = DataFetcher()
        mock_ticker = MagicMock()
        mock_ticker.info = {"trailingPE": 15.0}
        mock_ticker.history.return_value = pd.DataFrame({"Close": [500.0]})

        with patch("modules.screener.data_fetcher._fetch_ticker_data", return_value={"price": 500.0, "previous_close": 495.0, "change_percent": 1.0}), \
             patch("modules.screener.data_fetcher.yf.Ticker", return_value=mock_ticker), \
             patch("modules.screener.data_fetcher.compute_extended_indicators", return_value={"current_price": 500.0, "rsi": 55.0}), \
             patch("modules.screener.data_fetcher.get_options_chain", return_value={"calls": []}), \
             patch("modules.screener.data_fetcher.get_open_interest_summary", return_value={"pcr": 1.35, "max_pain": 500.0}):
            snap_no_opt = fetcher.fetch_single("TCS.BO", include_options=False)
            snap_with_opt = fetcher.fetch_single("TCS.BO", include_options=True)

        assert snap_no_opt.exchange == "BSE"
        assert snap_no_opt.currency == "INR"
        assert snap_no_opt.options_data is None
        assert snap_with_opt.options_data is not None
        assert snap_with_opt.options_data["pcr"] == 1.35


# ─── 2. Strategies, Regime & SMC Key Mismatches ─────────────────────────────


class TestIndicatorSchemaAlignment:
    def test_strategies_read_current_price_fallback(self):
        ind = {
            "current_price": 525.0,
            "bb_upper": 520.0,
            "volume_ratio": 2.5,
            "rsi": 60.0,
            "macd_histogram": 1.2,
            "ema20": 500.0,
            "vwap": 510.0,
            "supertrend_direction": 1,
            "adx": 28.0,
        }
        bo = BreakoutVolumeSurge().score(ind, {})
        assert bo.score == 10.0 and bo.triggered is True
        vwap = VWAPReclaimReversal().score(ind, {})
        assert vwap.score == 10.0 and vwap.triggered is True

    def test_candlestick_pattern_key_in_strategies_and_smc(self):
        ind = {
            "current_price": 100.0,
            "rsi": 28.0,
            "volume_ratio": 2.0,
            "bb_lower": 101.0,
            "macd_histogram": -0.2,
            "patterns": [{"pattern": "hammer", "date": "2026-01-01", "signal": "bullish", "confidence": 0.7}],
        }
        res_h = HammerEngulfingReversal().score(ind, {})
        assert res_h.triggered is True
        assert any("hammer" in e for e in res_h.evidence)

        res_div = BullishRSIDivergence().score(ind, {})
        assert any("hammer" in e for e in res_div.evidence)

        ind_ob = {
            "current_price": 200.0,
            "rsi": 85.0,
            "bb_upper": 190.0,
            "macd_histogram": -0.5,
            "volume_ratio": 2.0,
            "patterns": [{"pattern": "bearish_engulfing", "signal": "bearish"}],
        }
        res_ob = OverboughtReversal().score(ind_ob, {})
        assert any("bearish_engulfing" in e for e in res_ob.evidence)

        snap = StockSnapshot(
            symbol="TEST.NS", price=100.0, prev_close=99.0, change_pct=1.0,
            high_52w=150.0, low_52w=98.0,
            indicators={"atr": 2.0, "rsi": 30.0, "patterns": [{"pattern": "hammer"}]},
        )
        smc = SMCEngine().score(snap)
        assert any("hammer" in e for e in smc.evidence)

    def test_regime_engine_reads_current_price_and_crisis_missing_ema200(self):
        reg = RegimeEngine()
        detected = reg.detect_regime({
            "current_price": 25000.0, "ema50": 24000.0, "ema200": 22000.0, "rsi": 68.0, "adx": 32.0
        })
        assert detected == MarketRegime.BULL_TREND

        # CRISIS with missing ema200 should NOT penalize -2.0
        crisis_missing = reg.score({"current_price": 100.0}, market_regime=MarketRegime.CRISIS)
        assert crisis_missing.score == 5.0


# ─── 3. Fundamental, Risk & Institutional Fixes ──────────────────────────────


class TestFundamentalRiskInstitutionalFixes:
    def test_fundamental_all_none_returns_unavailable(self):
        snap = StockSnapshot(symbol="EMPTY.NS", price=100.0, prev_close=100.0, change_pct=0.0)
        res = FundamentalEngine().score(snap)
        assert res.data_quality == DataQuality.UNAVAILABLE
        assert res.score == 0.0
        assert res.confidence == 0.0

    def test_debt_equity_percentage_normalized_across_engines(self):
        snap = StockSnapshot(
            symbol="LOWDEBT.NS", price=100.0, prev_close=99.0, change_pct=1.0,
            eps=10.0, roe=0.20, debt_equity=25.0,  # 25% = 0.25x
        )
        fe = FundamentalEngine().score(snap)
        assert any("Very low Debt/Equity: 0.25" in e for e in fe.evidence)

        re_score = RiskEngine().score(snap)
        assert any("Conservative leverage: D/E 0.25" in e for e in re_score.evidence)

        inst = InstitutionalEngine().score(snap)
        assert inst.score > 5.0

    def test_negative_pct_roe_not_multiplied_by_100(self):
        snap = StockSnapshot(symbol="NEG.NS", price=100.0, prev_close=100.0, change_pct=0.0, roe=-15.0)
        fe = FundamentalEngine().score(snap)
        assert any("-15.0%" in e for e in fe.evidence)
        assert not any("-1500.0%" in e for e in fe.evidence)

    def test_risk_engine_uses_volume_sma20_fallback(self):
        snap = StockSnapshot(
            symbol="LIQ.NS", price=100.0, prev_close=100.0, change_pct=0.0,
            indicators={"volume_sma20": 6_000_000},
        )
        res = RiskEngine().score(snap)
        assert any("High liquidity" in e for e in res.evidence)


# ─── 4. FnO, Backtest, Momentum & Forecast Fixes ────────────────────────────


class TestQuantitativeEngineBugfixes:
    def test_fno_supports_datafetcher_schema_and_max_pain_sign(self):
        engine = FnOEngine()
        snap_above = StockSnapshot(
            symbol="HDFCBANK.NS", price=1650.0, prev_close=1640.0, change_pct=0.6,
            options_data={"chain": {}, "oi_summary": {"pcr": 1.2, "max_pain": 1500.0}},
        )
        snap_below = StockSnapshot(
            symbol="HDFCBANK.NS", price=1350.0, prev_close=1340.0, change_pct=0.7,
            options_data={"chain": {}, "oi_summary": {"pcr": 1.2, "max_pain": 1500.0}},
        )
        res_above = engine.score(snap_above, fno_eligible=True)
        res_below = engine.score(snap_below, fno_eligible=True)
        assert res_above.data_quality != DataQuality.UNAVAILABLE
        # Below max pain (gravitate up) must score strictly higher than above max pain (pullback)
        assert res_below.score > res_above.score

    def test_backtest_sharpe_not_cancelled(self):
        snap = StockSnapshot(
            symbol="BULL.NS", price=100.0, prev_close=98.0, change_pct=2.0,
            high_52w=105.0, low_52w=70.0,
            indicators={
                "ema20": 95.0, "ema50": 90.0, "ema200": 80.0,
                "rsi": 65.0, "atr": 2.0, "adx": 35.0,
                "macd_histogram": 1.5, "supertrend_direction": 1,
            },
        )
        bt = BacktestEngine().backtest_from_snapshot(snap)
        assert bt is not None
        assert bt.sharpe_ratio > 1.5

    def test_momentum_volume_surge_down_day_flagged_as_distribution(self):
        snap = StockSnapshot(
            symbol="DIST.NS", price=100.0, prev_close=105.0, change_pct=-4.8,
            indicators={"volume_ratio": 3.5},
        )
        res = MomentumEngine().score(snap)
        assert res.score == 0.0
        assert any("distribution" in e.lower() for e in res.evidence)

    def test_forecast_no_target_inversion_on_breakout(self):
        snap = StockSnapshot(
            symbol="BO.NS", price=120.0, prev_close=115.0, change_pct=4.3,
            high_52w=100.0, low_52w=60.0,
            indicators={"ema20": 110.0, "ema50": 100.0, "ema200": 90.0, "atr": 3.0, "rsi": 65.0},
        )
        scenarios = ForecastEngine().forecast(snap)
        by_name = {s.scenario: s for s in scenarios}
        assert by_name["bull"].target_price > snap.price
        assert by_name["bull"].upside_pct > 0
        assert by_name["bear"].target_price < snap.price
        assert by_name["bear"].upside_pct < 0
        assert by_name["bull"].target_price >= by_name["base"].target_price >= by_name["bear"].target_price


# ─── 5. Agent Intent, Technical Guard & Simplified Report ───────────────────


class TestAgentFixesAndSimpleTemplate:
    def test_us_finance_does_not_drop_nyse_stocks(self):
        agent = ScreenerAgent()
        req = agent.detect_intent("top us finance stocks")
        assert req.sector == "us_finance"
        assert req.exchange is None
        univ = UniverseManager.get_universe(sector=req.sector, exchange=req.exchange)
        assert "JPM" in univ  # NYSE stock preserved
        assert "PYPL" in univ  # NASDAQ stock preserved
        assert len(univ) == len(UniverseManager.US_FINANCE)

    def test_compute_technical_score_no_keyerror_without_rsi(self):
        agent = ScreenerAgent()
        res = agent._compute_technical_score({"ema50": 100.0, "ema200": 90.0, "current_price": 110.0})
        assert res.score > 5.0
        assert any("Price > EMA50 > EMA200" in e for e in res.evidence)

    def test_simplified_report_concise_and_no_fabricated_metrics(self):
        agent = ScreenerAgent()
        sb = ScoreBreakdown(score=7.5, weight=0.15, confidence=0.8, data_quality=DataQuality.FULL, evidence=["Strong earnings"])
        res_item = ScreenResult(
            rank=1, symbol="AAPL", name="Apple Inc.", sector="us_tech", exchange="NASDAQ",
            price=220.5, currency="$", change_pct=1.25,
            strategy_score=sb, fundamental_score=sb, technical_score=sb, momentum_score=sb,
            valuation_score=sb, risk_score=sb, institutional_score=sb, regime_score=sb,
            forecast_score=sb, data_quality_score=sb,
            composite_score=7.5, signal=SignalType.BUY, conviction=ConvictionLevel.MEDIUM,
            forecast=None, backtest=None, key_catalysts=["Strong services growth"],
        )
        resp = ScreenResponse(
            request=ScreenRequest(sector="us_tech"),
            universe_label="US Technology",
            total_universe_size=30,
            total_screened=30,
            total_passed=1,
            results=[res_item],
        )
        report = agent.generate_authoritative_report(resp)
        assert "| Stock | Price | Key Highlight |" in report
        assert "Apple Inc." in report
        assert "$220.50" in report
        assert "Strong services growth" in report
        # No fabricated fallbacks or bloated institutional boilerplate
        assert "62.5%" not in report
        assert "1.38" not in report
        assert "Q3 FY25" not in report
        assert "Master Field-Level Provenance" not in report
        assert len(report.splitlines()) <= 15

    def test_sector_report_uses_dollar_for_us_exchange(self):
        agent = ScreenerAgent()
        metric = SectorMetric(
            sector_key="us_tech", display_name="US Technology", index_name="XLK",
            index_symbol="XLK", current_level=230.0, change_1d_pct=1.1, change_1m_pct=4.5,
            change_3m_pct=10.2, rsi=61.0, trend="BULLISH", breadth_pct=80.0,
            top_drivers=[{"symbol": "NVDA", "name": "NVIDIA Corporation", "price": 135.5, "change_1d": 2.4}],
            composite_score=8.1, conviction="HIGH", signal="OVERWEIGHT", catalyst="AI capex",
        )
        resp = SectorScreenResponse(exchange="US", as_of="2026-01-01", timeframe="1mo", results=[metric], total_sectors=3)
        report = agent.generate_authoritative_sector_report(resp)
        assert "$135.50" in report
        assert "₹135.50" not in report
