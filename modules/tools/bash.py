"""
AARKAAI – BashTool (Allowlist Architecture)

Executes non-scripting shell commands inside a sandboxed workspace directory.
Uses an allowlist of permitted base commands instead of a blocklist.

Security layers:
1. Allowlist: Only explicitly permitted utility commands can run (Node, git, inspection tools)
2. Dangerous pattern regex: Blocks shell injection patterns, subshells, and privilege escalation
3. Container sandbox enforcement: Raw python/pip execution on the host is strictly prohibited.
   All script and Python execution must route exclusively through CodeModeExecutor inside containerized boundaries (Docker/gVisor).
4. Workspace isolation: Commands run inside SAFE_WORK_DIR only
5. Timeout: Hard 30-second default timeout on all executions
"""
import logging
import os
import re
import shlex
import subprocess
import sys
from typing import Any, Dict, Tuple

from config import BASH_TIMEOUT, SAFE_WORK_DIR
from modules.tools.base import Tool
from modules.security_policy import (
    BASH_ALLOWED_COMMANDS as ALLOWED_COMMANDS,
    BASH_ALWAYS_BLOCKED as _COMPILED_BLOCKED,
    GIT_ALLOWED_SUBCOMMANDS,
    GIT_BLOCKED_SUBCOMMANDS,
    validate_bash_command,
    validate_python_ast as _validate_python_ast_policy,
)

logger = logging.getLogger(__name__)

# Maximum output bytes returned from a single command (prevents pipe-buffer exhaustion)
MAX_OUTPUT_BYTES = 524288  # 512 KB

# Re-export for backward compatibility with any external callers
ALWAYS_BLOCKED_PATTERNS = [p.pattern for p in _COMPILED_BLOCKED]

_SAFE_ENV_KEYS = (
    "PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP", "TMPDIR",
    "HOME", "USERPROFILE", "LANG", "LC_ALL", "PYTHONIOENCODING",
)


def _validate_python_ast(code: str) -> Tuple[bool, str]:
    """Delegate strictly to centralized security_policy.validate_python_ast."""
    return _validate_python_ast_policy(code)


def _is_safe_workspace_arg(arg: str, safe_root) -> bool:
    """Reject path traversal or external absolute path arguments."""
    if not arg or arg.startswith("-"):
        return True
    if "\0" in arg:
        return False
    norm = arg.replace("\\", "/")
    if ".." in norm.split("/"):
        return False
    if os.path.isabs(arg) or re.match(r"^[a-zA-Z]:", norm) or norm.startswith("/"):
        try:
            from pathlib import Path
            resolved = Path(arg).resolve()
            return resolved.is_relative_to(safe_root)
        except Exception:
            return False
    return True


def _validate_command(command: str) -> Tuple[bool, str]:
    """Validate command against centralized security policy, allowlist, path boundaries, and Python AST."""
    if not command or not command.strip():
        return False, "Empty command"

    # Step 0: Reject raw package manager execution (pip/pip3)
    if re.search(r'\b(?:pip|pip3)(?:\.\d+)?\b', command, re.IGNORECASE):
        return False, "Blocked: package manager execution (pip/pip3) is prohibited on the host for security."

    # Step 1: Run centralized dangerous-pattern check
    policy_ok, policy_reason = validate_bash_command(command)
    if not policy_ok:
        return False, f"Blocked: {policy_reason}"

    try:
        tokens = shlex.split(command.strip(), posix=(os.name != "nt"))
        if os.name == "nt":
            tokens = [
                arg[1:-1] if (len(arg) >= 2 and arg.startswith("'") and arg.endswith("'")) else arg
                for arg in tokens
            ]
    except ValueError:
        return False, "Blocked: malformed command (unmatched quotes)"

    if not tokens:
        return False, "Empty command"

    # Reject shell control operators since subprocess executes with shell=False
    for tok in tokens:
        if tok in {";", "&&", "||", "|", ">", ">>", "<", "<<"}:
            return False, f"Blocked: shell operator '{tok}' is not allowed in single-command allowlist mode."
        if re.match(r"^(-R|--recursive|/s)$", tok, re.IGNORECASE):
            return False, f"Blocked: recursive discovery flag '{tok}' is prohibited (Rule 8)."

    # Reject inline env assignment prefixes that alter execution environment
    if "=" in tokens[0]:
        return False, "Blocked: inline environment variable overrides are not permitted."

    base_cmd = tokens[0].replace("\\", "/").split("/")[-1]
    base_cmd_normalized = re.sub(r'(\d+\.\d+)$', '', base_cmd)

    if base_cmd_normalized in ("pip", "pip3") or base_cmd in ("pip", "pip3"):
        return False, "Blocked: pip/pip3 execution is prohibited on the host."

    if base_cmd not in ALLOWED_COMMANDS and base_cmd_normalized not in ALLOWED_COMMANDS:
        return False, f"Blocked: '{base_cmd}' is not in the allowed commands list"

    safe_root = SAFE_WORK_DIR.resolve()
    for tok in tokens[1:]:
        if not _is_safe_workspace_arg(tok, safe_root):
            return False, f"Blocked: argument '{tok}' escapes workspace boundary."

    if base_cmd == "git":
        subcmds = [t.lower() for t in tokens[1:] if not t.startswith("-")]
        if not subcmds:
            return False, "Blocked: git requires an explicit subcommand."
        subcmd = subcmds[0]
        if subcmd in GIT_BLOCKED_SUBCOMMANDS or subcmd not in GIT_ALLOWED_SUBCOMMANDS:
            return False, f"Blocked: git subcommand '{subcmd}' is not permitted."
        for tok in tokens[1:]:
            if tok.startswith(("--upload-pack", "--receive-pack", "--exec-path")) or tok == "-c":
                return False, f"Blocked: git flag '{tok}' is not permitted."

    if base_cmd_normalized in ("python", "python3") or base_cmd in ("python", "python3"):
        # Reject inline -c or -m execution on host; require workspace .py file vetted by centralized AST policy
        for tok in tokens[1:]:
            if tok in ("-c", "-m", "-i") or tok.startswith("--command"):
                return False, "Blocked: inline python (-c/-m) is prohibited on the host; use CodeModeExecutor."
        script_args = [t for t in tokens[1:] if not t.startswith('-')]
        if not script_args or not script_args[0].endswith('.py'):
            return False, "Blocked: python commands must target an existing workspace .py script."
        script_path = (safe_root / script_args[0]).resolve()
        if not script_path.is_relative_to(safe_root) or script_path.is_symlink():
            return False, "Blocked: script path escapes workspace or is a symlink."
        if not script_path.is_file():
            return False, f"Blocked: script '{script_args[0]}' not found in workspace directory."
        try:
            code_txt = script_path.read_text(encoding='utf-8', errors='ignore')
            ast_ok, ast_reason = _validate_python_ast_policy(code_txt)
            if not ast_ok:
                return False, f"Blocked by AST check: {ast_reason}"
        except Exception as e:
            return False, f"Failed reading script: {e}"

    return True, "Allowed"


class BashTool(Tool):
    name = "BashTool"
    description = (
        "Execute a shell command inside a sandboxed workspace. Use this for running "
        "tests or checking system state. Provide the 'command' argument. "
        "NOTE: Raw python/pip execution on the host is prohibited for security; "
        "enforce all scripting via CodeModeExecutor inside containerized boundaries."
    )
    risk_level = "HIGH"
    latency_weight = 2.5
    cost_weight = 1.0
    base_confidence = 0.95

    permissions = ["execute"]
    supported_languages = ["*"]
    requires_workspace = True
    supports_streaming = True
    estimated_latency_ms = 2000

    def execute(self, params: Dict[str, Any]) -> str:
        cmd = params.get("command")
        if not cmd:
            return "Error: 'command' argument is required."

        # Validate against allowlist + dangerous patterns
        is_valid, reason = _validate_command(cmd)
        if not is_valid:
            logger.warning("BLOCKED command (%s): %s", reason, cmd[:120])
            return f"Error: This command is not allowed for security reasons. {reason}"

        work_dir = SAFE_WORK_DIR
        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            cmd_normalized = cmd.strip()

            # SEC-03 Defense-in-Depth: Absolute rejection of host package manager invocations
            if re.search(r'\b(?:pip|pip3)(?:\.\d+)?\b', cmd_normalized, re.IGNORECASE):
                logger.error("CRITICAL: pip/pip3 host execution attempt intercepted in execute(): %s", cmd_normalized[:120])
                return (
                    "Error: This command is not allowed for security reasons. "
                    "Blocked: raw pip/pip3 execution is prohibited on the host for security."
                )

            sub_env = {k: os.environ[k] for k in _SAFE_ENV_KEYS if k in os.environ}
            sub_env["PYTHONPATH"] = str(work_dir.parent)
            sub_env["PAGER"] = "cat"

            # SEC-C2 FIX: Use shell=False with shlex.split() to prevent
            # shell metacharacter injection. The allowlist validation above
            # ensures only permitted base commands reach this point, and
            # shell=False prevents any remaining injection vectors.
            try:
                # Use posix=False on Windows to preserve file path backslashes
                cmd_args = shlex.split(cmd_normalized, posix=(os.name != "nt"))
                if os.name == "nt":
                    cmd_args = [
                        arg[1:-1] if (len(arg) >= 2 and arg.startswith("'") and arg.endswith("'")) else arg
                        for arg in cmd_args
                    ]
            except ValueError as parse_err:
                return f"Error: Failed to parse command: {parse_err}"

            result = subprocess.run(
                cmd_args,
                shell=False,
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=BASH_TIMEOUT,
                cwd=str(work_dir),
                env=sub_env,
            )
            output = ""
            if result.stdout:
                output += f"[stdout]\n{result.stdout}\n"
            if result.stderr:
                output += f"[stderr]\n{result.stderr}\n"

            output += f"Exit code: {result.returncode}"

            # Enforce output size cap to prevent pipe-buffer exhaustion
            if len(output.encode("utf-8")) > MAX_OUTPUT_BYTES:
                output = output.encode("utf-8")[:MAX_OUTPUT_BYTES].decode("utf-8", errors="replace")
                output += f"\n...[output truncated at {MAX_OUTPUT_BYTES // 1024} KB]"

            return output
        except subprocess.TimeoutExpired:
            return f"Error: Command execution timed out after {BASH_TIMEOUT} seconds."
        except Exception as exc:
            return f"Error executing command: {exc}"
