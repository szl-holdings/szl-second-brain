#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline retrieval eval: flat lexical vs hierarchical coarse-to-fine.

Corpus : distinct CONTEXT units of SZLHOLDINGS/governed-grounded-sft-v1
         (train + validation + heldout splits; revision and sha256 are pinned
         on the command line and verified before anything is scored).
Queries: the heldout split's questions; gold = the unit the question asks about.

Reports Recall@1/5/10 and MRR@10 for the flat baseline and for the hierarchical
traversal, split by gate_mode (ANSWER / ABSTAIN) and item_type, plus the HIRAG
admission outcome for the top-k of each arm under the gate's fail-closed
defaults. This is a software measurement of lexical retrieval on one estate
corpus. It is not a model evaluation, not a training result and not a quality
claim about HIRAG.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.hirag_hierarchy.hierarchical_retrieval import (
    SCHEMA, HierarchicalIndex, governed_grounded_queries, governed_grounded_units)

PINNED = {
    "dataset": "SZLHOLDINGS/governed-grounded-sft-v1",
    "revision": "8e466f849954a971a138ead89e49b5f9558f8c39",
    "train.jsonl": "ec5eaf2630c8a9809524b21bfc48fccf18d01673700511df691b4728a544743f",
    "validation.jsonl": "64395cd3847f2539f8e262f3a24a2c58426cfc89c87e46dfb2948c6c46b62673",
    "heldout.jsonl": "d683da5c43e6afa33d444a0311c4238ed5e350782da36e941813e207e08a9461",
}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def metrics(ranks: list[int | None]) -> dict[str, float]:
    n = len(ranks) or 1
    return {
        "n": len(ranks),
        "recall@1": round(sum(1 for r in ranks if r is not None and r <= 1) / n, 4),
        "recall@5": round(sum(1 for r in ranks if r is not None and r <= 5) / n, 4),
        "recall@10": round(sum(1 for r in ranks if r is not None and r <= 10) / n, 4),
        "mrr@10": round(sum(1.0 / r for r in ranks if r is not None and r <= 10) / n, 4),
    }


def rank_of(ranked: list[str], gold: list[str]) -> int | None:
    for i, lid in enumerate(ranked, 1):
        if lid in gold:
            return i
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, help="dir with train.jsonl, validation.jsonl, heldout.jsonl")
    ap.add_argument("--beam-l2", type=int, default=3)
    ap.add_argument("--beam-l1", type=int, default=10)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    d = Path(a.data_dir)
    digests = {name: sha256_file(d / name) for name in ("train.jsonl", "validation.jsonl", "heldout.jsonl")}
    mismatch = {n: h for n, h in digests.items() if h != PINNED[n]}
    if mismatch:
        print(json.dumps({"error": "DATASET_DIGEST_MISMATCH", "mismatch": mismatch}), file=sys.stderr)
        return 2
    units = governed_grounded_units([str(d / "train.jsonl"), str(d / "validation.jsonl"),
                                     str(d / "heldout.jsonl")])
    index = HierarchicalIndex.build(units.values())
    queries = governed_grounded_queries(str(d / "heldout.jsonl"), units)
    resolved = [q for q in queries if len(q["gold"]) == 1]
    unresolved = [q["id"] for q in queries if len(q["gold"]) != 1]

    arms = {"flat": [], "hierarchical": []}
    groups: dict[str, dict[str, list]] = defaultdict(lambda: {"flat": [], "hierarchical": []})
    leaves_scored = []
    top_for_admission = {"flat": [], "hierarchical": []}
    for q in resolved:
        flat = index.flat_rank(q["question"], k=a.k)
        hier = index.hierarchical_rank(q["question"], k=a.k, beam_l2=a.beam_l2, beam_l1=a.beam_l1)
        leaves_scored.append(hier["traversal"]["leaves_scored"])
        rf, rh = rank_of(flat, q["gold"]), rank_of(hier["ranked"], q["gold"])
        arms["flat"].append(rf)
        arms["hierarchical"].append(rh)
        for key in (f"gate_mode={q['gate_mode']}", f"item_type={q['item_type']}"):
            groups[key]["flat"].append(rf)
            groups[key]["hierarchical"].append(rh)
        top_for_admission["flat"].append(flat[:5])
        top_for_admission["hierarchical"].append(hier["ranked"][:5])

    admission = {}
    for arm, tops in top_for_admission.items():
        verdicts: Counter = Counter()
        for top in tops:
            run = index.admit_ranked(top)["admission"]
            verdicts.update(r["verdict"] for r in run["receipts"])
        admission[arm] = dict(verdicts)

    receipt = {
        "schema": SCHEMA,
        "kind": "OFFLINE_RETRIEVAL_EVAL",
        "dataset": PINNED,
        "file_sha256_verified": digests,
        "corpus": index.stats(),
        "queries": {"heldout_rows": len(queries), "gold_resolved_unique": len(resolved),
                    "gold_unresolved": len(unresolved)},
        "beams": {"beam_l2": a.beam_l2, "beam_l1": a.beam_l1},
        "k": a.k,
        "results": {arm: metrics(r) for arm, r in arms.items()},
        "by_group": {g: {arm: metrics(r) for arm, r in arms_.items()} for g, arms_ in sorted(groups.items())},
        "hierarchical_leaves_scored_mean": round(sum(leaves_scored) / max(len(leaves_scored), 1), 1),
        "admission_topk5_fail_closed_defaults": admission,
        "honesty": [
            "Lexical retrieval only; rank is overlap, never answer correctness.",
            "Structural hierarchy (directory > file > section); no generated summaries.",
            "No model, no training, no network. Not a HIRAG quality claim.",
            "Admission uses the existing HIRAG gate unchanged; without a trust anchor and owner-declared licences it refuses (fail closed).",
        ],
    }
    text = json.dumps(receipt, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
