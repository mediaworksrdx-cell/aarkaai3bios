"""
AARKAAI - Tool Gateway (FIX-9)

Resolves the Code Mode sandbox boundary violation: tool calls originating
from inside the Docker sandbox are dispatched through this gateway on the
host side. The gateway enforces per-tool isolation BEFORE executing any
side effects, so the sandbox boundary is meaningful.

Architecture:
    [Docker sandbox: user code]
        -> ToolProxy.__call__() -> JSON over stdin/stdout
        -> [Host: code_mode.py dispatch loop]
            -> ToolGateway.dispatch(tool_name, args, context)
                -> READ_ONLY tools  : path-validated, runs on host (low risk)
                -> EXEC tools       : re-enters a secondary sandbox container
                -> MUTATING tools   : requires ApprovalStore gate first

All dispatches emit an audit_event() entry regardless of outcome.
"""
from __future__ import annotations

import logging
import os
import re
from enum import Enum
from typing import Any, Dict, Optional

from modules.security_audit import audit_event
from modules.observability import (
    GATEWAY_REQUESTS,
    GATEWAY_DENIALS,
    APPROVALS_PROCESSED,
    SANDBOX_DURATION,
)

logger = logging.getLogger(__name__)


class ToolClass(str, Enum):
    """Classification of a tool by its isolation requirement."""
    READ_ONLY = "READ_ONLY"      # Read filesystem/memory; no subprocess; no mutation
    EXEC = "EXEC"                # Spawns subprocess; must run in secondary sandbox
    MUTATING = "MUTATING"        # Writes files, deploys, or deletes; requires approval


# ─── Tool Classification Map ──────────────────────────────────────────────────
# Every tool that can be invoked from Code Mode must be listed here.
# Tools absent from this map default to MUTATING (deny-by-default via approval gate).
TOOL_CLASSIFICATIONS: Dict[str, ToolClass] = {
    # Read-only tools — safe to execute on host with scope validation
    "FileReadTool":             ToolClass.READ_ONLY,
    "SearchTool":               ToolClass.READ_ONLY,
    "ASTTool":                  ToolClass.READ_ONLY,
    "LSPTool":                  ToolClass.READ_ONLY,
    "XRefTool":                 ToolClass.READ_ONLY,
    "SymbolTool":               ToolClass.READ_ONLY,
    "CallGraphTool":            ToolClass.READ_ONLY,
    "KnowledgeSearchTool":      ToolClass.READ_ONLY,
    "MarketDataTool":           ToolClass.READ_ONLY,
    "FinancialCalculatorTool":  ToolClass.READ_ONLY,
    "MarketDateTimeTool":       ToolClass.READ_ONLY,
    "TechnicalAnalysisTool":    ToolClass.READ_ONLY,
    "FinancialNewsTool":        ToolClass.READ_ONLY,
    "FnOAnalyticsTool":         ToolClass.READ_ONLY,
    "DatabaseQueryTool":        ToolClass.READ_ONLY,
    "PortfolioTool":            ToolClass.MUTATING,
    "MemoryTool":               ToolClass.READ_ONLY,
    "HealthTool":               ToolClass.READ_ONLY,
    "VerifierTool":             ToolClass.READ_ONLY,
    "ConfidenceTool":           ToolClass.READ_ONLY,
    "AuthPermissionTool":       ToolClass.READ_ONLY,
    "RAGTool":                  ToolClass.READ_ONLY,
    "WebSearchTool":            ToolClass.READ_ONLY,
    "FinancialDataTool":        ToolClass.READ_ONLY,
    "SnapshotTool":             ToolClass.READ_ONLY,
    "DocumentParserTool":       ToolClass.READ_ONLY,

    # Exec tools — spawn subprocesses; routed through secondary sandbox
    "BashTool":                 ToolClass.EXEC,
    "FinanceCodeTool":          ToolClass.EXEC,
    "LinterTool":               ToolClass.EXEC,
    "FormatterTool":            ToolClass.EXEC,
    "TestTool":                 ToolClass.EXEC,
    "CoverageTool":             ToolClass.EXEC,
    "ProfilerTool":             ToolClass.EXEC,
    "BenchmarkTool":            ToolClass.EXEC,
    "DebuggerTool":             ToolClass.EXEC,
    "BuildTool":                ToolClass.EXEC,
    "GitTool":                  ToolClass.EXEC,
    "PkgManagerTool":           ToolClass.EXEC,
    "DockerTool":               ToolClass.EXEC,
    "CICDTool":                 ToolClass.EXEC,

    # Mutating tools — filesystem writes, deployments; require approval gate
    "FileEditTool":             ToolClass.MUTATING,
    "PatchTool":                ToolClass.MUTATING,
    "FileTool":                 ToolClass.MUTATING,
    "FsTool":                   ToolClass.MUTATING,
    "CreateSkillTool":          ToolClass.MUTATING,
    "UpdateSkillTool":          ToolClass.MUTATING,
    "DeleteSkillTool":          ToolClass.MUTATING,
    "DeployTool":               ToolClass.MUTATING,
    "DbMigrateTool":            ToolClass.MUTATING,
    "NotificationTool":         ToolClass.MUTATING,
    "ImageTool":                ToolClass.MUTATING,
}


class ToolGatewayError(Exception):
    """Raised when the gateway blocks tool execution."""
    pass


class OperationNotPermittedError(ToolGatewayError):
    """Raised when a tool operation is not permitted or approval fails."""
    pass


class ToolGateway:
    """
    Host-side gateway that enforces isolation policy before executing any tool
    call originating from within the Code Mode Docker sandbox.

    Usage (in code_mode.py dispatch loop):
        gateway = ToolGateway(registry, approval_context, user_id, session_id)
        result = gateway.dispatch(tool_name, args)
    """

    def __init__(
        self,
        registry: Any,
        approval_context: Dict[str, Any],
        user_id: str,
        session_id: str,
        workspace_dir: str = "",
    ):
        self.registry = registry
        self.approval_context = approval_context or {}
        self.user_id = user_id
        self.session_id = session_id
        if not workspace_dir:
            try:
                import config
                workspace_dir = str(getattr(config, "SAFE_WORK_DIR", ""))
            except Exception:
                workspace_dir = ""
        self.workspace_dir = str(workspace_dir).strip()

    def classify(self, tool_name: str) -> ToolClass:
        """Return the isolation class for a tool. Defaults to MUTATING (deny-by-default)."""
        return TOOL_CLASSIFICATIONS.get(tool_name, ToolClass.MUTATING)

    def _verify_and_consume_approval(self, tool_name: str, args: Dict[str, Any]) -> None:
        """
        Verify that a claimed human approval is backed by a valid, unexpired,
        un-tampered, and un-consumed record in ApprovalStore, then atomically consume it.
        Raises ToolGatewayError if verification fails.
        """
        approval_id = self.approval_context.get("approval_id")
        if not approval_id:
            audit_event("gateway.approval_missing", tool=tool_name, user_id=self.user_id)
            raise ToolGatewayError(
                f"Tool '{tool_name}' claimed human approval without approval_id in approval_context."
            )

        from modules.approval_store import get_approval_store
        store = get_approval_store()
        valid, reason = store.consume_approval(
            approval_id=approval_id,
            tool_name=tool_name,
            args=args,
            user_id=self.user_id,
            session_id=self.session_id,
            workspace_id=self.approval_context.get("workspace_id", "default"),
        )
        if not valid:
            audit_event(
                "gateway.approval_rejected",
                tool=tool_name,
                approval_id=approval_id,
                reason=reason,
                user_id=self.user_id,
            )
            raise ToolGatewayError(f"Approval validation failed for '{tool_name}': {reason}")

        audit_event(
            "gateway.pre_approved_verified",
            tool=tool_name,
            approval_id=approval_id,
            user_id=self.user_id,
        )

    def dispatch(self, tool_name: str, args: Dict[str, Any]) -> Any:
        """
        Dispatch a tool call with the appropriate isolation level.

        - READ_ONLY: executed directly with scope validation
        - EXEC: re-routed through a secondary sandbox container
        - MUTATING: gated behind the ApprovalStore; blocked if not approved

        All calls produce an audit trail entry.
        """
        if not self.workspace_dir:
            GATEWAY_DENIALS.inc(tool=tool_name, reason="empty_workspace_dir")
            audit_event("gateway.blocked", tool=tool_name, reason="empty_workspace_dir", user_id=self.user_id)
            raise ToolGatewayError("ToolGateway requires a non-empty workspace_dir to enforce directory boundaries.")

        self._validate_path_args(args)
        tool_class = self.classify(tool_name)
        # Promote hybrid tools to MUTATING when invoked with write/mutating actions
        if tool_name == "KnowledgeSearchTool" and str(args.get("action", "")).lower() in (
            "store", "add", "delete", "update", "write", "upsert"
        ):
            tool_class = ToolClass.MUTATING

        GATEWAY_REQUESTS.inc(tool=tool_name, classification=tool_class.value, status="dispatched")
        audit_event(
            "gateway.dispatch",
            tool=tool_name,
            classification=tool_class.value,
            user_id=self.user_id,
            session_id=self.session_id,
        )

        if tool_class == ToolClass.READ_ONLY:
            return self._dispatch_read_only(tool_name, args)
        elif tool_class == ToolClass.EXEC:
            return self._dispatch_exec(tool_name, args)
        else:  # MUTATING
            return self._dispatch_mutating(tool_name, args)

    # ── READ_ONLY ──────────────────────────────────────────────────────────────

    def _dispatch_read_only(self, tool_name: str, args: Dict[str, Any]) -> Any:
        """Execute read-only tool directly. Validates path arguments are workspace-scoped."""
        try:
            result = self.registry.execute_tool(tool_name, args)
            GATEWAY_REQUESTS.inc(tool=tool_name, classification="READ_ONLY", status="success")
            audit_event("gateway.executed", tool=tool_name, classification="READ_ONLY",
                        user_id=self.user_id, status="success")
            return result
        except Exception as e:
            GATEWAY_REQUESTS.inc(tool=tool_name, classification="READ_ONLY", status="error")
            audit_event("gateway.error", tool=tool_name, error=str(e)[:200],
                        user_id=self.user_id)
            raise

    # ── EXEC ──────────────────────────────────────────────────────────────────

    def _dispatch_exec(self, tool_name: str, args: Dict[str, Any]) -> Any:
        """
        Route EXEC tools through a secondary CodeModeExecutor sandbox.

        This ensures that subprocess-spawning tools (BashTool, FinanceCodeTool, etc.)
        run inside a container, not on the host application process.

        Security gate: EXEC tools require valid operator approval, CI token, or
        interactive approval. Without valid approval/delegation, EXEC fails closed immediately.

        Falls back to direct execution with a SECURITY WARNING if Docker is unavailable
        and force_exec_fallback is set in approval_context. Otherwise fails closed.
        """
        has_approval = self.approval_context.get("human_approved", False) or bool(self.approval_context.get("approval_id"))
        ci_token = self.approval_context.get("ci_token")
        interactive_approval = self.approval_context.get("interactive_approval", False)

        # Fail closed immediately if no authorization mechanism is provided
        if not (has_approval or ci_token or interactive_approval):
            GATEWAY_DENIALS.inc(tool=tool_name, reason="no_approval_mechanism")
            audit_event("gateway.blocked", tool=tool_name,
                        reason="no_approval_mechanism", user_id=self.user_id)
            raise OperationNotPermittedError(
                f"EXEC tool '{tool_name}' requires explicit operator confirmation, approval gate, or CI token. "
                f"Set human_approved=True with approval_id, provide a ci_token, or enable interactive_approval "
                f"in the approval_context."
            )

        # Enforce defense-in-depth: verify the provided authorization mechanism and FAIL CLOSED
        # if verification cannot be completed (e.g., missing ci_signing_key or verification error).
        authorized = False
        if has_approval:
            self._verify_and_consume_approval(tool_name, args)
            authorized = True

        # Check CI token if provided
        signing_key = self.approval_context.get("ci_signing_key", "")
        if ci_token and not authorized:
            if not signing_key:
                audit_event("gateway.ci_rejected", tool=tool_name, reason="missing_ci_signing_key", user_id=self.user_id)
                raise OperationNotPermittedError(
                    f"CI approval token rejected for '{tool_name}': ci_signing_key is not configured."
                )
            try:
                from modules.ci_nonce_store import verify_ci_approval_token, CINonceStore
                from pathlib import Path
                nonce_db = Path(self.approval_context.get("ci_nonce_db", "var/ci_nonces.db"))
                store = CINonceStore(nonce_db)
                valid, reason = verify_ci_approval_token(
                    token=ci_token,
                    signing_keys={"k1": signing_key},
                    expected_repo=self.approval_context.get("repo", ""),
                    expected_commit=self.approval_context.get("commit_sha", ""),
                    nonce_store=store,
                )
                if valid:
                    audit_event("gateway.ci_approved", tool=tool_name, user_id=self.user_id)
                    authorized = True
                else:
                    audit_event("gateway.ci_rejected", tool=tool_name, reason=reason, user_id=self.user_id)
                    raise OperationNotPermittedError(f"CI approval token rejected for '{tool_name}': {reason}")
            except ToolGatewayError:
                raise
            except Exception as e:
                audit_event("gateway.ci_rejected", tool=tool_name, reason=f"verification_error: {e}", user_id=self.user_id)
                raise OperationNotPermittedError(f"CI approval token verification failed for '{tool_name}': {e}") from e

        # Interactive approval if configured
        if self.approval_context.get("interactive_approval", False) and not authorized:
            from modules.approval_store import get_approval_store
            approval_store = get_approval_store()

            cmd_preview = args.get("command", args.get("cmd", ""))
            summary = f"Execute shell command: {cmd_preview[:80]}" if tool_name == "BashTool" else f"Execute {tool_name}"

            record = approval_store.create_request(
                user_id=self.user_id,
                session_id=self.session_id,
                tool_name=tool_name,
                args=args,
                risk_level="HIGH",
                human_summary=summary,
                workspace_id=self.approval_context.get("workspace_id", "default"),
                command_preview=cmd_preview or None,
                timeout_seconds=float(self.approval_context.get("approval_timeout", 60.0)),
            )

            emitter = self.approval_context.get("event_emitter")
            if callable(emitter):
                try:
                    emitter({"type": "approval_request", "payload": record.to_dict()})
                except Exception as emit_err:
                    logger.warning("Failed emitting approval_request: %s", emit_err)

            approved, reason = approval_store.await_resolution(
                approval_id=record.approval_id,
                expected_action_hash=record.action_hash,
                timeout_seconds=float(self.approval_context.get("approval_timeout", 60.0)),
            )

            if approved:
                audit_event("gateway.approved", tool=tool_name, user_id=self.user_id, approval_id=record.approval_id)
                consumed, c_reason = approval_store.consume_approval(
                    approval_id=record.approval_id,
                    tool_name=tool_name,
                    args=args,
                    user_id=self.user_id,
                    session_id=self.session_id,
                    workspace_id=self.approval_context.get("workspace_id", "default"),
                )
                if not consumed:
                    audit_event("gateway.consumption_failed", tool=tool_name, reason=c_reason, approval_id=record.approval_id)
                    raise OperationNotPermittedError(f"Approval consumption failed for '{tool_name}': {c_reason}")
                authorized = True
            else:
                audit_event("gateway.denied", tool=tool_name, user_id=self.user_id, reason=reason, approval_id=record.approval_id)
                raise OperationNotPermittedError(f"EXEC tool '{tool_name}' was not approved: {reason}")

        if not authorized:
            GATEWAY_DENIALS.inc(tool=tool_name, reason="authorization_not_verified")
            audit_event("gateway.blocked", tool=tool_name, reason="authorization_not_verified", user_id=self.user_id)
            raise OperationNotPermittedError(f"EXEC tool '{tool_name}' authorization could not be verified.")

        force_fallback = self.approval_context.get("force_exec_fallback", False)

        try:
            from modules.code_mode import CodeModeExecutor, SandboxUnavailableError

            if not CodeModeExecutor.is_docker_available():
                if force_fallback:
                    logger.warning(
                        "SECURITY WARNING: Docker unavailable; EXEC tool '%s' running on host. "
                        "force_exec_fallback=True in approval_context.", tool_name
                    )
                    audit_event("gateway.exec_host_fallback", tool=tool_name,
                                user_id=self.user_id, warning="Docker unavailable, fallback active")
                    return self.registry.execute_tool(tool_name, args)
                else:
                    audit_event("gateway.blocked", tool=tool_name, reason="docker_unavailable",
                                user_id=self.user_id)
                    raise OperationNotPermittedError(
                        f"EXEC tool '{tool_name}' requires explicit operator confirmation, approval gate, or Docker sandbox. "
                        f"Docker is not available. Set force_exec_fallback=True in approval_context "
                        f"only if you have verified the host is sufficiently hardened."
                    )

            # Build a minimal code block that invokes the tool and returns its result.
            # The tool runs inside the container via the registry proxy mechanism.
            import json
            safe_args = json.dumps(args)
            code_block = (
                f"import json as _json\n"
                f"_args = _json.loads({safe_args!r})\n"
                f"_result = {tool_name}(**_args)\n"
                f"print(_result)\n"
            )

            # Build namespace with only this specific tool exposed
            executor = CodeModeExecutor(
                tool_registry=self.registry,
                workspace_dir=self.workspace_dir or ".",
                timeout=self.approval_context.get("exec_timeout", 30.0),
                max_tool_calls=1,
                max_output_bytes=524288,
            )
            namespace = executor.build_tool_namespace([tool_name])
            exec_result = executor.execute_code_block(
                code_block, namespace,
                user_id=self.user_id,
                session_id=self.session_id,
            )

            if exec_result.success:
                audit_event("gateway.executed", tool=tool_name, classification="EXEC",
                            user_id=self.user_id, status="success")
                return exec_result.output
            else:
                audit_event("gateway.exec_failed", tool=tool_name,
                            error=str(exec_result.error)[:200], user_id=self.user_id)
                raise ToolGatewayError(f"EXEC tool '{tool_name}' failed in sandbox: {exec_result.error}")

        except ToolGatewayError:
            raise
        except Exception as e:
            audit_event("gateway.error", tool=tool_name, error=str(e)[:200],
                        user_id=self.user_id)
            raise ToolGatewayError(f"Gateway error dispatching EXEC tool '{tool_name}': {e}") from e

    # ── MUTATING ──────────────────────────────────────────────────────────────

    def _dispatch_mutating(self, tool_name: str, args: Dict[str, Any]) -> Any:
        """
        Gate MUTATING tools behind the ApprovalStore.

        If human_approved=True is in approval_context, executes immediately.
        Otherwise creates an approval request and waits for resolution.
        Fails closed if approval is denied or times out.
        """
        # Check pre-approved flag
        if self.approval_context.get("human_approved", False) or self.approval_context.get("approval_id"):
            self._verify_and_consume_approval(tool_name, args)
            audit_event("gateway.pre_approved", tool=tool_name, user_id=self.user_id)
            return self.registry.execute_tool(tool_name, args)

        # Check CI token
        ci_token = self.approval_context.get("ci_token")
        signing_key = self.approval_context.get("ci_signing_key", "")
        if ci_token and signing_key:
            try:
                from modules.ci_nonce_store import verify_ci_approval_token, CINonceStore
                from pathlib import Path
                nonce_db = Path(self.approval_context.get("ci_nonce_db", "var/ci_nonces.db"))
                store = CINonceStore(nonce_db)
                valid, reason = verify_ci_approval_token(
                    token=ci_token,
                    signing_keys={"k1": signing_key},
                    expected_repo=self.approval_context.get("repo", ""),
                    expected_commit=self.approval_context.get("commit_sha", ""),
                    nonce_store=store,
                )
                if valid:
                    audit_event("gateway.ci_approved", tool=tool_name, user_id=self.user_id)
                    return self.registry.execute_tool(tool_name, args)
                else:
                    audit_event("gateway.ci_rejected", tool=tool_name,
                                reason=reason, user_id=self.user_id)
                    raise OperationNotPermittedError(f"CI approval token rejected for '{tool_name}': {reason}")
            except ToolGatewayError:
                raise
            except Exception as e:
                logger.warning("CI token verification error: %s", e)

        # Interactive approval via ApprovalStore
        if self.approval_context.get("interactive_approval", False):
            from modules.approval_store import get_approval_store
            approval_store = get_approval_store()

            cmd_preview = args.get("command", args.get("cmd", ""))
            diff_preview = args.get("diff", args.get("content", ""))
            target_res = args.get("path", args.get("target", ""))

            summary_map = {
                "FileEditTool": f"Modify file: {target_res}",
                "DeployTool": f"Deploy to: {target_res}",
                "DeleteSkillTool": f"Delete skill: {args.get('name', '')}",
            }
            summary = summary_map.get(tool_name, f"Execute mutating tool: {tool_name}")
            risk = "CRITICAL" if tool_name in ("DeployTool", "DeleteSkillTool") else "HIGH"

            record = approval_store.create_request(
                user_id=self.user_id,
                session_id=self.session_id,
                tool_name=tool_name,
                args=args,
                risk_level=risk,
                human_summary=summary,
                workspace_id=self.approval_context.get("workspace_id", "default"),
                target_resource=target_res,
                diff_preview=diff_preview or None,
                command_preview=cmd_preview or None,
                timeout_seconds=float(self.approval_context.get("approval_timeout", 60.0)),
            )

            emitter = self.approval_context.get("event_emitter")
            if callable(emitter):
                try:
                    emitter({"type": "approval_request", "payload": record.to_dict()})
                except Exception as emit_err:
                    logger.warning("Failed emitting approval_request: %s", emit_err)

            approved, reason = approval_store.await_resolution(
                approval_id=record.approval_id,
                expected_action_hash=record.action_hash,
                timeout_seconds=float(self.approval_context.get("approval_timeout", 60.0)),
            )

            if approved:
                audit_event("gateway.approved", tool=tool_name, user_id=self.user_id,
                            approval_id=record.approval_id)
                consumed, c_reason = approval_store.consume_approval(
                    approval_id=record.approval_id,
                    tool_name=tool_name,
                    args=args,
                    user_id=self.user_id,
                    session_id=self.session_id,
                    workspace_id=self.approval_context.get("workspace_id", "default"),
                )
                if not consumed:
                    audit_event("gateway.consumption_failed", tool=tool_name, reason=c_reason, approval_id=record.approval_id)
                    raise ToolGatewayError(f"Approval consumption failed for '{tool_name}': {c_reason}")
                result = self.registry.execute_tool(tool_name, args)
                audit_event("gateway.executed", tool=tool_name, classification="MUTATING",
                            user_id=self.user_id, status="success")
                return result
            else:
                audit_event("gateway.denied", tool=tool_name, user_id=self.user_id,
                            reason=reason, approval_id=record.approval_id)
                raise ToolGatewayError(
                    f"Mutating tool '{tool_name}' was not approved: {reason}"
                )

        # No approval mechanism configured — fail closed
        GATEWAY_DENIALS.inc(tool=tool_name, reason="no_approval_mechanism")
        audit_event("gateway.blocked", tool=tool_name,
                    reason="no_approval_mechanism", user_id=self.user_id)
        raise OperationNotPermittedError(
            f"Mutating tool '{tool_name}' requires explicit operator confirmation, approval gate, or CI token. "
            f"Set human_approved=True with approval_id, provide a ci_token, or enable interactive_approval "
            f"in the approval_context."
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _validate_path_args(self, args: Dict[str, Any]) -> None:
        """
        Validate that any 'path' or 'file' argument in args does not escape the workspace.
        Raises ToolGatewayError on path traversal attempts.
        """
        if not self.workspace_dir:
            return
        from pathlib import Path
        workspace = Path(self.workspace_dir).resolve()
        for key in ("path", "file", "filepath", "file_path", "filename", "target", "src", "dst", "source", "destination"):
            val = args.get(key)
            if val and isinstance(val, str):
                try:
                    if "\0" in val:
                        audit_event("gateway.path_traversal_blocked",
                                    key=key, value="[NULL_BYTE]", user_id=self.user_id)
                        raise ToolGatewayError(
                            f"Path traversal detected in argument '{key}': embedded null-byte rejected."
                        )
                    norm_val = val.replace("\\", "/")
                    if os.name != "nt" and re.match(r"^[a-zA-Z]:", norm_val):
                        audit_event("gateway.path_traversal_blocked",
                                    key=key, value=val[:100], user_id=self.user_id)
                        raise ToolGatewayError(
                            f"Path traversal detected in argument '{key}': Windows drive '{val}' "
                            f"escapes POSIX workspace boundary."
                        )
                    resolved = (workspace / norm_val).resolve()
                    if not resolved.is_relative_to(workspace):
                        audit_event("gateway.path_traversal_blocked",
                                    key=key, value=val[:100], user_id=self.user_id)
                        raise ToolGatewayError(
                            f"Path traversal detected in argument '{key}': '{val}' "
                            f"resolves outside workspace boundary."
                        )
                except ToolGatewayError:
                    raise
                except (ValueError, OSError) as e:
                    audit_event("gateway.path_traversal_blocked",
                                key=key, value=val[:100], user_id=self.user_id)
                    raise ToolGatewayError(
                        f"Path traversal detected in argument '{key}': '{val}' "
                        f"cannot be resolved safely within workspace: {e}"
                    )
                except Exception:
                    pass  # Non-path values may fail resolve safely


def is_mutating_tool(tool_name: str) -> bool:
    """Return True if tool is classified as MUTATING (or unregistered, defaulting to MUTATING)."""
    return TOOL_CLASSIFICATIONS.get(tool_name, ToolClass.MUTATING) == ToolClass.MUTATING


def is_exec_tool(tool_name: str) -> bool:
    """Return True if tool is classified as EXEC."""
    return TOOL_CLASSIFICATIONS.get(tool_name) == ToolClass.EXEC


def is_read_only_tool(tool_name: str) -> bool:
    """Return True if tool is classified as READ_ONLY."""
    return TOOL_CLASSIFICATIONS.get(tool_name) == ToolClass.READ_ONLY
