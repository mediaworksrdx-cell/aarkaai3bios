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


def test_report_examples_do_not_trigger_self_identity_or_design_doc():
    from modules import aarkaa_engine

    # Report Example 1: "What is the function of the liver" must NOT trigger coding template
    p0, t0, _ = aarkaa_engine._build_final_prompt(
        "What is the function of the liver",
        context="",
        intent="health_query",
    )
    assert "principal software engineer" not in p0
    assert t0 <= 800

    # Report Example 2: "Give me a job description for a nurse" ("script" inside "description") must NOT trigger coding
    p0b, t0b, _ = aarkaa_engine._build_final_prompt(
        "Give me a job description for a nurse",
        context="",
        intent="general_query",
    )
    assert "principal software engineer" not in p0b
    assert t0b <= 800

    # Report Example 3: "What are Python built-in functions" must NOT return AARKAA's feature list (in either prompt or primary_check)
    assert aarkaa_engine._is_self_identity_query("What are Python built-in functions") is False
    p1, t1, _ = aarkaa_engine._build_final_prompt(
        "What are Python built-in functions",
        context="",
        intent="general_query",
    )
    assert "Autonomous Adaptive Reasoning Kernel" not in p1
    assert "Security Features:" not in p1
    assert t1 <= 800

    # Report Example 4: "... what are your thoughts" must NOT return AARKAA's feature list
    assert aarkaa_engine._is_self_identity_query("I am choosing between Python and Rust, what are your thoughts?") is False
    p2, t2, _ = aarkaa_engine._build_final_prompt(
        "I am choosing between Python and Rust, what are your thoughts?",
        context="",
        intent="general_query",
    )
    assert "Autonomous Adaptive Reasoning Kernel" not in p2
    assert "Security Features:" not in p2
    assert t2 <= 800

    # Report Example 5: "architecture" alone must NOT force a long design document
    p3, t3, _ = aarkaa_engine._build_final_prompt(
        "What is the architecture of HTTP?",
        context="HTTP is a client-server protocol.",
        intent="general_query",
    )
    assert "principal systems architect" not in p3
    assert "detailed, technical, and comprehensive manner" not in p3
    assert t3 <= 800

    # Report Example 6: "time", "second", "last" in an unrelated puzzle must NOT select Clock or Race method
    p4, _, _ = aarkaa_engine._build_final_prompt(
        "It is the last time I check the second box of coins",
        context="",
        intent="reasoning_puzzle",
    )
    assert "Clock Angle Puzzles" not in p4.split("To solve this puzzle, follow these instructions strictly:")[-1]
    assert "Race and Positional Puzzles" not in p4.split("To solve this puzzle, follow these instructions strictly:")[-1]


def test_implicit_auto_learn_disabled_by_default(monkeypatch):
    from modules import auto_learn

    monkeypatch.delenv("AARKAAI_IMPLICIT_LEARN_ENABLED", raising=False)
    called = []
    monkeypatch.setattr(auto_learn, "_learn_from_feedback_mongo", lambda uid: False)
    monkeypatch.setattr(auto_learn, "_learn_from_feedback_sqlite", lambda uid: False)
    monkeypatch.setattr(auto_learn, "_learn_implicit", lambda uid: called.append(uid) or True)
    auto_learn.check_and_learn("test_user")
    assert called == []


def test_execute_python_code_blocks_host_execution_and_ast_bypass():
    from pipeline.helpers import _execute_python_code

    # AST bypass attempt must be blocked immediately
    out1 = _execute_python_code("import os\nprint(os.listdir('.'))")
    assert "Error:" in out1

    # Even benign code must refuse direct host execution when container sandbox is absent
    out2 = _execute_python_code("print(1 + 1)")
    assert "missing" not in out2.lower() and "tool_registry" not in out2.lower()
    assert "container sandbox" in out2.lower() or "disabled" in out2.lower() or "[stdout]" in out2


def test_clean_response_and_stream_guard_preserve_valid_sentences():
    from modules import aarkaa_engine

    sentences = [
        "Paracetamol is safe, but note that you must not exceed 4 g a day.",
        "Do not restart the server yet; keep in mind the backup is still running.",
        "Run the job. If it fails, let me know if the log shows E42. The fix is to set TIMEOUT=60 and restart.",
    ]

    for s in sentences:
        # 1. _clean_response must keep the sentence completely intact
        assert aarkaa_engine._clean_response(s) == s

        # 2. _guard_token_stream must stream the sentence completely intact
        chunks = [s[i:i + 7] for i in range(0, len(s), 7)]
        streamed = "".join(aarkaa_engine._guard_token_stream(iter(chunks)))
        assert streamed == s

    # Trailing sign-off on its own final line IS still stripped
    with_signoff = "Here is the result.\n\nPlease let me know if you need anything else!"
    assert aarkaa_engine._clean_response(with_signoff) == "Here is the result."


def test_detailed_request_and_explicit_coding_not_overcapped():
    from modules import aarkaa_engine

    # "explain in detail how vaccines work" must NOT be capped at 600 or 800 tokens
    _, t_vac, _ = aarkaa_engine._build_final_prompt(
        "explain in detail how vaccines work",
        context="",
        intent="general_query",
    )
    assert t_vac > 800

    # "write python code to sort a list" labelled general_query must route to coding & not be capped at 800
    p_sort, t_sort, _ = aarkaa_engine._build_final_prompt(
        "write python code to sort a list",
        context="",
        intent="general_query",
    )
    assert "principal software engineer" in p_sort
    assert t_sort > 800
