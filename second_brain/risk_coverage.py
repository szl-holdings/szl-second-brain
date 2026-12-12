"""Selective-risk / coverage accounting for szl-second-brain (ouroboros lap180y).

Implements the evaluation/risk_coverage.py surface of the szl-second-brain
absorb-map row (mapped to this flat package as second_brain/risk_coverage.py):

- selective_risk: mean loss over ANSWERED items only.
- coverage: fraction of items the gate answered.
- selective_risk_upper_bound: probabilistic (>= 1 - delta) Hoeffding upper
  confidence bound p_hat + sqrt(ln(1/delta)/(2n)), clipped to [0, 1]; valid
  under independent losses bounded in [0, 1], NOT distribution-free.
- is_noninferior: candidate risk within margin of baseline at FIXED source
  revisions (the applicability test of the absorb map).

All losses are in [0, 1]; delta is a confidence parameter in (0, 1).
Digests only, no plaintext, no private graph access.

SPDX-License-Identifier: MIT
(c) 2026 Lutar, Stephen P. - SZL Holdings - ORCID 0009-0001-0110-4173
"""
from __future__ import annotations

import math
from typing import Any, Dict, Sequence

__all__ = [
    "RiskCoverageError",
    "selective_risk",
    "coverage",
    "selective_risk_upper_bound",
    "is_noninferior",
    "risk_coverage_report",
]


class RiskCoverageError(Exception):
    """Fail-closed accounting violation (empty answers, bad loss, bad delta)."""


def _require_loss(loss: float) -> float:
    if not isinstance(loss, (int, float)) or isinstance(loss, bool) or not math.isfinite(loss):
        raise RiskCoverageError("losses must be finite numbers, got %r" % (loss,))
    if not (0.0 <= loss <= 1.0):
        raise RiskCoverageError("losses must be in [0, 1], got %r" % (loss,))
    return float(loss)


def _require_delta(delta: float) -> float:
    if not isinstance(delta, (int, float)) or isinstance(delta, bool):
        raise RiskCoverageError("delta must be a number")
    if not (0.0 < delta < 1.0):
        raise RiskCoverageError("delta must be in (0, 1), got %r" % (delta,))
    return float(delta)


def selective_risk(answered_losses: Sequence[float]) -> float:
    """Mean loss over answered items.

    Fail-closed: an empty answered set means the gate never answered, so
    selective risk is undefined; callers must not report 0.0 for a gate
    that abstained on everything.
    """
    losses = [_require_loss(l) for l in answered_losses]
    if not losses:
        raise RiskCoverageError("selective risk is undefined over an empty answered set")
    return sum(losses) / len(losses)


def coverage(n_answered: int, n_total: int) -> float:
    """Fraction of items answered."""
    if not isinstance(n_answered, int) or isinstance(n_answered, bool):
        raise RiskCoverageError("n_answered must be an integer")
    if not isinstance(n_total, int) or isinstance(n_total, bool):
        raise RiskCoverageError("n_total must be an integer")
    if n_total <= 0:
        raise RiskCoverageError("n_total must be positive")
    if not (0 <= n_answered <= n_total):
        raise RiskCoverageError("n_answered must be within [0, n_total]")
    return n_answered / n_total


def selective_risk_upper_bound(answered_losses: Sequence[float], delta: float) -> float:
    """Hoeffding upper confidence bound on true selective risk.

    p_hat + sqrt(ln(1/delta) / (2n)), clipped to [0, 1]. Valid as a
    bound with probability >= 1 - delta under the standard Hoeffding
    assumptions: the answered losses are independent random variables
    bounded in [0, 1]. It is NOT distribution-free: without independence,
    the empirical mean can be arbitrarily far from the true risk, and
    even under the assumptions the guarantee is probabilistic, not
    deterministic. Consumers must treat the bound as a confidence
    statement, per the contract's held-out selective-risk requirement.
    """
    _require_delta(delta)
    losses = [_require_loss(l) for l in answered_losses]
    n = len(losses)
    if n == 0:
        raise RiskCoverageError("upper bound is undefined over an empty answered set")
    p_hat = sum(losses) / n
    bound = p_hat + math.sqrt(math.log(1.0 / delta) / (2.0 * n))
    return min(1.0, max(0.0, bound))


def is_noninferior(risk_candidate: float, risk_baseline: float, margin: float = 0.0) -> bool:
    """Noninferiority at fixed source revisions.

    True iff risk_candidate <= risk_baseline + margin. Margin must be
    finite; a negative margin is allowed (strictness dial) but the
    default is plain noninferiority.
    """
    for name, value in (("risk_candidate", risk_candidate), ("risk_baseline", risk_baseline), ("margin", margin)):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise RiskCoverageError("%s must be a finite number" % name)
    if not (-1.0 <= margin <= 1.0):
        raise RiskCoverageError("margin must be in [-1, 1]")
    return float(risk_candidate) <= float(risk_baseline) + float(margin)


def risk_coverage_report(
    answered_losses: Sequence[float],
    n_total: int,
    delta: float,
    risk_baseline: float,
    margin: float = 0.0,
) -> Dict[str, Any]:
    """One honest report: risk, coverage, upper bound, noninferiority verdict.

    Refuses to call a gate with zero answers noninferior: coverage 0 makes
    selective risk undefined, so the report fails closed instead of
    passing vacuously.
    """
    if not isinstance(n_total, int) or isinstance(n_total, bool) or n_total <= 0:
        raise RiskCoverageError("n_total must be a positive integer")
    if not (0 <= len(answered_losses) <= n_total):
        raise RiskCoverageError("answered count must be within [0, n_total]")
    risk = selective_risk(answered_losses)
    return {
        "n_answered": len(answered_losses),
        "n_total": n_total,
        "coverage": coverage(len(answered_losses), n_total),
        "selective_risk": risk,
        "selective_risk_upper_bound": selective_risk_upper_bound(answered_losses, delta),
        "delta": delta,
        "risk_baseline": float(risk_baseline),
        "margin": float(margin),
        "noninferior": is_noninferior(
            selective_risk_upper_bound(answered_losses, delta), risk_baseline, margin
        ),
    }
