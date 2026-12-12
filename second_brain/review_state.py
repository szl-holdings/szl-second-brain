"""Dual-approval review state machine for szl-second-brain (ouroboros lap180y).

Implements the review/state.py surface of the szl-second-brain absorb-map
row (mapped to this flat package as second_brain/review_state.py):

- Two-person rule: a subject reaches APPROVED only with approvals from
  TWO DISTINCT approvers; the same approver cannot double-approve
  (fail-closed ReviewError).
- Hash-chained review ledger: every event's hash covers the previous
  event's hash; verify_chain() replays the chain and detects tampering,
  reordering, and (against a bound head) truncation.
- Resolutions feed admission: RESOLVED_APPROVED is the input the
  admission runtime consumes to move a PENDING_REVIEW source to ADMITTED
  (ReleaseManifest.admit); RESOLVED_REJECTED keeps it out.

Subject matter is digest-bound: subjects are hex64 digests, never text.

SPDX-License-Identifier: MIT
(c) 2026 Lutar, Stephen P. - SZL Holdings - ORCID 0009-0001-0110-4173
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

__all__ = [
    "ReviewError",
    "ReviewStatus",
    "ReviewEvent",
    "Resolution",
    "ReviewLedger",
]

GENESIS_PREV = "0" * 64

MIN_APPROVERS = 2


class ReviewError(Exception):
    """Fail-closed review contract violation."""


def _require_hex64(digest: str, what: str) -> str:
    if not isinstance(digest, str) or len(digest) != 64:
        raise ReviewError("%s must be a 64-char hex string" % what)
    try:
        int(digest, 16)
    except ValueError:
        raise ReviewError("%s must be hexadecimal" % what) from None
    return digest


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _event_hash(prev: str, payload: Dict[str, Any]) -> str:
    h = hashlib.sha256()
    h.update(prev.encode("ascii"))
    h.update(b"|")
    h.update(_canonical(payload))
    return h.hexdigest()


class ReviewStatus(str, Enum):
    OPEN = "OPEN"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RESOLVED_APPROVED = "RESOLVED_APPROVED"
    RESOLVED_REJECTED = "RESOLVED_REJECTED"

    @property
    def terminal(self) -> bool:
        return self in (ReviewStatus.RESOLVED_APPROVED, ReviewStatus.RESOLVED_REJECTED)


@dataclass(frozen=True)
class ReviewEvent:
    seq: int
    kind: str  # OPEN | APPROVE | REJECT | RESOLVE
    subject: str
    actor: Optional[str]
    payload_digest: Optional[str]
    prev: str
    event_hash: str

    def record(self) -> Dict[str, Any]:
        return {
            "seq": self.seq,
            "kind": self.kind,
            "subject": self.subject,
            "actor": self.actor,
            "payload_digest": self.payload_digest,
            "prev": self.prev,
            "event_hash": self.event_hash,
        }


@dataclass(frozen=True)
class Resolution:
    """Terminal review outcome; feeds the admission runtime."""

    subject: str
    admit: bool

    def __post_init__(self) -> None:
        _require_hex64(self.subject, "subject digest")


class ReviewLedger:
    """Hash-chained review ledger with the two-person rule baked in.

    The ledger is append-only from the API side; the internal `_events`
    list is intentionally exposed read-only through events()/head() so a
    caller can persist the chain and later verify it against a bound head.
    """

    def __init__(self) -> None:
        self._events: List[ReviewEvent] = []
        self._status: Dict[str, ReviewStatus] = {}
        self._approvers: Dict[str, List[str]] = {}
        self._rejections: Dict[str, List[str]] = {}

    # -- chain plumbing ---------------------------------------------------

    def _append(self, kind: str, subject: str, actor: Optional[str], payload_digest: Optional[str]) -> ReviewEvent:
        prev = self._events[-1].event_hash if self._events else GENESIS_PREV
        seq = len(self._events)
        payload: Dict[str, Any] = {"seq": seq, "kind": kind, "subject": subject}
        if actor is not None:
            payload["actor"] = actor
        if payload_digest is not None:
            payload["payload_digest"] = payload_digest
        event = ReviewEvent(
            seq=seq,
            kind=kind,
            subject=subject,
            actor=actor,
            payload_digest=payload_digest,
            prev=prev,
            event_hash=_event_hash(prev, payload),
        )
        self._events.append(event)
        return event

    def _require_subject(self, subject: str) -> ReviewStatus:
        if subject not in self._status:
            raise ReviewError("no open review for subject %s" % subject)
        return self._status[subject]

    def _require_actor(self, actor: str) -> str:
        if not isinstance(actor, str) or not actor:
            raise ReviewError("actor must be a non-empty string id")
        return actor

    # -- API --------------------------------------------------------------

    def open(self, subject: str, payload_digest: Optional[str] = None) -> ReviewEvent:
        """Open review for a source digest (idempotent re-open is refused)."""
        _require_hex64(subject, "subject digest")
        if payload_digest is not None:
            _require_hex64(payload_digest, "payload digest")
        if subject in self._status:
            raise ReviewError("review already exists for subject %s (state %s)" % (subject, self._status[subject].value))
        event = self._append("OPEN", subject, None, payload_digest)
        self._status[subject] = ReviewStatus.OPEN
        self._approvers[subject] = []
        self._rejections[subject] = []
        return event

    def approve(self, subject: str, approver: str) -> ReviewEvent:
        """Record one approval; two DISTINCT approvers promote to APPROVED."""
        status = self._require_subject(subject)
        self._require_actor(approver)
        if status.terminal:
            raise ReviewError("cannot approve a resolved subject %s" % subject)
        if status is ReviewStatus.REJECTED:
            raise ReviewError("cannot approve an already-rejected subject %s" % subject)
        if approver in self._approvers[subject]:
            raise ReviewError(
                "two-person rule: approver %s already approved subject %s" % (approver, subject)
            )
        event = self._append("APPROVE", subject, approver, None)
        self._approvers[subject].append(approver)
        if len(self._approvers[subject]) >= MIN_APPROVERS and self._status[subject] is ReviewStatus.OPEN:
            self._status[subject] = ReviewStatus.APPROVED
        return event

    def reject(self, subject: str, approver: str) -> ReviewEvent:
        """A single rejection is final for the review (fail-closed bias)."""
        status = self._require_subject(subject)
        self._require_actor(approver)
        if status.terminal:
            raise ReviewError("cannot reject a resolved subject %s" % subject)
        if status is ReviewStatus.APPROVED:
            raise ReviewError(
                "cannot reject a dually approved subject %s with a single actor; "
                "rejection must precede the second approval" % subject
            )
        event = self._append("REJECT", subject, approver, None)
        self._rejections[subject].append(approver)
        self._status[subject] = ReviewStatus.REJECTED
        return event

    def resolve(self, subject: str) -> Resolution:
        """Terminal transition; returns the admission-feeding Resolution."""
        status = self._require_subject(subject)
        if status is ReviewStatus.APPROVED:
            self._append("RESOLVE", subject, None, None)
            self._status[subject] = ReviewStatus.RESOLVED_APPROVED
            return Resolution(subject=subject, admit=True)
        if status is ReviewStatus.REJECTED:
            self._append("RESOLVE", subject, None, None)
            self._status[subject] = ReviewStatus.RESOLVED_REJECTED
            return Resolution(subject=subject, admit=False)
        raise ReviewError(
            "cannot resolve subject %s from %s (dual approval or rejection required first)" % (subject, status.value)
        )

    # -- state ------------------------------------------------------------

    def status(self, subject: str) -> ReviewStatus:
        return self._require_subject(subject)

    def approvers(self, subject: str) -> FrozenSet[str]:
        self._require_subject(subject)
        return frozenset(self._approvers[subject])

    def events(self) -> Tuple[ReviewEvent, ...]:
        return tuple(self._events)

    def head(self) -> str:
        return self._events[-1].event_hash if self._events else GENESIS_PREV

    # -- verification -----------------------------------------------------

    def verify_chain(self, expected_head: Optional[str] = None) -> Tuple[bool, str]:
        """Replay the chain: recompute hashes and statuses.

        Detects payload tampering and reordering (hash mismatch), and
        detects truncation when a previously bound ``expected_head`` no
        longer matches. Also replays the semantic state machine: if the
        recorded statuses disagree with a legal replay of the events,
        the ledger has been mutated out-of-band. The replay enforces the
        FULL public state machine (two-person rule, single-rejection
        finality, terminal-state freezing) and cross-checks recorded
        approvers, so a forged but hash-consistent event stream whose
        transitions the public API would have refused fails here too.
        Truncation of suffix events that do not change any recorded
        status is caught by the approver and rejection cross-checks;
        general truncation requires a bound ``expected_head``.
        """
        prev = GENESIS_PREV
        replayed_status: Dict[str, ReviewStatus] = {}
        replayed_approvers: Dict[str, List[str]] = {}
        replayed_rejections: Dict[str, List[str]] = {}
        for index, event in enumerate(self._events):
            if event.seq != index:
                return False, "chain broken at position %d (seq %d is not the event index; forged or gapped chain)" % (index, event.seq)
            if event.prev != prev:
                return False, "chain broken at seq %d (prev mismatch or reorder)" % event.seq
            payload: Dict[str, Any] = {"seq": event.seq, "kind": event.kind, "subject": event.subject}
            if event.actor is not None:
                payload["actor"] = event.actor
            if event.payload_digest is not None:
                payload["payload_digest"] = event.payload_digest
            if event.kind == "OPEN":
                if event.subject in replayed_status:
                    return False, "duplicate OPEN for %s at seq %d" % (event.subject, event.seq)
                replayed_status[event.subject] = ReviewStatus.OPEN
                replayed_approvers[event.subject] = []
                replayed_rejections[event.subject] = []
            elif event.kind == "APPROVE":
                if event.subject not in replayed_status or event.actor is None:
                    return False, "APPROVE without open review or actor at seq %d" % event.seq
                st = replayed_status[event.subject]
                if st is ReviewStatus.REJECTED:
                    return False, "forged APPROVE on already-rejected subject %s at seq %d" % (event.subject, event.seq)
                if st.terminal:
                    return False, "forged APPROVE on terminal subject %s at seq %d" % (event.subject, event.seq)
                if event.actor in replayed_approvers[event.subject]:
                    return False, "duplicate approver %s at seq %d" % (event.actor, event.seq)
                replayed_approvers[event.subject].append(event.actor)
                if len(replayed_approvers[event.subject]) >= MIN_APPROVERS:
                    replayed_status[event.subject] = ReviewStatus.APPROVED
            elif event.kind == "REJECT":
                if event.subject not in replayed_status or event.actor is None:
                    return False, "REJECT without open review or actor at seq %d" % event.seq
                st = replayed_status[event.subject]
                if st.terminal:
                    return False, "forged REJECT on terminal subject %s at seq %d" % (event.subject, event.seq)
                if st is ReviewStatus.APPROVED:
                    return False, "forged REJECT on approved subject %s at seq %d" % (event.subject, event.seq)
                replayed_status[event.subject] = ReviewStatus.REJECTED
                replayed_rejections[event.subject].append(event.actor)
            elif event.kind == "RESOLVE":
                if event.subject not in replayed_status:
                    return False, "RESOLVE without open review at seq %d" % event.seq
                st = replayed_status[event.subject]
                if st is ReviewStatus.APPROVED:
                    replayed_status[event.subject] = ReviewStatus.RESOLVED_APPROVED
                elif st is ReviewStatus.REJECTED:
                    replayed_status[event.subject] = ReviewStatus.RESOLVED_REJECTED
                else:
                    return False, "illegal RESOLVE from %s at seq %d" % (st.value, event.seq)
            else:
                return False, "unknown event kind %r at seq %d" % (event.kind, event.seq)
            if _event_hash(prev, payload) != event.event_hash:
                return False, "event hash mismatch at seq %d (tampered payload)" % event.seq
            prev = event.event_hash
        if expected_head is not None and prev != expected_head:
            return False, "head mismatch: ledger truncated or extended (expected %s, got %s)" % (
                expected_head[:12],
                prev[:12],
            )
        if replayed_status != self._status:
            return False, "semantic replay mismatch: recorded statuses disagree with event stream"
        if {k: list(v) for k, v in replayed_approvers.items()} != {k: list(v) for k, v in self._approvers.items()}:
            return False, "semantic replay mismatch: recorded approvers disagree with event stream"
        if {k: list(v) for k, v in replayed_rejections.items()} != {k: list(v) for k, v in self._rejections.items()}:
            return False, "semantic replay mismatch: recorded rejections disagree with event stream"
        return True, "chain intact: %d events" % len(self._events)
