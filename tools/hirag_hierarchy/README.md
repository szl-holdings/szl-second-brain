# HIRAG "H" layer: offline hierarchical-retrieval prototype

**Status: OFFLINE PROTOTYPE / PROPOSAL.** Not imported by any served route and not in the
Space payload (`publishing/space-payload.manifest.json` is unchanged). No model, no
network, no training.

docs/HIRAG.md lists the H layer (hierarchical retrieval) as **ROADMAP**: the served index
is flat and every corpus admission node is level 0 with no `derived_from` edge. This tool
fills that gap for offline measurement only:

| Level | governed-grounded-sft-v1 | Second Brain public projection |
|---|---|---|
| L2 group | top-level directory of the source path | `source` lane (doc / formula / ingest / invariant) |
| L1 document | source file path | `source:sourceId` |
| L0 leaf | one CONTEXT unit (`path § section`) | one chunk (row id) |

Traversal is coarse to fine: score L2 groups, keep `beam_l2`; score L1 documents inside
them, keep `beam_l1`; score L0 leaves inside those. Term weighting is the same BM25-like
formula as `second_brain.retrieve`. The grouping is **structural metadata**, not generated
RAPTOR summaries, and hierarchy parents are **never** written as `derived_from` edges.

Admission is delegated unchanged to `second_brain.hirag.HIRAG`. With no trust anchor and
no owner-declared licences it refuses every node (fail closed).

## Run the grounded retrieval eval

Download the three splits of `SZLHOLDINGS/governed-grounded-sft-v1` at revision
`8e466f849954a971a138ead89e49b5f9558f8c39` into one directory, then:

```bash
python tools/hirag_hierarchy/run_grounded_eval.py --data-dir <dir> --beam-l2 3 --beam-l1 10
```

The runner verifies each split's sha256 against the pinned manifest values and refuses on
mismatch. Gold for each held-out question is the unit the **question** asks about (for
ABSTAIN rows the paired CONTEXT is a distractor).

## Local result (box run, Dec 3 2026, about 8:27 PM ET; lexical retrieval only)

Corpus: 3,685 units, 935 files, 52 top-level directories. Queries: 684 held-out, all 684
gold units resolved uniquely.

| Arm | Recall@1 | Recall@5 | Recall@10 | MRR@10 | leaves scored / query |
|---|---|---|---|---|---|
| flat lexical | 0.7763 | 0.9868 | 1.0000 | 0.8650 | 3,685 |
| hierarchical, beams 3 / 10 | 0.7602 | 0.9635 | 0.9766 | 0.8460 | 91.2 |
| hierarchical, beams 10 / 40 | 0.7763 | 0.9868 | 1.0000 | 0.8650 | 340.8 |

Reading: on this corpus the structural hierarchy does not beat the flat index. With narrow
beams it scores about 40x fewer leaves but loses 2.3 points of Recall@10; with wide beams
it matches flat while scoring about 11x fewer leaves. This matches the HIRAG doc's own
caution that graph/hierarchy retrieval can lose to simpler retrieval. No quality claim.
