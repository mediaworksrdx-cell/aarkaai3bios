"""
Regression tests for:
1. Disabling MockBackend and _stub_response in production
2. Word-boundary fixes in both filters (semantic_filter + agents/router)
3. Shortened coding & screener prompts with zero finance/FIFO accounting leak in coding
"""
from __future__ import annotations

import asyncio
import pytest


def test_semantic_filter_no_substring_false_positives():
    from modules import semantic_filter

    # Example 1: "daily" / "explain" / "warning" / "boston" must NOT trigger ai/war/bos
    s1 = semantic_filter._keyword_scores("explain the daily weather warning in boston")
    assert s1["technology"] == 0.0
    assert s1["history"] == 0.0
    assert s1["finance"] == 0.0

    # Example 2: "version" / "boil" / "general" must NOT trigger rsi/oil/era
    s2 = semantic_filter._keyword_scores("what version of water boils in general?")
    assert s2["finance"] == 0.0
    assert s2["history"] == 0.0

    # Example 3: Real finance & technology keywords MUST still match
    s3 = semantic_filter._keyword_scores("check NVDA stock RSI and MACD support")
    assert s3["finance"] > 0.0
    s4 = semantic_filter._keyword_scores("write python algorithm code for database")
    assert s4["technology"] > 0.0


def test_agent_router_no_substring_false_positives():
    from modules.agents.router import _heuristic_route_query

    # "join", "output", "callback", "street" must NOT trigger trading (oi/put/call) or coding (tree)
    scores = _heuristic_route_query("join the output callback on main street")
    assert scores["trading"] == 0.0
    assert scores["coding"] == 0.0

    # Real coding & trading queries still route cleanly
    assert _heuristic_route_query("write a python function for an avl tree")["coding"] >= 0.65
    assert _heuristic_route_query("check nifty option call put oi and rsi")["trading"] >= 0.85


def test_coding_prompt_has_no_finance_or_fifo_accounting_leak():
    from modules import aarkaa_engine

    prompt = aarkaa_engine._build_final_prompt(
        "Write a Python function to merge two sorted linked lists",
        context="",
        intent="coding_help",
    )[0]
    assert "FIFO ACCOUNTING" not in prompt
    assert "sell_stock" not in prompt
    assert "CAGR" not in prompt
    assert len(prompt) < 1200


def test_production_blocks_mock_backend_and_stub_response(monkeypatch):
    import config
    from modules import aarkaa_engine
    from aarka_infer.runtime.engine import AarkaInferEngine

    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    with pytest.raises(RuntimeError, match="Stub responses are disabled in production"):
        aarkaa_engine._stub_response("hello")

    monkeypatch.setenv("AARKAAI_ENV", "production")
    eng = AarkaInferEngine()
    monkeypatch.setattr(
        eng.model_loader,
        "resolve_model",
        lambda force_backend=None: type("Rep", (), {"backend_type": "mock", "model_path": None})(),
    )
    with pytest.raises(RuntimeError, match="MockBackend is disabled in production"):
        asyncio.run(eng.initialize())
