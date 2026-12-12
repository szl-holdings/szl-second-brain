"""Contract tests for the lap180y FLOW-ABSTAIN citation-aware abstention set.

Covers, per the szl-second-brain absorb-map row:
- disjoint-split calibration of answerability + citation thresholds,
- alpha allocation across the two gates,
- answer-only-if-both-gates-pass-and-every-claim-bound-to-admitted,
- bitemporal as-of admission windows (supersession keeps history honest),
- revocation/supersession invalidating downstream entries before another
  answer can emit (STALE_DOWNSTREAM, fail-closed),
- dual-approval review ledger with hash-chain tamper/reorder/truncate
  detection and semantic replay,
- selective risk / coverage / probabilistic (>= 1 - delta) Hoeffding upper
  confidence bound (independent, [0,1]-bounded losses) and noninferiority,
- digest-only surface: no plaintext field exists on any emitted record.

stdlib unittest only; no third-party deps, no network, no private graph.

SPDX-License-Identifier: MIT
(c) 2026 Lutar, Stephen P. - SZL Holdings - ORCID 0009-0001-0110-4173
"""
from __future__ import annotations

import json
import math
import unittest

from second_brain.abstain import (
    AbstainError,
    AbstainGate,
    AdmissionState,
    CalibrationSplits,
    Claim,
    DownstreamIndex,
    GateAction,
    GateReason,
    ReleaseManifest,
    Source,
    allocate_alpha,
    build_disjoint_splits,
    calibrate,
    conformal_threshold,
)
from second_brain.review_state import (
    GENESIS_PREV,
    ReviewError,
    ReviewLedger,
    ReviewStatus,
)
from second_brain.risk_coverage import (
    RiskCoverageError,
    coverage,
    is_noninferior,
    risk_coverage_report,
    selective_risk,
    selective_risk_upper_bound,
)


def d(char: str) -> str:
    """A hex64 digest made of one repeated hex character."""
    return char * 64


class DigestTests(unittest.TestCase):
    def test_hex64_enforced_on_source(self):
        with self.assertRaises(AbstainError):
            Source(digest="xyz")

    def test_nonhex_64_rejected(self):
        with self.assertRaises(AbstainError):
            Source(digest="z" * 64)

    def test_live_states_only_in_constructor(self):
        with self.assertRaises(AbstainError):
            Source(digest=d("1"), state=AdmissionState.REVOKED)
        with self.assertRaises(AbstainError):
            Source(digest=d("1"), state=AdmissionState.SUPERSEDED)

    def test_superseded_at_must_be_after_valid_from(self):
        with self.assertRaises(AbstainError):
            Source(digest=d("1"), valid_from=10, superseded_at=10)
        with self.assertRaises(AbstainError):
            Source(digest=d("1"), valid_from=10, superseded_at=5)


class ManifestTests(unittest.TestCase):
    def test_register_duplicate_refused(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("1")))
        with self.assertRaises(AbstainError):
            m.register(Source(digest=d("1")))

    def test_admitted_as_of_window(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("2"), valid_from=10))
        self.assertIn(d("2"), m.admitted_as_of(10))
        self.assertNotIn(d("2"), m.admitted_as_of(9))
        self.assertIn(d("2"), m.admitted_as_of(10**9))

    def test_supersede_keeps_bitemporal_history_honest(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("3"), valid_from=0))
        m.supersede(d("3"), superseded_by=d("4"), at=100)
        self.assertEqual(m.state_of(d("3")), AdmissionState.SUPERSEDED)
        self.assertIn(d("3"), m.admitted_as_of(99), "as-of before supersession must stay admitted")
        self.assertNotIn(d("3"), m.admitted_as_of(100), "as-of at supersession tick must not be admitted")
        with self.assertRaises(AbstainError):
            m.supersede(d("3"), superseded_by=d("5"), at=200)

    def test_revoke_bitemporal(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("5"), valid_from=0))
        m.revoke(d("5"), at=50)
        self.assertEqual(m.state_of(d("5")), AdmissionState.REVOKED)
        self.assertIn(d("5"), m.admitted_as_of(49))
        self.assertNotIn(d("5"), m.admitted_as_of(50))
        with self.assertRaises(AbstainError):
            m.revoke(d("5"), at=60)

    def test_admit_transition_from_pending_only(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("6"), state=AdmissionState.PENDING_REVIEW, valid_from=0))
        m.admit(d("6"), at=10)
        self.assertEqual(m.state_of(d("6")), AdmissionState.ADMITTED)
        self.assertNotIn(d("6"), m.admitted_as_of(9))
        self.assertIn(d("6"), m.admitted_as_of(10))
        with self.assertRaises(AbstainError):
            m.admit(d("6"), at=20)

    def test_admit_cannot_redefine_pending_window(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("8"), state=AdmissionState.PENDING_REVIEW, valid_from=100))
        with self.assertRaises(AbstainError):
            m.admit(d("8"), at=50)  # before the registered valid_from
        m2 = ReleaseManifest()
        m2.register(Source(digest=d("8"), state=AdmissionState.PENDING_REVIEW, valid_from=10, superseded_at=80))
        with self.assertRaises(AbstainError):
            m2.admit(d("8"), at=80)  # at the window end, not before it
        with self.assertRaises(AbstainError):
            m2.admit(d("8"), at=90)
        ok = m2.admit(d("8"), at=50)
        self.assertEqual(ok.valid_from, 50)
        self.assertIsNone(ok.superseded_at, "admission must not inherit the pending window end")
        self.assertIn(d("8"), m2.admitted_as_of(50))
        self.assertIn(d("8"), m2.admitted_as_of(10_000), "admitted life closes only via explicit supersede/revoke")

    def test_admit_requires_pending(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("7")))
        with self.assertRaises(AbstainError):
            m.admit(d("7"), at=1)

    def test_manifest_digest_deterministic_and_transition_sensitive(self):
        m1 = ReleaseManifest()
        m1.register(Source(digest=d("8")))
        m2 = ReleaseManifest()
        m2.register(Source(digest=d("8")))
        self.assertEqual(m1.digest(), m2.digest())
        before = m1.digest()
        m1.revoke(d("8"), at=5)
        self.assertNotEqual(m1.digest(), before)

    def test_manifest_record_is_plaintext_free(self):
        m = ReleaseManifest()
        m.register(Source(digest=d("9")))
        rec = m._sources[d("9")].record()
        blob = json.dumps(rec)
        for banned in ("text", "content", "body", "plaintext", "node"):
            self.assertNotIn(banned, blob)


class CalibrationTests(unittest.TestCase):
    def _rows(self):
        # 10 rows, two halves by value
        return [("r%d" % i, float(i), float(9 - i)) for i in range(10)]

    def test_disjoint_splits_enforced(self):
        with self.assertRaises(AbstainError):
            CalibrationSplits(calibration=(("a", 0.0, 0.0),), evaluation=(("a", 1.0, 1.0),))

    def test_unknown_calibration_id_refused(self):
        with self.assertRaises(AbstainError):
            build_disjoint_splits(self._rows(), ["r0", "missing"])

    def test_duplicate_row_id_refused(self):
        rows = self._rows() + [("r0", 5.0, 5.0)]
        with self.assertRaises(AbstainError):
            build_disjoint_splits(rows, ["r0"])

    def test_direct_splits_reject_intra_split_duplicates(self):
        with self.assertRaises(AbstainError):
            CalibrationSplits(
                calibration=(("a", 0.0, 0.0), ("a", 1.0, 1.0)),
                evaluation=(("b", 1.0, 1.0),),
            )
        with self.assertRaises(AbstainError):
            CalibrationSplits(
                calibration=(("a", 0.0, 0.0),),
                evaluation=(("b", 1.0, 1.0), ("b", 2.0, 2.0)),
            )

    def test_empty_calibration_refused(self):
        with self.assertRaises(AbstainError):
            CalibrationSplits(calibration=(), evaluation=self._rows())

    def test_disjoint_partition_covers_all_rows(self):
        splits = build_disjoint_splits(self._rows(), ["r0", "r2", "r4", "r6", "r8"])
        self.assertEqual(len(splits.calibration), 5)
        self.assertEqual(len(splits.evaluation), 5)
        self.assertEqual(
            {r[0] for r in splits.calibration} | {r[0] for r in splits.evaluation},
            {r[0] for r in self._rows()},
        )
        self.assertEqual({r[0] for r in splits.calibration} & {r[0] for r in splits.evaluation}, set())

    def test_conformal_threshold_known_values(self):
        scores = [0.0, 0.1, 0.2, 0.3, 0.4]
        # n=5, alpha=0.2: k = ceil(6*0.8) = 5 -> max
        self.assertAlmostEqual(conformal_threshold(scores, 0.2), 0.4)
        # alpha=0.5: k = ceil(6*0.5) = 3 -> 3rd order statistic
        self.assertAlmostEqual(conformal_threshold(scores, 0.5), 0.2)

    def test_conformal_threshold_fail_closed(self):
        with self.assertRaises(AbstainError):
            conformal_threshold([], 0.1)
        with self.assertRaises(AbstainError):
            conformal_threshold([0.1, 0.2], 0.0)
        with self.assertRaises(AbstainError):
            conformal_threshold([0.1, 0.2], 1.0)

    def test_alpha_allocation_splits_budget(self):
        a, c = allocate_alpha(0.1, 0.5)
        self.assertAlmostEqual(a, 0.05)
        self.assertAlmostEqual(c, 0.05)
        self.assertLessEqual(a + c, 0.1 + 1e-12)
        a2, c2 = allocate_alpha(0.1, 0.25)
        self.assertAlmostEqual(a2, 0.025)
        self.assertAlmostEqual(c2, 0.075)

    def test_alpha_allocation_rejects_degenerate_shares(self):
        for bad in (0.0, 1.0, -0.1, 1.5):
            with self.assertRaises(AbstainError):
                allocate_alpha(0.1, bad)
        for bad_total in (0.0, 1.0, -0.1):
            with self.assertRaises(AbstainError):
                allocate_alpha(bad_total, 0.5)

    def test_calibrate_uses_calibration_split_only(self):
        rows = self._rows()
        splits = build_disjoint_splits(rows, ["r0", "r2", "r4", "r6", "r8"])
        th = calibrate(splits, alpha_total=0.2, answerability_share=0.5)
        # calibration answerability scores are 0,2,4,6,8; alpha_a=0.1, n=5:
        # k = ceil(6*0.9) = 6 -> clamped to 5 -> max = 8.0
        self.assertAlmostEqual(th.answerability, 8.0)
        # citation scores are 9,7,5,3,1; alpha_c=0.1 -> max = 9.0
        self.assertAlmostEqual(th.citation, 9.0)
        self.assertEqual(th.n_calibration, 5)
        self.assertAlmostEqual(th.alpha_answerability + th.alpha_citation, 0.2)

    def test_calibration_is_deterministic(self):
        rows = self._rows()
        splits = build_disjoint_splits(rows, ["r1", "r3", "r5", "r7", "r9"])
        th1 = calibrate(splits, 0.2, 0.5)
        th2 = calibrate(splits, 0.2, 0.5)
        self.assertEqual(th1, th2)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.manifest = ReleaseManifest()
        self.manifest.register(Source(digest=d("a"), valid_from=0))
        self.manifest.register(Source(digest=d("b"), valid_from=0))
        self.manifest.register(Source(digest=d("c"), state=AdmissionState.PENDING_REVIEW, valid_from=0))
        self.splits = build_disjoint_splits(
            [("r%d" % i, float(i), float(i)) for i in range(10)],
            ["r0", "r1", "r2", "r3", "r4"],
        )
        self.thresholds = calibrate(self.splits, alpha_total=0.2)
        # alpha_a = alpha_c = 0.1, n=5 -> both thresholds = 4.0
        self.downstream = DownstreamIndex()
        self.gate = AbstainGate(self.manifest, self.thresholds, self.downstream)

    def _claims(self, *sources):
        return [Claim(claim_digest=d(ch), source_digest=d(s)) for ch, s in zip("def", sources)]

    def test_answer_when_all_gates_pass_and_claims_admitted(self):
        decision = self.gate.decide(self._claims("a", "b"), 1.0, 1.0, as_of=5)
        self.assertEqual(decision.action, GateAction.ANSWER)
        self.assertEqual(decision.reason, GateReason.OK_ANSWER)
        self.assertTrue(decision.answered)
        self.assertEqual(decision.claim_digests, tuple(sorted([d("d"), d("e")])))

    def test_answerability_gate_blocks(self):
        decision = self.gate.decide(self._claims("a"), 4.5, 0.0, as_of=5)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.GATE_ANSWERABILITY)

    def test_citation_gate_blocks(self):
        decision = self.gate.decide(self._claims("a"), 0.0, 4.5, as_of=5)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.GATE_CITATION)

    def test_threshold_boundary_is_inclusive(self):
        decision = self.gate.decide(self._claims("a"), 4.0, 4.0, as_of=5)
        self.assertEqual(decision.action, GateAction.ANSWER)

    def test_pending_source_routes_to_review(self):
        decision = self.gate.decide(self._claims("c"), 1.0, 1.0, as_of=5)
        self.assertEqual(decision.action, GateAction.REVIEW)
        self.assertEqual(decision.reason, GateReason.PENDING_SOURCE)

    def test_unknown_claim_source_abstains(self):
        claim = Claim(claim_digest=d("f"), source_digest=d("9"))
        decision = self.gate.decide([claim], 1.0, 1.0, as_of=5)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.UNKNOWN_SOURCE)

    def test_empty_claims_fail_closed(self):
        decision = self.gate.decide([], 1.0, 1.0, as_of=5)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.EMPTY_CLAIMS)
        self.assertFalse(decision.answered)

    def test_admitted_but_not_yet_valid_reports_not_yet_valid(self):
        self.manifest.register(Source(digest=d("f"), valid_from=100))
        decision = self.gate.decide(self._claims("a", "f"), 1.0, 1.0, as_of=5)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.NOT_YET_VALID)

    def test_admitted_window_expired_reports_window_expired(self):
        self.manifest.register(Source(digest=d("e"), valid_from=0, superseded_at=10))
        before = self.gate.decide(self._claims("a", "e"), 1.0, 1.0, as_of=5)
        self.assertEqual(before.action, GateAction.ANSWER)
        after = self.gate.decide(self._claims("a", "e"), 1.0, 1.0, as_of=15)
        self.assertEqual(after.action, GateAction.ABSTAIN)
        self.assertEqual(after.reason, GateReason.WINDOW_EXPIRED)

    def test_decision_record_binds_admitted_set(self):
        import second_brain.abstain as am
        decision = self.gate.decide(self._claims("a", "b"), 1.0, 1.0, as_of=5)
        self.assertEqual(decision.admitted_digest, am._sha256_hex(sorted(self.manifest.admitted_as_of(5))))
        self.assertEqual(decision.record()["admitted_digest"], decision.admitted_digest)
        # a later revocation must not change what the historical record bound
        self.manifest.revoke(d("a"), at=10)
        self.assertEqual(
            decision.admitted_digest,
            am._sha256_hex(sorted(self.manifest.admitted_as_of(5))),
        )
        self.assertNotEqual(
            decision.admitted_digest,
            am._sha256_hex(sorted(self.manifest.admitted_as_of(15))),
        )

    def test_revoked_source_abstains_after_propagation(self):
        self.manifest.revoke(d("a"), at=20)
        # downstream entry still references the revoked source -> stale first
        self.downstream.add("k1", d("a"), d("1"))
        decision = self.gate.decide(self._claims("a"), 1.0, 1.0, as_of=25)
        self.assertEqual(decision.reason, GateReason.STALE_DOWNSTREAM)
        # propagate the invalidation, then the claim itself must abstain
        self.downstream.invalidate_sources([d("a")])
        decision = self.gate.decide(self._claims("a"), 1.0, 1.0, as_of=25)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.REVOKED_SOURCE)

    def test_superseded_source_abstains_after_propagation(self):
        self.manifest.supersede(d("a"), d("b"), at=30)
        self.downstream.add("k2", d("a"), d("2"))
        decision = self.gate.decide(self._claims("a"), 1.0, 1.0, as_of=35)
        self.assertEqual(decision.reason, GateReason.STALE_DOWNSTREAM)
        self.downstream.invalidate_sources([d("a")])
        decision = self.gate.decide(self._claims("a"), 1.0, 1.0, as_of=35)
        self.assertEqual(decision.reason, GateReason.SUPERSEDED_SOURCE)

    def test_stale_downstream_outranks_score_gates(self):
        self.manifest.revoke(d("a"), at=20)
        self.downstream.add("k3", d("a"), d("3"))
        decision = self.gate.decide(self._claims("a"), 99.0, 99.0, as_of=25)
        self.assertEqual(decision.reason, GateReason.STALE_DOWNSTREAM)

    def test_revocation_allows_other_sources_to_answer_again(self):
        self.manifest.revoke(d("a"), at=20)
        removed = self.downstream.invalidate_sources([d("a")])
        self.assertEqual(removed, 0)  # nothing was indexed yet
        self.downstream.add("k4", d("b"), d("4"))
        decision = self.gate.decide(self._claims("b"), 1.0, 1.0, as_of=25)
        self.assertEqual(decision.action, GateAction.ANSWER)

    def test_as_of_window_miss_abstains(self):
        # source d('b') valid from tick 0 but superseded at 10 in this test
        self.manifest.supersede(d("b"), d("a"), at=10)
        decision = self.gate.decide(self._claims("b"), 1.0, 1.0, as_of=15)
        self.assertEqual(decision.reason, GateReason.SUPERSEDED_SOURCE)
        decision = self.gate.decide(self._claims("b"), 1.0, 1.0, as_of=9)
        self.assertEqual(decision.action, GateAction.ANSWER)

    def test_decision_record_is_plaintext_free_and_deterministic(self):
        c1 = self.gate.decide(self._claims("a", "b"), 1.0, 1.0, as_of=5)
        c2 = self.gate.decide(self._claims("a", "b"), 1.0, 1.0, as_of=5)
        self.assertEqual(c1.digest(), c2.digest())
        blob = json.dumps(c1.record())
        for banned in ("text", "content", "body", "plaintext", "claim_text", "node"):
            self.assertNotIn(banned, blob)
        self.assertEqual(c1.manifest_digest, self.manifest.digest())

    def test_invalid_inputs_fail_closed(self):
        with self.assertRaises(AbstainError):
            self.gate.decide(self._claims("a"), 1.0, 1.0, as_of=1.5)
        with self.assertRaises(AbstainError):
            self.gate.decide(self._claims("a"), float("nan"), 1.0, as_of=1)
        with self.assertRaises(AbstainError):
            self.gate.decide([Claim(claim_digest=d("d"), source_digest="short")], 1.0, 1.0, as_of=1)


class DownstreamIndexTests(unittest.TestCase):
    def test_add_and_invalidate(self):
        idx = DownstreamIndex()
        idx.add("k1", d("a"), d("1"))
        idx.add("k2", d("b"), d("2"))
        idx.add("k3", d("a"), d("3"))
        self.assertEqual(len(idx), 3)
        removed = idx.invalidate_sources([d("a")])
        self.assertEqual(removed, 2)
        self.assertEqual(len(idx), 1)
        self.assertEqual(idx.entries()[0].key, "k2")

    def test_duplicate_key_refused(self):
        idx = DownstreamIndex()
        idx.add("k1", d("a"), d("1"))
        with self.assertRaises(AbstainError):
            idx.add("k1", d("a"), d("2"))

    def test_stale_digests_report_unadmitted_sources(self):
        idx = DownstreamIndex()
        idx.add("k1", d("a"), d("1"))
        idx.add("k2", d("b"), d("2"))
        self.assertEqual(idx.stale_digests(frozenset([d("a")])), frozenset([d("b")]))
        self.assertEqual(idx.stale_digests(frozenset([d("a"), d("b")])), frozenset())

    def test_bad_entry_digests_refused(self):
        idx = DownstreamIndex()
        with self.assertRaises(AbstainError):
            idx.add("k", "short", d("1"))
        with self.assertRaises(AbstainError):
            idx.add("k", d("a"), "nothex")


class ReviewLedgerTests(unittest.TestCase):
    def _ledger_with_approved_subject(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        ledger.approve(d("a"), "alice")
        ledger.approve(d("a"), "bob")
        return ledger

    def test_open_and_duplicate_refused(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        with self.assertRaises(ReviewError):
            ledger.open(d("a"))

    def test_single_approval_cannot_resolve(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        ledger.approve(d("a"), "alice")
        self.assertEqual(ledger.status(d("a")), ReviewStatus.OPEN)
        with self.assertRaises(ReviewError):
            ledger.resolve(d("a"))

    def test_two_person_rule_distinct_approvers_required(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        ledger.approve(d("a"), "alice")
        with self.assertRaises(ReviewError):
            ledger.approve(d("a"), "alice")
        self.assertEqual(ledger.approvers(d("a")), frozenset(["alice"]))

    def test_dual_approval_resolves_admit_true(self):
        ledger = self._ledger_with_approved_subject()
        self.assertEqual(ledger.status(d("a")), ReviewStatus.APPROVED)
        resolution = ledger.resolve(d("a"))
        self.assertTrue(resolution.admit)
        self.assertEqual(resolution.subject, d("a"))
        self.assertEqual(ledger.status(d("a")), ReviewStatus.RESOLVED_APPROVED)
        self.assertTrue(ledger.status(d("a")).terminal)

    def test_rejection_resolves_admit_false(self):
        ledger = ReviewLedger()
        ledger.open(d("b"))
        ledger.approve(d("b"), "alice")
        ledger.reject(d("b"), "carol")
        self.assertEqual(ledger.status(d("b")), ReviewStatus.REJECTED)
        resolution = ledger.resolve(d("b"))
        self.assertFalse(resolution.admit)

    def test_terminal_subjects_are_frozen(self):
        ledger = self._ledger_with_approved_subject()
        ledger.resolve(d("a"))
        with self.assertRaises(ReviewError):
            ledger.approve(d("a"), "carol")
        with self.assertRaises(ReviewError):
            ledger.reject(d("a"), "carol")
        with self.assertRaises(ReviewError):
            ledger.resolve(d("a"))

    def test_chain_verifies_and_head_binding(self):
        ledger = self._ledger_with_approved_subject()
        head = ledger.head()
        ok, why = ledger.verify_chain(expected_head=head)
        self.assertTrue(ok, why)
        ok, _ = ledger.verify_chain()
        self.assertTrue(ok)

    def test_tamper_detected(self):
        ledger = self._ledger_with_approved_subject()
        event = ledger._events[2]  # an APPROVE event
        object.__setattr__(event, "actor", "mallory")
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("tampered payload", why)

    def test_reorder_detected(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        ledger.open(d("b"))
        ledger.approve(d("a"), "alice")
        events = ledger._events
        events[1], events[2] = events[2], events[1]
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)

    def test_truncation_detected_against_bound_head(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        ledger.approve(d("a"), "alice")
        ledger.approve(d("a"), "bob")
        head = ledger.head()
        ledger._events.pop()
        ok, why = ledger.verify_chain(expected_head=head)
        self.assertFalse(ok)
        self.assertIn("truncated or extended", why)
        # the semantic replay also catches this truncation: the recorded
        # APPROVED status disagrees with a 1-approver event stream
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)

    def test_semantic_replay_mismatch_detected(self):
        ledger = self._ledger_with_approved_subject()
        ledger._status[d("a")] = ReviewStatus.REJECTED  # out-of-band mutation
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("semantic replay mismatch", why)

    def test_genesis_head(self):
        ledger = ReviewLedger()
        self.assertEqual(ledger.head(), GENESIS_PREV)
        ok, _ = ledger.verify_chain(expected_head=GENESIS_PREV)
        self.assertTrue(ok)

    def test_subject_digests_only(self):
        ledger = ReviewLedger()
        with self.assertRaises(ReviewError):
            ledger.open("not-a-digest")


class RiskCoverageTests(unittest.TestCase):
    def test_selective_risk_mean_over_answered(self):
        self.assertAlmostEqual(selective_risk([0.0, 0.5, 1.0]), 0.5)
        self.assertAlmostEqual(selective_risk([1, 1]), 1.0)

    def test_selective_risk_fail_closed_on_empty(self):
        with self.assertRaises(RiskCoverageError):
            selective_risk([])

    def test_loss_bounds_enforced(self):
        for bad in (-0.1, 1.1, 2.0):
            with self.assertRaises(RiskCoverageError):
                selective_risk([bad])

    def test_coverage(self):
        self.assertAlmostEqual(coverage(7, 10), 0.7)
        self.assertAlmostEqual(coverage(0, 10), 0.0)
        self.assertAlmostEqual(coverage(10, 10), 1.0)
        with self.assertRaises(RiskCoverageError):
            coverage(11, 10)
        with self.assertRaises(RiskCoverageError):
            coverage(1, 0)

    def test_upper_bound_matches_hoeffding_formula(self):
        losses = [0.0, 0.0, 1.0, 1.0]
        delta = 0.05
        expected = min(1.0, 0.5 + math.sqrt(math.log(1.0 / delta) / (2.0 * 4)))
        self.assertAlmostEqual(selective_risk_upper_bound(losses, delta), expected)

    def test_upper_bound_clips_to_one(self):
        self.assertEqual(selective_risk_upper_bound([1.0, 1.0, 1.0], 0.5), 1.0)

    def test_upper_bound_monotone_in_n_and_delta(self):
        losses_10 = [0.5] * 10
        losses_100 = [0.5] * 100
        b10 = selective_risk_upper_bound(losses_10, 0.05)
        b100 = selective_risk_upper_bound(losses_100, 0.05)
        self.assertLess(b100, b10)
        self.assertLess(
            selective_risk_upper_bound(losses_10, 0.05),
            selective_risk_upper_bound(losses_10, 0.001),
        )

    def test_upper_bound_fail_closed(self):
        with self.assertRaises(RiskCoverageError):
            selective_risk_upper_bound([], 0.05)
        with self.assertRaises(RiskCoverageError):
            selective_risk_upper_bound([0.5], 1.0)
        with self.assertRaises(RiskCoverageError):
            selective_risk_upper_bound([0.5], 0.0)

    def test_noninferiority_at_fixed_revisions(self):
        self.assertTrue(is_noninferior(0.30, 0.32))
        self.assertTrue(is_noninferior(0.32, 0.30, margin=0.02))
        self.assertFalse(is_noninferior(0.32, 0.30, margin=0.01))
        self.assertFalse(is_noninferior(0.31, 0.30))
        with self.assertRaises(RiskCoverageError):
            is_noninferior(float("nan"), 0.3)

    def test_report_binds_verdict_to_upper_bound(self):
        losses = [0.0, 0.0, 0.0, 1.0]
        report = risk_coverage_report(losses, n_total=10, delta=0.05, risk_baseline=0.4)
        self.assertEqual(report["n_answered"], 4)
        self.assertAlmostEqual(report["coverage"], 0.4)
        self.assertAlmostEqual(report["selective_risk"], 0.25)
        self.assertAlmostEqual(
            report["selective_risk_upper_bound"],
            selective_risk_upper_bound(losses, 0.05),
        )
        # conservative verdict: at n=4 the Hoeffding bound exceeds baseline
        self.assertFalse(report["noninferior"])
        # at n=100 with the same empirical risk, the bound tightens below it
        big = [0.0] * 75 + [1.0] * 25
        report = risk_coverage_report(big, n_total=100, delta=0.05, risk_baseline=0.4)
        self.assertAlmostEqual(report["selective_risk"], 0.25)
        self.assertTrue(report["noninferior"])

    def test_report_fails_closed_on_zero_coverage(self):
        with self.assertRaises(RiskCoverageError):
            risk_coverage_report([], n_total=10, delta=0.05, risk_baseline=0.9)


class IntegrationTests(unittest.TestCase):
    def test_review_resolution_feeds_admission_then_gate_answers(self):
        manifest = ReleaseManifest()
        manifest.register(Source(digest=d("c"), state=AdmissionState.PENDING_REVIEW, valid_from=0))
        ledger = ReviewLedger()
        ledger.open(d("c"), payload_digest=d("e"))
        ledger.approve(d("c"), "alice")
        ledger.approve(d("c"), "bob")
        resolution = ledger.resolve(d("c"))
        self.assertTrue(resolution.admit)
        ok, why = ledger.verify_chain(expected_head=ledger.head())
        self.assertTrue(ok, why)
        manifest.admit(resolution.subject, at=10)
        splits = build_disjoint_splits(
            [("r%d" % i, float(i), float(i)) for i in range(10)],
            ["r0", "r1", "r2", "r3", "r4"],
        )
        gate = AbstainGate(manifest, calibrate(splits, 0.2))
        decision = gate.decide([Claim(d("d"), d("c"))], 1.0, 1.0, as_of=10)
        self.assertEqual(decision.action, GateAction.ANSWER)
        # before the admission tick, the source is ADMITTED but not yet
        # valid as-of 9: fail-closed abstain, not a speculative answer
        decision = gate.decide([Claim(d("d"), d("c"))], 1.0, 1.0, as_of=9)
        self.assertEqual(decision.action, GateAction.ABSTAIN)
        self.assertEqual(decision.reason, GateReason.NOT_YET_VALID)

    def test_end_to_end_revocation_pipeline(self):
        manifest = ReleaseManifest()
        manifest.register(Source(digest=d("a"), valid_from=0))
        downstream = DownstreamIndex()
        downstream.add("cache:1", d("a"), d("1"))
        splits = build_disjoint_splits(
            [("r%d" % i, float(i), float(i)) for i in range(10)],
            ["r0", "r1", "r2", "r3", "r4"],
        )
        gate = AbstainGate(manifest, calibrate(splits, 0.2), downstream)
        self.assertEqual(
            gate.decide([Claim(d("d"), d("a"))], 1.0, 1.0, as_of=5).action,
            GateAction.ANSWER,
        )
        manifest.revoke(d("a"), at=10)
        blocked = gate.decide([Claim(d("d"), d("a"))], 1.0, 1.0, as_of=15)
        self.assertEqual(blocked.reason, GateReason.STALE_DOWNSTREAM)
        removed = downstream.invalidate_sources([d("a")])
        self.assertEqual(removed, 1)
        after = gate.decide([Claim(d("d"), d("a"))], 1.0, 1.0, as_of=15)
        self.assertEqual(after.action, GateAction.ABSTAIN)
        self.assertEqual(after.reason, GateReason.REVOKED_SOURCE)


class ForgeryDetectionTests(unittest.TestCase):
    """v2 hardening: hash-consistent forgeries the public API would refuse."""

    def _forged(self):
        """Fresh ledger with an OPEN subject."""
        ledger = ReviewLedger()
        ledger.open(d("a"))
        return ledger

    def test_forged_approve_on_rejected_detected(self):
        ledger = ReviewLedger()
        ledger.open(d("b"))
        ledger.reject(d("b"), "carol")
        # fully consistent forgery: valid hash AND recorded approvers updated
        ledger._append("APPROVE", d("b"), "dana", None)
        ledger._approvers[d("b")].append("dana")
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("already-rejected", why)

    def test_forged_event_after_resolve_detected(self):
        ledger = ReviewLedger()
        ledger.open(d("c"))
        ledger.approve(d("c"), "alice")
        ledger.approve(d("c"), "bob")
        ledger.resolve(d("c"))
        ledger._append("APPROVE", d("c"), "carol", None)
        ledger._approvers[d("c")].append("carol")
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("terminal", why)

    def test_forged_gapped_seq_detected(self):
        # rebuild the whole chain with a skipped sequence number, keeping
        # hashes, statuses, and approvers fully consistent
        import second_brain.review_state as rs
        subj = d("g")
        p0 = {"seq": 0, "kind": "OPEN", "subject": subj}
        e0 = rs.ReviewEvent(
            seq=0, kind="OPEN", subject=subj, actor=None, payload_digest=None,
            prev=rs.GENESIS_PREV, event_hash=rs._event_hash(rs.GENESIS_PREV, p0),
        )
        p1 = {"seq": 2, "kind": "APPROVE", "subject": subj, "actor": "alice"}
        e1 = rs.ReviewEvent(
            seq=2, kind="APPROVE", subject=subj, actor="alice", payload_digest=None,
            prev=e0.event_hash, event_hash=rs._event_hash(e0.event_hash, p1),
        )
        ledger = ReviewLedger()
        ledger._events = [e0, e1]
        ledger._status = {subj: rs.ReviewStatus.OPEN}
        ledger._approvers = {subj: ["alice"]}
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("not the event index", why)

    def test_truncated_nonstatus_suffix_detected_without_bound_head(self):
        ledger = ReviewLedger()
        ledger.open(d("e"))
        ledger.approve(d("e"), "alice")  # still OPEN: status unchanged
        ledger._events.pop()  # truncate the status-neutral suffix event
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("approvers disagree", why)

    def test_truncated_reject_suffix_detected_without_bound_head(self):
        ledger = ReviewLedger()
        ledger.open(d("a"))
        ledger.reject(d("a"), "carol")
        ledger.reject(d("a"), "mallory")  # double rejection: legal, status unchanged
        ledger._events.pop()  # truncate the status-neutral rejection event
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("rejections disagree", why)

    def test_forged_reject_after_dual_approval_detected(self):
        ledger = ReviewLedger()
        ledger.open(d("b"))
        ledger.approve(d("b"), "alice")
        ledger.approve(d("b"), "bob")  # APPROVED
        # fully consistent forgery: valid hash AND recorded rejection updated
        ledger._append("REJECT", d("b"), "mallory", None)
        ledger._rejections[d("b")].append("mallory")
        ok, why = ledger.verify_chain()
        self.assertFalse(ok)
        self.assertIn("approved subject", why)

    def test_reject_after_dual_approval_refused(self):
        ledger = ReviewLedger()
        ledger.open(d("c"))
        ledger.approve(d("c"), "alice")
        ledger.approve(d("c"), "bob")
        with self.assertRaises(ReviewError):
            ledger.reject(d("c"), "mallory")
        self.assertEqual(ledger.status(d("c")), ReviewStatus.APPROVED)
        ok, why = ledger.verify_chain()
        self.assertTrue(ok, why)


if __name__ == "__main__":
    unittest.main()
