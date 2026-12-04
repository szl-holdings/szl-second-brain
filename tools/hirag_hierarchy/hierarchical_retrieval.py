#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline prototype of the HIRAG "H" layer: hierarchical lexical retrieval.

docs/HIRAG.md marks the H layer (hierarchical retrieval, RAPTOR/GraphRAG style)
as ROADMAP in this repository: "Nothing here builds or traverses that hierarchy
today: the served index is a flat lexical index". This tool builds a
STRUCTURAL hierarchy over already-admitted rows and traverses it coarse to fine:

    L2 group   = corpus lane            (Second Brain `source`)      | top-level directory
    L1 group   = source document        (Second Brain `sourceId`)    | source file path
    L0 leaf    = chunk / section unit   (row id)                     | `path § section`

The grouping is structural metadata that the rows already carry. It is NOT a
generated summary tree (no RAPTOR-style abstractive summaries are built), and it
is NOT a provenance claim: hierarchy parents are containers, never `derived_from`
evidence edges in the HIRAG ProvenanceDAG.

Ranking uses the same BM25-like term weighting as ``second_brain.retrieve``
(``tf / (tf + 1.2)`` with ``log((N + 1) / (1 + df)) + 1`` idf), computed at each
level over that level's own documents. Traversal: score L2 groups, keep the top
``beam_l2``; score L1 documents inside them, keep the top ``beam_l1``; score L0
leaves inside those documents. ``flat_rank`` scores every leaf directly and is
the baseline the hierarchy is compared against.

Admission is delegated unchanged to the existing HIRAG gate. With no trust
anchor and no owner-declared licences the gate refuses every node (fail closed);
this tool reports that, it never relaxes it.

Honesty contract:
  * Offline only. Not imported by any served route, not in the Space payload.
  * No model, no network, no training, no embeddings.
  * A rank is lexical overlap, never correctness. No quality-improvement claim.
  * ``derived_from`` is never written by this module.

SPDX-License-Identifier: Apache-2.0
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

SCHEMA = "szl.hirag.hierarchical-retrieval-prototype/v1"
K1 = 1.2  # same tf saturation as second_brain.retrieve.search_candidates

TOKEN = re.compile(r"[a-z0-9λ_./-]+", re.I)
STOP = {
    "the", "is", "a", "an", "of", "and", "or", "to", "in", "for", "on", "at",
    "by", "as", "what", "which", "who", "how", "why", "does", "did", "are",
    "was", "be", "it", "this", "that", "with", "from", "into", "over", "not",
}

MAX_LEAVES = 100_000
MAX_QUERY_CHARS = 4_000


class HierarchyError(ValueError):
    """Malformed input; the prototype refuses rather than guessing."""


def tokenize(text: str) -> list[str]:
    """Word tokens plus path/identifier pieces (``docs/a_b.md`` -> docs, a, b, md)."""
    out: list[str] = []
    for raw in TOKEN.findall(text or ""):
        tok = raw.lower().strip("./-_")
        if not tok:
            continue
        pieces = [tok] + [p for p in re.split(r"[./_-]+", tok) if p and p != tok]
        for p in pieces:
            if len(p) > 1 and p not in STOP:
                out.append(p)
    return out


@dataclass(frozen=True)
class Leaf:
    leaf_id: str
    text: str
    l1: str            # document (source file / sourceId)
    l2: str            # group (lane / top-level directory)
    title: str = ""


class _BM25:
    """BM25-like scorer over a fixed set of documents (same weighting as retrieve.py)."""

    def __init__(self, docs: Mapping[str, str]) -> None:
        self.tf: dict[str, Counter] = {}
        self.df: Counter = Counter()
        for doc_id, text in docs.items():
            tf = Counter(tokenize(text))
            self.tf[doc_id] = tf
            self.df.update(tf.keys())
        self.n = len(self.tf)

    def score(self, query: str) -> dict[str, float]:
        q = Counter(tokenize(query))
        scores: dict[str, float] = {}
        for doc_id, tf in self.tf.items():
            s = 0.0
            for term, qf in q.items():
                f = tf.get(term, 0)
                if f:
                    idf = math.log((self.n + 1) / (1 + self.df.get(term, 0))) + 1.0
                    s += (f / (f + K1)) * idf * qf
            if s > 0:
                scores[doc_id] = s
        return scores


def _top(scores: Mapping[str, float], beam: int, order: Mapping[str, int]) -> list[str]:
    if beam < 1:
        raise HierarchyError("beam must be >= 1")
    ranked = sorted(scores, key=lambda d: (-scores[d], order.get(d, 0), d))
    return ranked[:beam]


@dataclass
class HierarchicalIndex:
    leaves: dict[str, Leaf] = field(default_factory=dict)
    _order: dict[str, int] = field(default_factory=dict)
    _leaf_bm25: _BM25 | None = None
    _l1_bm25: _BM25 | None = None
    _l2_bm25: _BM25 | None = None
    _l1_children: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    _l2_children: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    @classmethod
    def build(cls, leaves: Iterable[Leaf]) -> "HierarchicalIndex":
        idx = cls()
        for i, leaf in enumerate(leaves):
            if not isinstance(leaf, Leaf) or not leaf.leaf_id:
                raise HierarchyError("leaf must be a Leaf with a non-empty leaf_id")
            if leaf.leaf_id in idx.leaves:
                raise HierarchyError(f"duplicate leaf_id {leaf.leaf_id}")
            if not leaf.l1 or not leaf.l2:
                raise HierarchyError(f"leaf {leaf.leaf_id} lacks hierarchy parents")
            if len(idx.leaves) >= MAX_LEAVES:
                raise HierarchyError("too many leaves")
            idx.leaves[leaf.leaf_id] = leaf
            idx._order[leaf.leaf_id] = i
            idx._l1_children[leaf.l1].append(leaf.leaf_id)
            idx._l2_children[leaf.l2].add(leaf.l1)
        if not idx.leaves:
            raise HierarchyError("empty corpus")
        # Parent documents are the concatenation of their children plus the
        # parent locator itself (path / sourceId), so a query naming a file can
        # reach that file at the coarse level. Structural only.
        l1_docs = {l1: l1 + "\n" + "\n".join(idx.leaves[c].title + "\n" + idx.leaves[c].text
                                             for c in children)
                   for l1, children in idx._l1_children.items()}
        l2_docs = {l2: l2 + "\n" + "\n".join(l1_docs[c] for c in sorted(children))
                   for l2, children in idx._l2_children.items()}
        idx._leaf_bm25 = _BM25({lid: leaf.title + "\n" + leaf.text + "\n" + leaf.l1
                                for lid, leaf in idx.leaves.items()})
        idx._l1_bm25 = _BM25(l1_docs)
        idx._l2_bm25 = _BM25(l2_docs)
        return idx

    def stats(self) -> dict[str, int]:
        return {"leaves": len(self.leaves), "l1_documents": len(self._l1_children),
                "l2_groups": len(self._l2_children)}

    def _check_query(self, query: str) -> None:
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS:
            raise HierarchyError("query must be a non-empty bounded string")

    def flat_rank(self, query: str, k: int = 10) -> list[str]:
        """Baseline: score every leaf directly (flat lexical index)."""
        self._check_query(query)
        return _top(self._leaf_bm25.score(query), k, self._order)

    def hierarchical_rank(self, query: str, k: int = 10, beam_l2: int = 3,
                          beam_l1: int = 10) -> dict[str, Any]:
        """Coarse-to-fine: L2 groups -> L1 documents -> L0 leaves."""
        self._check_query(query)
        l2_scores = self._l2_bm25.score(query)
        l2_top = _top(l2_scores, beam_l2, {})
        allowed_l1 = {l1 for l2 in l2_top for l1 in self._l2_children[l2]}
        l1_scores = {d: s for d, s in self._l1_bm25.score(query).items() if d in allowed_l1}
        l1_top = _top(l1_scores, beam_l1, {})
        allowed_leaves = {leaf for l1 in l1_top for leaf in self._l1_children[l1]}
        leaf_scores = {d: s for d, s in self._leaf_bm25.score(query).items() if d in allowed_leaves}
        ranked = _top(leaf_scores, k, self._order)
        return {
            "schema": SCHEMA,
            "ranked": ranked,
            "scores": [round(leaf_scores[d], 6) for d in ranked],
            "traversal": {"l2_groups": l2_top, "l1_documents": l1_top,
                          "leaves_scored": len(allowed_leaves),
                          "leaves_total": len(self.leaves)},
            "beams": {"beam_l2": beam_l2, "beam_l1": beam_l1},
            "honesty": "Structural hierarchy, offline. Rank is lexical overlap, never correctness.",
        }

    def admit_ranked(self, ranked: Sequence[str], *, tau: float = 0.5,
                     trust_anchor: Any = None,
                     licenses: Mapping[str, str] | None = None) -> dict[str, Any]:
        """Pass a ranked leaf list to the existing HIRAG admission gate, unchanged.

        Relevance is rank-derived (1/rank), as in second_brain.admission. Nodes
        are level 0 with no derived_from edges. Without a trust anchor the gate
        refuses everything (ZERO_VETO); licences default to "unknown" (refused).
        """
        from second_brain.hirag import HIRAG, EvidenceNode, ProvenanceDAG

        dag = ProvenanceDAG()
        for lid in self.leaves:
            leaf = self.leaves[lid]
            lic = (licenses or {}).get(lid, "unknown")
            digest = hashlib.sha256(leaf.text.encode("utf-8")).hexdigest()
            dag.add(EvidenceNode(lid, leaf.text, digest, "hierarchy-prototype", lic, 0.0, level=0))
        gate = HIRAG(dag, tau=tau, trust_anchor=trust_anchor)
        run = gate.retrieve_and_admit([(lid, 1.0 / i) for i, lid in enumerate(ranked, 1)], now=0.0)
        return {"schema": SCHEMA, "admission": run,
                "admission_note": "Existing HIRAG gate, unchanged. Fail-closed defaults kept."}


# ── Corpus loaders ───────────────────────────────────────────────────────────

_GG_HEADER = re.compile(r"^(\S+?)@([0-9a-f]+):(.+?)(?: § (.*))?$", re.S)
_GG_USER = re.compile(r"^CONTEXT\n\[source: (.*?)\]\n(.*)\n\nQUESTION\n(.*)$", re.S)


def second_brain_leaves(rows: Iterable[Mapping[str, Any]]) -> list[Leaf]:
    """Second Brain public projection: L2 = source lane, L1 = sourceId."""
    out = []
    for row in rows:
        out.append(Leaf(leaf_id=str(row["id"]), text=str(row.get("text", "")),
                        l1=f"{row.get('source', '')}:{row.get('sourceId', '')}",
                        l2=str(row.get("source", "")) or "unknown",
                        title=str(row.get("title", ""))))
    return out


def governed_grounded_units(paths: Sequence[str]) -> dict[str, Leaf]:
    """Distinct CONTEXT units of governed-grounded-sft-v1 splits.

    L0 = one CONTEXT unit (`path § section`), L1 = source file path,
    L2 = top-level directory of that path.
    """
    units: dict[str, Leaf] = {}
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                user = [m["content"] for m in row["messages"] if m["role"] == "user"][0]
                m = _GG_USER.match(user)
                if not m:
                    raise HierarchyError("row without a CONTEXT/QUESTION layout")
                header, text = m.group(1), m.group(2)
                hh = _GG_HEADER.match(header)
                if not hh:
                    raise HierarchyError("unparseable source header")
                path, section = hh.group(3), hh.group(4) or ""
                if header in units:
                    if units[header].text != text:
                        raise HierarchyError(f"same source header with different text: {header}")
                    continue
                top = path.split("/", 1)[0] if "/" in path else "(root)"
                units[header] = Leaf(leaf_id=header, text=text, l1=path, l2=top, title=section)
    return units


def governed_grounded_queries(path: str, units: Mapping[str, Leaf]) -> list[dict[str, Any]]:
    """Held-out queries with their gold CONTEXT unit.

    Gold is the unit the QUESTION asks about (not the CONTEXT paired in the row:
    for ABSTAIN rows that paired context is a distractor).
      * section: What does the section "<S>" of <path> say?
      * lean:    State the Lean declaration `<D>` from <path> ...
      * label:   Which status label fills the blank ... from <path>? "<statement ____>"
                 -> the unit of <path> whose text contains the statement fragments.
    Rows whose gold cannot be resolved to exactly one unit are reported, not guessed.
    """
    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    by_path: dict[str, list[Leaf]] = defaultdict(list)
    by_key: dict[tuple[str, str], str] = {}
    for header, leaf in units.items():
        by_path[leaf.l1].append(leaf)
        by_key[(leaf.l1, leaf.title)] = header
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            user = [m["content"] for m in row["messages"] if m["role"] == "user"][0]
            q = _GG_USER.match(user).group(3).strip()
            gold: list[str] = []
            m = re.search(r'^What does the section "(.+)" of (\S+) say\?', q)
            if m and (m.group(2), m.group(1)) in by_key:
                gold = [by_key[(m.group(2), m.group(1))]]
            if not gold:
                m = re.search(r"^State the Lean declaration `(.+)` from (\S+) exactly as written", q)
                if m and (m.group(2), m.group(1)) in by_key:
                    gold = [by_key[(m.group(2), m.group(1))]]
            if not gold:
                m = re.search(r"^Which status label fills the blank in this statement from (\S+)\?", q)
                if m:
                    s = re.search(r'"(.+)"', q, re.S)
                    frags = [norm(f) for f in (s.group(1) if s else "").split("____")
                             if len(norm(f)) >= 10]
                    gold = [leaf.leaf_id for leaf in by_path.get(m.group(1), [])
                            if frags and all(f in norm(leaf.text) for f in frags)]
            out.append({"id": row["id"], "question": q, "gold": gold,
                        "gate_mode": row["gate_mode"], "item_type": row["item_type"]})
    return out
