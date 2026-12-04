#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tests for the offline HIRAG "H"-layer prototype (tools/hirag_hierarchy)."""
import json
import sys
import unittest

sys.path.insert(0, ".")
from tools.hirag_hierarchy.hierarchical_retrieval import (
    HierarchicalIndex, HierarchyError, Leaf, governed_grounded_queries,
    governed_grounded_units, second_brain_leaves, tokenize)


def _leaf(i, text, l1, l2, title=""):
    return Leaf(leaf_id=i, text=text, l1=l1, l2=l2, title=title)


class TestTokenizer(unittest.TestCase):
    def test_path_pieces(self):
        toks = tokenize("docs/operations/series-a_public.md")
        self.assertIn("docs/operations/series-a_public.md", toks)
        for piece in ("docs", "operations", "series", "public", "md"):
            self.assertIn(piece, toks)


class TestHierarchy(unittest.TestCase):
    def setUp(self):
        self.leaves = [
            _leaf("a1", "alpha receipt chain checkpoint", "docs/a.md", "docs"),
            _leaf("a2", "alpha governance doctrine labels", "docs/a.md", "docs"),
            _leaf("b1", "beta lean theorem lambda aggregator", "proofs/b.lean", "proofs"),
            _leaf("c1", "gamma salad training receipt", "train/c.md", "train"),
        ]
        self.idx = HierarchicalIndex.build(self.leaves)

    def test_stats(self):
        self.assertEqual(self.idx.stats(), {"leaves": 4, "l1_documents": 3, "l2_groups": 3})

    def test_duplicate_and_missing_parents_refused(self):
        with self.assertRaises(HierarchyError):
            HierarchicalIndex.build(self.leaves + [self.leaves[0]])
        with self.assertRaises(HierarchyError):
            HierarchicalIndex.build([_leaf("x", "t", "", "docs")])
        with self.assertRaises(HierarchyError):
            HierarchicalIndex.build([])

    def test_empty_query_refused(self):
        with self.assertRaises(HierarchyError):
            self.idx.flat_rank("   ")

    def test_flat_finds_gold(self):
        self.assertEqual(self.idx.flat_rank("lean theorem lambda", k=1), ["b1"])

    def test_hierarchical_with_full_beams_equals_flat(self):
        for q in ("alpha receipt", "lean theorem", "salad training", "doctrine labels"):
            flat = self.idx.flat_rank(q, k=4)
            hier = self.idx.hierarchical_rank(q, k=4, beam_l2=99, beam_l1=99)["ranked"]
            self.assertEqual(flat, hier, q)

    def test_hierarchical_reports_traversal(self):
        r = self.idx.hierarchical_rank("gamma salad", k=2, beam_l2=1, beam_l1=1)
        self.assertEqual(r["ranked"][0], "c1")
        self.assertEqual(r["traversal"]["l2_groups"], ["train"])
        self.assertLessEqual(r["traversal"]["leaves_scored"], r["traversal"]["leaves_total"])

    def test_admission_fail_closed_without_anchor(self):
        ranked = self.idx.flat_rank("alpha receipt", k=2)
        out = self.idx.admit_ranked(ranked)
        run = out["admission"]
        self.assertEqual(run["admitted"], [])
        self.assertTrue(all(r["verdict"] == "NO_GO" for r in run["receipts"]))
        # hierarchy parents are never written as provenance edges
        self.assertTrue(all(r["evidence_chain"] == [r["node_id"]] for r in run["receipts"]))


class TestLoaders(unittest.TestCase):
    def test_second_brain_leaves(self):
        rows = [{"id": "doc:x:0000", "source": "doc", "sourceId": "x.md", "title": "T", "text": "body"}]
        leaves = second_brain_leaves(rows)
        self.assertEqual((leaves[0].l1, leaves[0].l2), ("doc:x.md", "doc"))

    def _row(self, rid, header, ctx, question, mode="ANSWER", itype="section"):
        return {"id": rid, "gate_mode": mode, "item_type": itype,
                "messages": [{"role": "system", "content": "s"},
                             {"role": "user", "content": f"CONTEXT\n[source: {header}]\n{ctx}\n\nQUESTION\n{question}"},
                             {"role": "assistant", "content": mode}]}

    def test_governed_grounded_gold_is_asked_section(self):
        import tempfile
        from pathlib import Path
        rows = [
            self._row("r1", "a11oy@02fe789:docs/a.md § A > One", "one text",
                      'What does the section "A > One" of docs/a.md say?'),
            self._row("r2", "a11oy@02fe789:docs/a.md § A > Two", "two text",
                      'What does the section "A > One" of docs/a.md say?', mode="ABSTAIN"),
            self._row("r3", "a11oy@02fe789:p/b.lean § lem_x", "lemma lem_x : True := trivial",
                      "State the Lean declaration `lem_x` from p/b.lean exactly as written, up to `:=`.",
                      itype="lean"),
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "h.jsonl"
            p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            units = governed_grounded_units([str(p)])
            self.assertEqual(len(units), 3)
            qs = governed_grounded_queries(str(p), units)
        self.assertEqual(qs[0]["gold"], ["a11oy@02fe789:docs/a.md § A > One"])
        # ABSTAIN row: gold is the asked section, not the paired distractor context
        self.assertEqual(qs[1]["gold"], ["a11oy@02fe789:docs/a.md § A > One"])
        self.assertEqual(qs[2]["gold"], ["a11oy@02fe789:p/b.lean § lem_x"])
        self.assertEqual(units["a11oy@02fe789:p/b.lean § lem_x"].l2, "p")


if __name__ == "__main__":
    unittest.main()
