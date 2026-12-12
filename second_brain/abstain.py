"""FLOW-ABSTAIN citation-aware abstention contract for szl-second-brain.

Implements the szl-second-brain row (P1, item 6) of the LAP170 unified
leader absorb map (ouroboros lap180y). Contract, per the absorb map:

- Calibrate answerability and citation nonconformity thresholds on
  DISJOINT splits (split-conformal quantiles, fail-closed on empty or
  overlapping splits).
- Answer only if both gates pass AND every generated claim binds to an
  admitted source digest; otherwise abstain or route to review.
- Allocate alpha across the two gates (alpha_a + alpha_c <= alpha_total).
- Revocation/supersession invalidate every downstream index/cache entry
  before another answer can emit (stale downstream -> ABSTAIN, fail-closed).

Private-graph boundary: this module exchanges hex64 source digests only.
The private 9,464-node graph and hydration plaintext are never queried,
never logged, and never enter any structure defined here. Every record
this module emits (decisions, manifests, chain events) is digest-bound.

Out of scope (owner-gated, disclosed): signing keys (digest-bound
manifests only), live retrieval, adapter surfaces (web/ASGI aliases,
LangChain/LangGraph/NeMo) which consume this contract rather than define
it, and base corpus admission which stays with the existing admission
runtime.

SPDX-License-Identifier: MIT
(c) 2026 Lutar, Stephen P. - SZL Holdings - ORCID 0009-0001-0110-4173
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

__all__ = [
    "AdmissionState",
    "Source",
    "ReleaseManifest",
    "CalibrationRow",
    "CalibrationSplits",
    "build_disjoint_splits",
    "conformal_threshold",
    "allocate_alpha",
    "GateThresholds",
    "calibrate",
    "Claim",
    "DownstreamIndex",
    "GateAction",
    "GateReason",
    "GateDecision",
    "AbstainError",
    "AbstainGate",
]


class AbstainError(Exception):
    """Fail-closed contract violation (invalid digests, bad splits, bad alpha)."""


def _require_hex64(digest: str, what: str) -> str:
    if not isinstance(digest, str) or len(digest) != 64:
        raise AbstainError("%s must be a 64-char hex string, got %r" % (what, type(digest).__name__))
    try:
        int(digest, 16)
    except ValueError:
        raise AbstainError("%s must be hexadecimal, got %r" % (what, digest[:8])) from None
    return digest


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _sha256_hex(obj: Any) -> str:
    return hashlib.sha256(_canonical(obj)).hexdigest()


class AdmissionState(str, Enum):
    ADMITTED = "ADMITTED"
    PENDING_REVIEW = "PENDING_REVIEW"
    REVOKED = "REVOKED"
    SUPERSEDED = "SUPERSEDED"


@dataclass(frozen=True)
class Source:
    """A corpus source identified by digest with bitemporal admission window.

    valid_from / superseded_at are opaque integer ticks (caller chooses the
    clock); as-of semantics are half-open [valid_from, superseded_at).
    """

    digest: str
    state: AdmissionState = AdmissionState.ADMITTED
    valid_from: int = 0
    superseded_at: Optional[int] = None

    def __post_init__(self) -> None:
        _require_hex64(self.digest, "source digest")
        if not isinstance(self.valid_from, int) or isinstance(self.valid_from, bool):
            raise AbstainError("valid_from must be an integer tick")
        if self.superseded_at is not None:
            if not isinstance(self.superseded_at, int) or isinstance(self.superseded_at, bool):
                raise AbstainError("superseded_at must be an integer tick or None")
            if self.superseded_at <= self.valid_from:
                raise AbstainError("superseded_at must be strictly after valid_from")
        if self.state not in (AdmissionState.ADMITTED, AdmissionState.PENDING_REVIEW):
            raise AbstainError("construct %s sources only via manifest transitions" % self.state.value)

    def admitted_as_of(self, as_of: int) -> bool:
        """As-of view over the bitemporal admission window.

        ADMITTED sources are live on [valid_from, superseded_at);
        SUPERSEDED/REVOKED sources keep their historical window honest:
        queries as-of a tick BEFORE the transition tick still see them
        admitted (bitemporal), queries at or after it do not. PENDING_REVIEW
        sources are never admitted.
        """
        if self.state is AdmissionState.PENDING_REVIEW:
            return False
        if as_of < self.valid_from:
            return False
        if self.state is AdmissionState.ADMITTED:
            return self.superseded_at is None or as_of < self.superseded_at
        # terminal transitions recorded their tick in superseded_at
        return self.superseded_at is not None and as_of < self.superseded_at

    def record(self) -> Dict[str, Any]:
        return {
            "digest": self.digest,
            "state": self.state.value,
            "valid_from": self.valid_from,
            "superseded_at": self.superseded_at,
        }


def _transitioned(digest: str, state: AdmissionState, valid_from: int, at: int) -> Source:
    """Internal, validated constructor for terminal/transitional states.

    The public Source constructor only admits live states; manifest
    transitions build their successor records here so callers cannot
    fabricate a REVOKED/SUPERSEDED source without a manifest, and the
    window invariant (superseded_at > valid_from) is still enforced.
    """
    if not isinstance(at, int) or isinstance(at, bool):
        raise AbstainError("transition tick must be an integer")
    if at <= valid_from:
        raise AbstainError("transition tick must be strictly after valid_from")
    src = Source.__new__(Source)
    object.__setattr__(src, "digest", digest)
    object.__setattr__(src, "state", state)
    object.__setattr__(src, "valid_from", valid_from)
    object.__setattr__(src, "superseded_at", at)
    return src


class ReleaseManifest:
    """Bitemporal, digest-bound release manifest of admitted sources.

    No plaintext is stored: entries are digests plus admission state and
    validity ticks. supersede()/revoke() are transitions, not mutations of
    history: the as-of view is recomputed from the recorded ticks, so a
    supersession at tick T leaves tick T-1 queries reproducible.
    """

    def __init__(self) -> None:
        self._sources: Dict[str, Source] = {}

    def register(self, source: Source) -> None:
        if source.digest in self._sources:
            raise AbstainError("source already registered: %s" % source.digest)
        self._sources[source.digest] = source

    def _get(self, digest: str) -> Source:
        _require_hex64(digest, "source digest")
        src = self._sources.get(digest)
        if src is None:
            raise AbstainError("unknown source digest: %s" % digest)
        return src

    def admit(self, digest: str, at: int) -> Source:
        """PENDING_REVIEW -> ADMITTED (review dual-approval output feeds this)."""
        src = self._get(digest)
        if src.state is not AdmissionState.PENDING_REVIEW:
            raise AbstainError("admit requires PENDING_REVIEW source, %s is %s" % (digest, src.state.value))
        if at < src.valid_from:
            raise AbstainError(
                "admit tick %d precedes the registered valid_from %d; "
                "admission must not silently redefine the pending window" % (at, src.valid_from)
            )
        if src.superseded_at is not None and at >= src.superseded_at:
            raise AbstainError(
                "admit tick %d is not before the pending window end %d" % (at, src.superseded_at)
            )
        # The pending window end governs the PENDING_REVIEW registration,
        # not the admitted life: an admitted source closes only via an
        # explicit supersede()/revoke() transition, never by silently
        # inheriting the pending window end (no transitionless expiry).
        new = Source(digest=digest, state=AdmissionState.ADMITTED, valid_from=at, superseded_at=None)
        self._sources[digest] = new
        return new

    def supersede(self, digest: str, superseded_by: str, at: int) -> Tuple[Source, str]:
        """ADMITTED -> SUPERSEDED at tick ``at``; returns (source, superseded_by)."""
        src = self._get(digest)
        _require_hex64(superseded_by, "superseded_by digest")
        if src.state is not AdmissionState.ADMITTED:
            raise AbstainError("supersede requires ADMITTED source, %s is %s" % (digest, src.state.value))
        new = _transitioned(digest, AdmissionState.SUPERSEDED, src.valid_from, at)
        self._sources[digest] = new
        return new, superseded_by

    def revoke(self, digest: str, at: int) -> Source:
        """Any live state -> REVOKED at tick ``at`` (bitemporal: as-of views
        earlier than ``at`` remain honest history)."""
        src = self._get(digest)
        if src.state in (AdmissionState.REVOKED, AdmissionState.SUPERSEDED):
            raise AbstainError("revoke requires a live source, %s is %s" % (digest, src.state.value))
        new = _transitioned(digest, AdmissionState.REVOKED, src.valid_from, at)
        self._sources[digest] = new
        return new

    def admitted_as_of(self, as_of: int) -> FrozenSet[str]:
        return frozenset(d for d, s in self._sources.items() if s.admitted_as_of(as_of))

    def state_of(self, digest: str) -> AdmissionState:
        return self._get(digest).state

    def window_of(self, digest: str) -> Tuple[int, Optional[int]]:
        """Validity window (valid_from, superseded_at) of a registered source."""
        src = self._get(digest)
        return src.valid_from, src.superseded_at

    def digests(self) -> FrozenSet[str]:
        return frozenset(self._sources)

    def digest(self) -> str:
        """Manifest digest over the canonical, sorted, plaintext-free records."""
        return _sha256_hex([self._sources[d].record() for d in sorted(self._sources)])


# --------------------------------------------------------------------------
# Disjoint-split split-conformal calibration
# --------------------------------------------------------------------------

CalibrationRow = Tuple[str, float, float]  # (row_id, answerability_score, citation_nonconformity)


@dataclass(frozen=True)
class CalibrationSplits:
    """DISJOINT calibration/evaluation splits over paired gate scores.

    Row ids partition strictly: an id in both splits, an unknown id, or an
    empty calibration split are contract violations (fail-closed).
    """

    calibration: Tuple[CalibrationRow, ...]
    evaluation: Tuple[CalibrationRow, ...]

    def __post_init__(self) -> None:
        cal_ids = [r[0] for r in self.calibration]
        eval_ids = [r[0] for r in self.evaluation]
        if not cal_ids:
            raise AbstainError("calibration split must be non-empty")
        overlap = set(cal_ids) & set(eval_ids)
        if overlap:
            raise AbstainError("splits must be disjoint; overlapping ids: %s" % sorted(overlap))
        for split_name, split_ids in (("calibration", cal_ids), ("evaluation", eval_ids)):
            if len(set(split_ids)) != len(split_ids):
                raise AbstainError("duplicate row id within %s split" % split_name)
        for row in list(self.calibration) + list(self.evaluation):
            if len(row) != 3:
                raise AbstainError("calibration rows are (id, answerability, citation) triples")
            for score in (row[1], row[2]):
                if not isinstance(score, (int, float)) or isinstance(score, bool) or not math.isfinite(score):
                    raise AbstainError("scores must be finite numbers")


def build_disjoint_splits(
    rows: Sequence[CalibrationRow], calibration_ids: Iterable[str]
) -> CalibrationSplits:
    cal_set = set(calibration_ids)
    calibration = []
    evaluation = []
    seen: Set[str] = set()
    for row in rows:
        rid, a, c = row
        if rid in seen:
            raise AbstainError("duplicate row id: %s" % rid)
        seen.add(rid)
        if not isinstance(a, (int, float)) or not isinstance(c, (int, float)) or isinstance(a, bool) or isinstance(c, bool):
            raise AbstainError("row %s scores must be numbers" % rid)
        target = calibration if rid in cal_set else evaluation
        target.append((rid, float(a), float(c)))
    unknown = cal_set - seen
    if unknown:
        raise AbstainError("calibration ids not present in rows: %s" % sorted(unknown))
    return CalibrationSplits(calibration=tuple(calibration), evaluation=tuple(evaluation))


def conformal_threshold(scores: Sequence[float], alpha: float) -> float:
    """Split-conformal quantile threshold (higher score = more nonconforming).

    Standard finite-sample correction: with n calibration scores the
    threshold is the ceil((n+1)*(1-alpha))-th order statistic. Empty
    calibration data is a hard failure: an uncalibrated gate must never
    answer.
    """
    if not (0.0 < alpha < 1.0):
        raise AbstainError("alpha must be in (0, 1), got %r" % (alpha,))
    n = len(scores)
    if n == 0:
        raise AbstainError("cannot calibrate on an empty split (fail-closed)")
    ordered = sorted(float(s) for s in scores)
    k = min(n, max(1, math.ceil((n + 1) * (1.0 - alpha))))
    return ordered[k - 1]


def allocate_alpha(alpha_total: float, answerability_share: float = 0.5) -> Tuple[float, float]:
    """Split a total error budget across the two gates.

    alpha_a = alpha_total * answerability_share,
    alpha_c = alpha_total * (1 - answerability_share);
    requires 0 < alpha_total < 1 and 0 < answerability_share < 1 so each
    gate receives a strictly positive allocation (a zero-alpha gate would
    be a no-op gate, which the contract forbids).
    """
    if not (0.0 < alpha_total < 1.0):
        raise AbstainError("alpha_total must be in (0, 1), got %r" % (alpha_total,))
    if not (0.0 < answerability_share < 1.0):
        raise AbstainError("answerability_share must be in (0, 1), got %r" % (answerability_share,))
    alpha_a = alpha_total * answerability_share
    alpha_c = alpha_total - alpha_a
    if alpha_a + alpha_c > alpha_total + 1e-12:
        raise AbstainError("alpha allocation exceeds total budget")
    return alpha_a, alpha_c


@dataclass(frozen=True)
class GateThresholds:
    answerability: float
    citation: float
    alpha_answerability: float
    alpha_citation: float
    alpha_total: float
    n_calibration: int

    def __post_init__(self) -> None:
        if self.alpha_answerability + self.alpha_citation > self.alpha_total + 1e-12:
            raise AbstainError("allocated alpha exceeds total budget")
        if self.n_calibration <= 0:
            raise AbstainError("thresholds require a non-empty calibration split")
        if not (0.0 < self.alpha_answerability and 0.0 < self.alpha_citation):
            raise AbstainError("each gate needs a strictly positive alpha")

    def record(self) -> Dict[str, Any]:
        return {
            "answerability": self.answerability,
            "citation": self.citation,
            "alpha_answerability": self.alpha_answerability,
            "alpha_citation": self.alpha_citation,
            "alpha_total": self.alpha_total,
            "n_calibration": self.n_calibration,
        }


def calibrate(splits: CalibrationSplits, alpha_total: float, answerability_share: float = 0.5) -> GateThresholds:
    """Calibrate both gate thresholds on the DISJOINT calibration split."""
    alpha_a, alpha_c = allocate_alpha(alpha_total, answerability_share)
    threshold_a = conformal_threshold([r[1] for r in splits.calibration], alpha_a)
    threshold_c = conformal_threshold([r[2] for r in splits.calibration], alpha_c)
    return GateThresholds(
        answerability=threshold_a,
        citation=threshold_c,
        alpha_answerability=alpha_a,
        alpha_citation=alpha_c,
        alpha_total=alpha_total,
        n_calibration=len(splits.calibration),
    )


# --------------------------------------------------------------------------
# Downstream index / cache invalidation
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Claim:
    """A generated claim bound to a source digest. Text never enters here:
    ``claim_digest`` is the digest of the claim text, exchanged only as hex."""

    claim_digest: str
    source_digest: str

    def __post_init__(self) -> None:
        _require_hex64(self.claim_digest, "claim digest")
        _require_hex64(self.source_digest, "source digest")


@dataclass(frozen=True)
class DownstreamEntry:
    key: str
    source_digest: str
    payload_digest: str

    def __post_init__(self) -> None:
        for name in ("source_digest", "payload_digest"):
            _require_hex64(getattr(self, name), name)


class DownstreamIndex:
    """Digest-bound downstream index/cache with revocation propagation.

    Every entry carries the source digest it was built from. When a source
    is revoked or superseded, ``invalidate_sources`` must remove all of its
    entries; the gate refuses to answer while any entry still references a
    source that is not admitted as of the query tick (STALE_DOWNSTREAM),
    which is the fail-closed reading of "invalidate every downstream
    index/cache entry before another answer can emit".
    """

    def __init__(self) -> None:
        self._entries: Dict[str, DownstreamEntry] = {}

    def add(self, key: str, source_digest: str, payload_digest: str) -> DownstreamEntry:
        if not isinstance(key, str) or not key:
            raise AbstainError("downstream entry key must be a non-empty string")
        if key in self._entries:
            raise AbstainError("downstream key already present: %s" % key)
        entry = DownstreamEntry(key=key, source_digest=source_digest, payload_digest=payload_digest)
        self._entries[key] = entry
        return entry

    def invalidate_sources(self, digests: Iterable[str]) -> int:
        """Drop every entry built from any of ``digests``; returns count removed."""
        doomed = set(digests)
        keys = [k for k, e in self._entries.items() if e.source_digest in doomed]
        for k in keys:
            del self._entries[k]
        return len(keys)

    def entries(self) -> Tuple[DownstreamEntry, ...]:
        return tuple(self._entries[k] for k in sorted(self._entries))

    def stale_digests(self, admitted: FrozenSet[str]) -> FrozenSet[str]:
        return frozenset(e.source_digest for e in self._entries.values() if e.source_digest not in admitted)

    def __len__(self) -> int:
        return len(self._entries)


# --------------------------------------------------------------------------
# The abstain gate
# --------------------------------------------------------------------------

class GateAction(str, Enum):
    ANSWER = "ANSWER"
    ABSTAIN = "ABSTAIN"
    REVIEW = "REVIEW"


class GateReason(str, Enum):
    OK_ANSWER = "OK_ANSWER"
    STALE_DOWNSTREAM = "STALE_DOWNSTREAM"
    GATE_ANSWERABILITY = "GATE_ANSWERABILITY"
    GATE_CITATION = "GATE_CITATION"
    UNBOUND_CLAIM = "UNBOUND_CLAIM"
    EMPTY_CLAIMS = "EMPTY_CLAIMS"
    REVOKED_SOURCE = "REVOKED_SOURCE"
    SUPERSEDED_SOURCE = "SUPERSEDED_SOURCE"
    PENDING_SOURCE = "PENDING_SOURCE"
    NOT_YET_VALID = "NOT_YET_VALID"
    WINDOW_EXPIRED = "WINDOW_EXPIRED"
    UNKNOWN_SOURCE = "UNKNOWN_SOURCE"


@dataclass(frozen=True)
class GateDecision:
    action: GateAction
    reason: GateReason
    as_of: int
    manifest_digest: str
    thresholds: GateThresholds
    answerability_score: float
    citation_score: float
    claim_digests: Tuple[str, ...]
    admitted_digest: str

    @property
    def answered(self) -> bool:
        return self.action is GateAction.ANSWER

    def record(self) -> Dict[str, Any]:
        """Machine-readable, plaintext-free decision record."""
        return {
            "action": self.action.value,
            "reason": self.reason.value,
            "as_of": self.as_of,
            "manifest_digest": self.manifest_digest,
            "thresholds": self.thresholds.record(),
            "answerability_score": self.answerability_score,
            "citation_score": self.citation_score,
            "claim_digests": list(self.claim_digests),
            "admitted_digest": self.admitted_digest,
        }

    def digest(self) -> str:
        return _sha256_hex(self.record())


class AbstainGate:
    """Citation-aware answerability gate.

    decide() ordering (fail-closed, most-global failure first):
      1. STALE_DOWNSTREAM: any downstream entry still references a source
         not admitted as of the query tick (revocation/supersession has
         not fully propagated yet) -> ABSTAIN.
      2. Answerability gate: answerability_score > threshold -> ABSTAIN.
      3. Citation gate: citation_score > threshold -> ABSTAIN.
      4. Claim binding: every claim must bind to an ADMITTED-as-of source;
         unbound/unknown -> ABSTAIN, pending -> REVIEW, revoked/superseded
         -> ABSTAIN.
    ANSWER requires all four checks to pass. No plaintext is accepted or
    emitted by this gate.
    """

    def __init__(self, manifest: ReleaseManifest, thresholds: GateThresholds, downstream: Optional[DownstreamIndex] = None) -> None:
        self._manifest = manifest
        self._thresholds = thresholds
        self._downstream = downstream if downstream is not None else DownstreamIndex()

    @property
    def thresholds(self) -> GateThresholds:
        return self._thresholds

    def decide(
        self,
        claims: Sequence[Claim],
        answerability_score: float,
        citation_score: float,
        as_of: int,
    ) -> GateDecision:
        if not isinstance(as_of, int) or isinstance(as_of, bool):
            raise AbstainError("as_of must be an integer tick")
        for name, score in (("answerability_score", answerability_score), ("citation_score", citation_score)):
            if not isinstance(score, (int, float)) or isinstance(score, bool) or not math.isfinite(score):
                raise AbstainError("%s must be a finite number" % name)
        claims = tuple(claims)
        manifest_digest = self._manifest.digest()
        digests = tuple(sorted({c.claim_digest for c in claims}))
        admitted = self._manifest.admitted_as_of(as_of)
        # bind the exact admitted set the decision used, so a later
        # revocation/supersession cannot make the historical record
        # ambiguous: (manifest_digest, as_of, admitted_digest) jointly
        # determine the admission view the decision was based on.
        admitted_digest = _sha256_hex(sorted(admitted))

        def build(action: GateAction, reason: GateReason) -> GateDecision:
            return GateDecision(
                action=action,
                reason=reason,
                as_of=as_of,
                manifest_digest=manifest_digest,
                thresholds=self._thresholds,
                answerability_score=float(answerability_score),
                citation_score=float(citation_score),
                claim_digests=digests,
                admitted_digest=admitted_digest,
            )

        stale = self._downstream.stale_digests(admitted)
        if stale:
            return build(GateAction.ABSTAIN, GateReason.STALE_DOWNSTREAM)
        if float(answerability_score) > self._thresholds.answerability:
            return build(GateAction.ABSTAIN, GateReason.GATE_ANSWERABILITY)
        if float(citation_score) > self._thresholds.citation:
            return build(GateAction.ABSTAIN, GateReason.GATE_CITATION)

        if not claims:
            # Fail-closed: a claim-free ANSWER would bypass citation binding
            # entirely (vacuous "every claim binds"). The contract covers
            # generated answers, and an answer with zero bound claims is not
            # a defined outcome, so it abstains.
            return build(GateAction.ABSTAIN, GateReason.EMPTY_CLAIMS)

        for claim in claims:
            if claim.source_digest not in self._manifest.digests():
                return build(GateAction.ABSTAIN, GateReason.UNKNOWN_SOURCE)
            state = self._manifest.state_of(claim.source_digest)
            if claim.source_digest not in admitted:
                if state is AdmissionState.PENDING_REVIEW:
                    return build(GateAction.REVIEW, GateReason.PENDING_SOURCE)
                if state is AdmissionState.REVOKED:
                    return build(GateAction.ABSTAIN, GateReason.REVOKED_SOURCE)
                if state is AdmissionState.SUPERSEDED:
                    return build(GateAction.ABSTAIN, GateReason.SUPERSEDED_SOURCE)
                if state is AdmissionState.ADMITTED:
                    # in the manifest, ADMITTED, but outside its validity
                    # window at this tick: distinguish not-yet-valid from
                    # expired rather than conflating either with unknown
                    valid_from, superseded_at = self._manifest.window_of(claim.source_digest)
                    if as_of < valid_from:
                        return build(GateAction.ABSTAIN, GateReason.NOT_YET_VALID)
                    return build(GateAction.ABSTAIN, GateReason.WINDOW_EXPIRED)
                return build(GateAction.ABSTAIN, GateReason.UNKNOWN_SOURCE)
        return build(GateAction.ANSWER, GateReason.OK_ANSWER)
