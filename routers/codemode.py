"""
AARKAAI Backend - Code Mode & Approval Router
"""
from __future__ import annotations

import json
import logging
import threading
import pydantic
from fastapi import APIRouter, Depends, HTTPException

import modules.auth

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/codemode", tags=["codemode"])

# Thread-safe in-process cache of user-selected strategy/regime per approval_id
_selected_strategy_lock = threading.Lock()
_selected_strategies: dict[str, str] = {}


def get_selected_strategy(approval_id: str) -> str | None:
    """Retrieve the selected_master_strategy recorded for an approval_id."""
    with _selected_strategy_lock:
        return _selected_strategies.get(approval_id)


def _persist_selected_strategy(store, approval_id: str, selected_strategy: str) -> str | None:
    """Persist selected_master_strategy both in-process and in SQLite args_json before resolution.

    Returns the previous args_json string if SQLite was updated (for rollback on failed auth).
    """
    clean_val = str(selected_strategy).strip()
    if not clean_val:
        return None
    with _selected_strategy_lock:
        _selected_strategies[approval_id] = clean_val
        # Bound cache size
        if len(_selected_strategies) > 1000:
            oldest_key = next(iter(_selected_strategies))
            _selected_strategies.pop(oldest_key, None)

    # Best-effort persistence into SQLiteApprovalStore args_json for multi-worker deployments
    prev_args_json: str | None = None
    get_conn = getattr(store, "_get_connection", None)
    if callable(get_conn):
        conn = None
        try:
            conn = get_conn()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT args_json FROM tool_approvals WHERE approval_id = ? AND status = 'PENDING';",
                (approval_id,),
            )
            row = cursor.fetchone()
            if row:
                prev_args_json = row["args_json"]
                args_dict = json.loads(prev_args_json or "{}")
                if isinstance(args_dict, dict):
                    args_dict["_selected_master_strategy"] = clean_val
                    args_dict["_selected_regime"] = clean_val
                    cursor.execute(
                        "UPDATE tool_approvals SET args_json = ? WHERE approval_id = ? AND status = 'PENDING';",
                        (json.dumps(args_dict, sort_keys=True), approval_id),
                    )
                    conn.commit()
        except Exception as exc:
            logger.warning("Failed persisting selected_master_strategy for %s: %s", approval_id, exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    return prev_args_json


def _rollback_selected_strategy(store, approval_id: str, prev_args_json: str | None) -> None:
    """Clear in-process selection and restore prior SQLite args_json if resolution failed."""
    with _selected_strategy_lock:
        _selected_strategies.pop(approval_id, None)

    if prev_args_json is None:
        return
    get_conn = getattr(store, "_get_connection", None)
    if callable(get_conn):
        conn = None
        try:
            conn = get_conn()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE tool_approvals SET args_json = ? WHERE approval_id = ? AND status = 'PENDING';",
                (prev_args_json, approval_id),
            )
            conn.commit()
        except Exception as exc:
            logger.warning("Failed rolling back selected_master_strategy for %s: %s", approval_id, exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


class ApprovalActionRequest(pydantic.BaseModel):
    approval_id: str
    decision: str  # "APPROVED" | "REJECTED"
    selected_master_strategy: str | None = None


@router.post("/approve")
async def codemode_approve(
    req: ApprovalActionRequest,
    current_user=Depends(modules.auth.get_current_user)
):
    """
    Resolves an in-flight tool approval gate (Approve or Reject).
    Atomic Compare-And-Swap resolution across multi-worker deployments.
    """
    from modules.approval_store import get_approval_store
    store = get_approval_store()
    user_id = getattr(current_user, "id", "default") if current_user else "default"
    clean_decision = req.decision.upper()
    if clean_decision in ("APPROVE", "APPROVED"):
        normalized = "APPROVED"
    elif clean_decision in ("DENY", "DENIED", "REJECT", "REJECTED"):
        normalized = "REJECTED"
    else:
        normalized = req.decision

    # Persist selected_master_strategy BEFORE resolve_request commits APPROVED
    # so polling waiters never observe APPROVED before the selection is readable.
    persisted = False
    prev_args_json: str | None = None
    if req.selected_master_strategy and normalized == "APPROVED":
        prev_args_json = _persist_selected_strategy(store, req.approval_id, req.selected_master_strategy)
        persisted = True

    resp = store.resolve_request(req.approval_id, user_id=user_id, decision=normalized)
    if resp.status != "approved" and persisted:
        _rollback_selected_strategy(store, req.approval_id, prev_args_json)
    if resp.status == "unauthorized":
        raise HTTPException(status_code=403, detail=resp.message)
    if resp.status == "invalid":
        raise HTTPException(status_code=400, detail=resp.message)
    return {
        "approval_id": resp.approval_id,
        "status": resp.status,
        "message": resp.message,
        "action_hash": resp.action_hash,
        "selected_master_strategy": req.selected_master_strategy if resp.status == "approved" else None,
    }
