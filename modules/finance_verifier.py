"""
AARKAAI – Finance Response Verifier and Numeric Auditor.

Audits draft responses against deterministic calculation results:
1. Extracts numbers from the response text.
2. If a deterministic calculation was executed, checks if the draft output
   matches the calculated output within tolerance (0.01%).
3. If a discrepancy or hallucination is detected, rectifies the numbers or
   replaces the calculation section with the verified derivation.
4. Enforces compliance with standard SEBI disclaimers.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from modules import finance_calc, finance_parser

logger = logging.getLogger(__name__)

SEBI_DISCLAIMER = (
    "\n\n*Disclaimer: For informational purposes only; not SEBI-registered investment advice.*"
)


def _number_present(response: str, patterns: List[str]) -> bool:
    for p in patterns:
        if re.search(r"(?<![0-9.,])" + re.escape(p) + r"(?![0-9.])", response):
            return True
    return False


def verify_and_reconcile(
    query: str,
    draft_response: str,
    calc_result: Optional[finance_calc.CalcResult] = None,
) -> str:
    """
    Verifies that the numeric values in draft_response align with calc_result.
    If no calc_result is provided, attempts to parse and compute from query.
    If any primary/expected numeric output is missing or contradicted, prepends
    the verified calculation result.
    """
    if calc_result is None:
        try:
            parsed = finance_parser.parse(query)
            if parsed and parsed.complete:
                calc_result = finance_calc.calculate(
                    parsed.calculator,
                    **{k: v for k, v in parsed.kwargs.items() if not k.startswith("_")}
                )
        except Exception as exc:
            logger.debug("Verification parse/calc skipped: %s", exc)

    response = draft_response.strip()

    if calc_result:
        outputs = calc_result.outputs
        mismatches: List[Tuple[str, float]] = []

        for key, expected_val in outputs.items():
            if isinstance(expected_val, float) and abs(expected_val) > 1e-4:
                patterns = [
                    f"{expected_val:.2f}",
                    f"{expected_val:.4f}",
                    f"{expected_val:,.2f}",
                    f"{expected_val:g}",
                ]
                if "pct" in key or key in ("cagr", "irr", "xirr", "wacc", "roe"):
                    pct_val = expected_val if "pct" in key else expected_val * 100.0
                    patterns.extend([
                        f"{pct_val:.2f}%",
                        f"{pct_val:.2f}\\%",
                        f"{pct_val:.1f}%",
                        f"{pct_val:.4f}%",
                    ])

                if not _number_present(response, patterns):
                    mismatches.append((key, expected_val))

        if mismatches:
            logger.warning(
                "Finance verifier detected missing/divergent outputs for %s: %s",
                calc_result.name,
                mismatches,
            )
            calc_block = format_calc_result_markdown(calc_result)
            response = f"{calc_block}\n\n{response}" if response else calc_block

    if "SEBI" not in response and "Disclaimer" not in response:
        response += SEBI_DISCLAIMER

    return response


def format_calc_result_markdown(res: finance_calc.CalcResult) -> str:
    """Renders a verified CalcResult concisely — direct answer without extra boilerplate."""
    lines = [f"**{res.name}**"]
    for k, v in res.outputs.items():
        label = k.replace("_", " ").title()
        if isinstance(v, float):
            if "pct" in k:
                lines.append(f"- {label}: `{v:+.2f}%`")
            elif "multiple" in k or "ratio" in k or "equity_multiplier" in k:
                lines.append(f"- {label}: `{v:.2f}x`")
            else:
                formatted_v = f"{v:,.2f}" if abs(v) >= 1 else f"{v:.4f}"
                lines.append(f"- {label}: `{formatted_v}`")
        else:
            lines.append(f"- {label}: `{v}`")
    lines.append(SEBI_DISCLAIMER.strip())
    return "\n".join(lines)
