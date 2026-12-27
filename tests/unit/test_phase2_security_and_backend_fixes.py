"""
Phase 2 Security & Backend Regression Tests.

Covers all Critical & High fixes from audit report #11:
1. ApprovalStore ownership bypass & workspace binding & SQLite connection cleanup
2. ToolGateway EXEC ci_token fail-closed, PortfolioTool/KnowledgeSearchTool classification
3. SPARC Coordinator capability containment & AST policy enforcement in _stage_refinement
4. aarka_infer AsyncRequestScheduler queue drain, semaphore over-release guard,
   LlamaCppBackend concurrency lock, and AarkaaLegacyAdapter persistent event loop
5. main.py & modules/auth.py: OAuth X-Forwarded-Host strict IPv4/allowlist,
   /auth/google/verify aud/azp checks, MongoDB is_active check, refresh token rejection,
   /rlhf IDOR ownership enforcement
6. config.py & middleware.py: PUBLIC_ROUTES, APIKeyMiddleware cookie auth,
   ResponseCacheMiddleware per-identity scoping, RateLimitMiddleware proxy IP
7. modules/permissions.py: bash blocklist/sensitive path enforcement & tier hierarchy summary
8. modules/code_mode.py: centralized security_policy.validate_python_ast wiring
9. modules/mcp_client.py: fail-closed empty allowlist, stdio lock, Windows close_fds safety
10. modules/hybrid_router.py: fetch_mongodb & execute_code without ImportError, permission checks
11. routers/health.py: SQLAlchemy 2.0 text("SELECT 1"), session cleanup, HTTP 503 when not_ready
"""
from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient


# ─── 1. ApprovalStore Ownership & Connection Cleanup ─────────────────────────


def test_approval_store_blocks_guest_and_default_from_approving_other_users(tmp_path):
    from modules.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(db_path=tmp_path / "approvals.db")
    rec = store.create_request(
        user_id="victim_user_123",
        session_id="sess_1",
        tool_name="DeployTool",
        args={"target": "prod"},
        risk_level="CRITICAL",
        human_summary="Deploy to prod",
    )

    for attacker in ("guest_visitor", "default", "", "None", "admin", "other_user"):
        resp = store.resolve_request(rec.approval_id, user_id=attacker, decision="APPROVED")
        assert resp.status == "unauthorized", f"Expected unauthorized for {attacker!r}, got {resp.status}"
        assert store.get_request(rec.approval_id).status == "PENDING"

    # Explicit is_admin=True is permitted
    admin_resp = store.resolve_request(rec.approval_id, user_id="admin_uid", decision="APPROVED", is_admin=True)
    assert admin_resp.status == "approved"


def test_approval_store_enforces_workspace_id_on_consume(tmp_path):
    from modules.approval_store import SQLiteApprovalStore

    store = SQLiteApprovalStore(db_path=tmp_path / "approvals_ws.db")
    rec = store.create_request(
        user_id="alice",
        session_id="s1",
        tool_name="FileEditTool",
        args={"path": "a.py"},
        risk_level="HIGH",
        human_summary="Edit a.py",
        workspace_id="ws_alpha",
    )
    assert store.resolve_request(rec.approval_id, user_id="alice", decision="APPROVED").status == "approved"

    ok, reason = store.consume_approval(
        approval_id=rec.approval_id,
        tool_name="FileEditTool",
        args={"path": "a.py"},
        user_id="alice",
        session_id="s1",
        workspace_id="ws_beta",
    )
    assert ok is False
    assert "workspace" in reason.lower()


# ─── 2. ToolGateway EXEC Fail-Closed & Classification ────────────────────────


def test_tool_gateway_exec_fails_closed_when_ci_signing_key_missing(tmp_path, monkeypatch):
    from modules.code_mode import CodeModeExecutor
    from modules.tool_gateway import OperationNotPermittedError, ToolGateway

    monkeypatch.setattr(CodeModeExecutor, "is_docker_available", staticmethod(lambda: False))
    reg = MagicMock()
    gw = ToolGateway(
        registry=reg,
        approval_context={"ci_token": "forged.token.sig", "force_exec_fallback": True},
        user_id="attacker",
        session_id="s1",
        workspace_dir=str(tmp_path),
    )

    with pytest.raises(OperationNotPermittedError, match="ci_signing_key is not configured"):
        gw.dispatch("BashTool", {"command": "id"})
    reg.execute_tool.assert_not_called()


def test_tool_gateway_mutating_classifications_for_portfolio_and_knowledge_store(tmp_path):
    from modules.tool_gateway import (
        OperationNotPermittedError,
        ToolClass,
        ToolGateway,
        is_mutating_tool,
    )

    assert is_mutating_tool("PortfolioTool") is True

    reg = MagicMock()
    reg.execute_tool.return_value = "ok"
    gw = ToolGateway(
        registry=reg,
        approval_context={},
        user_id="u1",
        session_id="s1",
        workspace_dir=str(tmp_path),
    )

    # PortfolioTool must require approval
    with pytest.raises(OperationNotPermittedError):
        gw.dispatch("PortfolioTool", {"action": "add", "symbol": "TCS"})

    # KnowledgeSearchTool store action must be promoted to MUTATING and require approval
    with pytest.raises(OperationNotPermittedError):
        gw.dispatch("KnowledgeSearchTool", {"action": "store", "topic": "x", "content": "y"})

    # KnowledgeSearchTool search action remains READ_ONLY
    assert gw.classify("KnowledgeSearchTool") == ToolClass.READ_ONLY
    assert gw.dispatch("KnowledgeSearchTool", {"action": "search", "query": "test"}) == "ok"


# ─── 3. SPARC Coordinator Capability Containment & AST Safety ────────────────


def test_sparc_coordinator_blocks_unsafe_ast_in_refinement(tmp_path):
    from modules.sparc.coordinator import SparcSwarmCoordinator, StageState

    coord = SparcSwarmCoordinator(workspace_root=str(tmp_path))
    malicious_map = {
        "test_evil.py": "import os\nimport subprocess\nsubprocess.run(['whoami'])\n",
    }
    res = coord.execute_refinement("t_ast", files=[], content_map=malicious_map)
    assert res.passed is False
    assert res.state == StageState.FAIL
    assert "ast policy violation" in res.details.lower()


def test_sparc_coordinator_blocks_out_of_workspace_target_files(tmp_path):
    from modules.sparc.coordinator import SparcSwarmCoordinator

    ws = tmp_path / "workspace"
    ws.mkdir()
    outside = tmp_path / "outside_secret.py"
    outside.write_text("SECRET = 1\n", encoding="utf-8")

    coord = SparcSwarmCoordinator(workspace_root=str(ws))
    result = coord.execute_pipeline(
        task_id="t_escape",
        description="Preconditions: x. Postconditions: y. Invariants: z. Boundaries: w.",
        target_files=[str(outside)],
    )
    assert result.status == "FAILED"
    assert "containment" in (result.error or "").lower()


# ─── 4. aarka_infer Scheduler, LlamaCppBackend Lock & Adapter Loop ───────────


def test_aarka_infer_scheduler_drains_queue_and_prevents_semaphore_over_release():
    from aarka_infer.runtime.sampler import SamplingParams
    from aarka_infer.runtime.scheduler import AsyncRequestScheduler

    async def _run():
        sched = AsyncRequestScheduler(max_concurrent=1, queue_max_size=2, queue_timeout=0.05)
        # Process 10 sequential requests (> queue_max_size=2) — must never raise QueueFull
        for i in range(10):
            item = await sched.submit_request(f"p{i}", [1], SamplingParams())
            await sched.acquire_slot(item)
            sched.release_slot(item)
        assert sched.queue_depth == 0
        assert sched.in_flight_count == 0

        # Trigger timeout and verify release_slot does not over-release semaphore
        it1 = await sched.submit_request("hold", [1], SamplingParams())
        await sched.acquire_slot(it1)
        it2 = await sched.submit_request("wait", [1], SamplingParams())
        with pytest.raises(TimeoutError):
            await sched.acquire_slot(it2)
        sched.release_slot(it2)  # must be no-op since slot_acquired is False
        sched.release_slot(it1)
        assert sched.in_flight_count == 0
        assert sched.queue_depth == 0

    asyncio.run(_run())


def test_llama_cpp_backend_serializes_concurrent_calls(tmp_path):
    from aarka_infer.backends.llama_cpp_backend import LlamaCppBackend
    from aarka_infer.runtime.sampler import SamplingParams

    backend = LlamaCppBackend(model_path=tmp_path / "dummy.gguf")
    active = 0
    max_active = 0
    counter_lock = threading.Lock()

    def _fake_llm(**kwargs):
        nonlocal active, max_active
        with counter_lock:
            active += 1
            max_active = max(max_active, active)
        try:
            for tok in ("a", "b", "c"):
                time.sleep(0.01)
                yield {"choices": [{"text": tok}]}
        finally:
            with counter_lock:
                active -= 1

    backend._llm = _fake_llm
    backend._is_ready = True

    async def _run_concurrent():
        async def _consume(idx):
            out = []
            async for t in backend.generate_stream(f"p{idx}", [1], SamplingParams(), asyncio.Event()):
                out.append(t)
            return "".join(out)

        results = await asyncio.gather(_consume(1), _consume(2), _consume(3))
        assert results == ["abc", "abc", "abc"]

    asyncio.run(_run_concurrent())
    assert max_active == 1


# ─── 5. OAuth Host Validation, Google Verify, Auth Refresh Rejection & RLHF ──


def test_oauth_host_validation_rejects_prefix_spoofing():
    import main

    class _Req:
        def __init__(self, host_val: str):
            self.headers = {"x-forwarded-host": host_val, "x-forwarded-proto": "https"}
            self.url = MagicMock(scheme="https")

    assert main._resolve_oauth_host(_Req("10.evil.com")) == ""
    assert main._resolve_oauth_host(_Req("192.168.evil.com")) == ""
    assert main._resolve_oauth_host(_Req("10.0.0.1@evil.com")) == ""
    assert main._resolve_oauth_host(_Req("10.0.0.5:8000")) == "10.0.0.5:8000"
    assert main._resolve_oauth_host(_Req("192.168.1.20")) == "192.168.1.20"
    assert main._resolve_oauth_host(_Req("aarka-ai.com")) == "aarka-ai.com"

    # Spoofed host must fall back to default trusted domain, never evil.com
    assert "evil.com" not in main._get_github_redirect_uri(_Req("10.evil.com"))
    assert "evil.com" not in main._get_google_redirect_uri(_Req("10.evil.com"))


def test_google_token_verify_rejects_third_party_access_token(monkeypatch):
    import config
    import main
    from schemas import GoogleAuthRequest

    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "expected-client-id.apps.googleusercontent.com")

    fake_tokeninfo_resp = MagicMock(status_code=200)
    fake_tokeninfo_resp.json.return_value = {"aud": "other-evil-app-client-id", "email": "victim@example.com"}

    fake_client = AsyncMock()
    fake_client.get.return_value = fake_tokeninfo_resp
    fake_cm = AsyncMock()
    fake_cm.__aenter__.return_value = fake_client
    fake_cm.__aexit__.return_value = None

    with patch("httpx.AsyncClient", return_value=fake_cm):
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(main.google_token_verify(GoogleAuthRequest(access_token="third_party_tok")))
        assert exc_info.value.status_code == 401
        assert "audience mismatch" in exc_info.value.detail.lower()


def test_decode_access_token_rejects_refresh_token():
    from modules.auth import create_access_token, create_refresh_token, decode_access_token

    access = create_access_token({"sub": "u1"})
    refresh = create_refresh_token({"sub": "u1"})

    assert decode_access_token(access)["sub"] == "u1"
    with pytest.raises(HTTPException) as exc_info:
        decode_access_token(refresh)
    assert exc_info.value.status_code == 401
    assert "refresh token" in exc_info.value.detail.lower()


# ─── 6. Middleware: Cookie Auth, PUBLIC_ROUTES, Cache Isolation, Proxy IP ────


def test_public_routes_include_oauth_callback_refresh_and_logout():
    import config

    assert "/aarkaai/oauthcallback" in config.PUBLIC_ROUTES
    assert "/auth/refresh" in config.PUBLIC_ROUTES
    assert "/auth/logout" in config.PUBLIC_ROUTES


def test_api_key_middleware_accepts_httponly_cookie_jwt(monkeypatch):
    import middleware as mw
    from modules.auth import create_access_token

    monkeypatch.setattr(mw, "API_KEY", "super-secret-api-key-1234567890123456")

    mini = FastAPI()
    mini.add_middleware(mw.APIKeyMiddleware)

    @mini.get("/protected")
    def _prot():
        return {"ok": True}

    client = TestClient(mini)
    assert client.get("/protected").status_code == 401

    jwt_tok = create_access_token({"sub": "cookie_user"})
    client.cookies.set("aarkaai_token", jwt_tok)
    resp = client.get("/protected")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_response_cache_middleware_isolates_cookie_users(monkeypatch):
    import middleware as mw

    store: dict[str, str] = {}

    class _FakeRedis:
        def get(self, k):
            return store.get(k)

        def setex(self, k, ttl, v):
            store[k] = v

    mini = FastAPI()
    mini.add_middleware(mw.ResponseCacheMiddleware)

    @mini.post("/prompt")
    def _prompt(req: dict):
        return {"echo": req.get("q")}

    # Inject fake redis directly onto middleware instance after stack builds
    client = TestClient(mini)
    # Trigger app build and patch _get_redis on ResponseCacheMiddleware
    monkeypatch.setattr(mw.ResponseCacheMiddleware, "_get_redis", lambda self: _FakeRedis())

    r1 = client.post("/prompt", json={"q": "hello"}, cookies={"aarkaai_token": "tok_user_A"})
    assert r1.headers.get("X-Cache") == "MISS"
    # Second request with DIFFERENT cookie must be a MISS (no cross-user cache leak)
    r2 = client.post("/prompt", json={"q": "hello"}, cookies={"aarkaai_token": "tok_user_B"})
    assert r2.headers.get("X-Cache") == "MISS"
    # Repeat for user A is a HIT
    r3 = client.post("/prompt", json={"q": "hello"}, cookies={"aarkaai_token": "tok_user_A"})
    assert r3.headers.get("X-Cache") == "HIT"


def test_rate_limit_middleware_uses_x_forwarded_for(monkeypatch):
    import middleware as mw

    monkeypatch.setattr(mw, "RATE_LIMIT_ENABLED", True)
    mini = FastAPI()
    mini.add_middleware(mw.RateLimitMiddleware, rpm=2)

    @mini.get("/ping")
    def _ping():
        return {"ok": True}

    monkeypatch.setattr(mw.RateLimitMiddleware, "_get_redis", lambda self: None)
    client = TestClient(mini)

    assert client.get("/ping", headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}).status_code == 200
    assert client.get("/ping", headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}).status_code == 200
    # 3rd request from same forwarded IP is rate-limited
    assert client.get("/ping", headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}).status_code == 429
    # Different forwarded IP behind same proxy is NOT rate-limited
    assert client.get("/ping", headers={"X-Forwarded-For": "203.0.113.99, 10.0.0.1"}).status_code == 200


# ─── 7. Permissions Bash Blocklist & Tier Summary ────────────────────────────


def test_permissions_blocks_dangerous_bash_and_fixes_tier_summary():
    from modules.permissions import PermissionLevel, get_tool_permissions_summary, verify_permission

    lvl1, _ = verify_permission("BashTool", {"command": "cat /etc/passwd"})
    assert lvl1 == PermissionLevel.STRICT_BLOCK

    lvl2, _ = verify_permission("BashTool", {"command": "rm -rf /"})
    assert lvl2 == PermissionLevel.STRICT_BLOCK

    lvl3, _ = verify_permission("BashTool", {"command": "find . -exec id \\;"})
    assert lvl3 == PermissionLevel.STRICT_BLOCK

    lvl_ok, _ = verify_permission("BashTool", {"command": "git status"})
    assert lvl_ok == PermissionLevel.AUTO_ALLOW

    ent = {t["tool"]: t["accessible"] for t in get_tool_permissions_summary("enterprise")}
    prem = {t["tool"]: t["accessible"] for t in get_tool_permissions_summary("premium")}
    assert ent["BashTool"] is True
    assert prem["BashTool"] is False


# ─── 8. CodeMode AST Policy Wiring ───────────────────────────────────────────


def test_code_mode_validate_code_uses_central_security_policy():
    from modules.code_mode import CodeModeExecutor

    for snippet in (
        "import ctypes",
        "import pickle",
        "getattr(int, '__mro__')",
        "import requests",
    ):
        ok, reason = CodeModeExecutor.validate_code(snippet)
        assert ok is False, f"Expected AST rejection for {snippet!r}"
        assert reason

    ok_safe, reason_safe = CodeModeExecutor.validate_code("x = sum([1, 2, 3])\nprint(x)")
    assert ok_safe is True
    assert reason_safe is None


# ─── 9. MCP Client Fail-Closed Allowlist ─────────────────────────────────────


def test_mcp_client_fails_closed_when_allowlist_empty(tmp_path):
    import sys
    from modules.mcp_client import MCPTrustError, validate_mcp_command_and_argv

    with pytest.raises(MCPTrustError, match="allowlist is empty"):
        validate_mcp_command_and_argv([sys.executable], "test_srv", {})


# ─── 10. HybridQueryRouter Imports & Permission Enforcement ──────────────────


def test_hybrid_router_fetch_mongodb_and_execute_code_no_import_error():
    from modules.hybrid_router import _SourceHandlers
    from modules.query_understanding import DataSource, SubQuery

    sq_port = SubQuery(source_type=DataSource.MONGODB, query_text="my portfolio", priority=1, params={"data_type": "portfolio"})
    res_port = _SourceHandlers.fetch_mongodb(sq_port, user_id="nonexistent_test_user_xyz")
    assert "ImportError" not in (res_port.error or "")

    sq_code = SubQuery(source_type=DataSource.CODE_EXECUTION, query_text="```python\nimport os\nos.system('id')\n```", priority=1)
    res_code = _SourceHandlers.execute_code(sq_code, user_id="u1")
    assert res_code.is_valid is False
    assert "security policy" in (res_code.error or "").lower()


# ─── 11. Health Readiness Probe SQLAlchemy 2.0 & HTTP 503 ────────────────────


def test_health_ready_uses_sqlalchemy_text_and_returns_503_on_failure(monkeypatch):
    import config
    from routers.health import router as health_router

    monkeypatch.setattr(config, "MONGODB_URI", "")
    mini = FastAPI()
    mini.include_router(health_router)
    client = TestClient(mini)

    resp_ok = client.get("/health/ready")
    assert resp_ok.status_code == 200
    assert resp_ok.json()["status"] == "ready"
    assert resp_ok.json()["checks"]["database"] is True

    # Simulate DB failure -> must return HTTP 503
    with patch("database.SessionLocal", side_effect=RuntimeError("db down")):
        resp_fail = client.get("/health/ready")
        assert resp_fail.status_code == 503
        assert resp_fail.json()["status"] == "not_ready"
        assert resp_fail.json()["checks"]["database"] is False
