# Ingestion log and wiki overlay schema (LAP108O D2, Karpathy llm-wiki pattern)

Karpathy's llm-wiki pattern (gist 442a6bf5): the LLM incrementally builds and
maintains a persistent, interlinked wiki between the reader and raw sources;
knowledge is compiled once and kept current, never re-derived per query.
Estate adaptation: the wiki is a governed OVERLAY, never a parallel authority.

## Invariants
1. raw/ is immutable: sources are added, never edited or deleted in place.
2. wiki/ pages are the only mutable surface; each page must carry source links
   (sourceId + exact revision) for every claim it synthesizes.
3. ingestion log: append-only JSONL, one row per ingest event.
4. experiment pages are written ONLY from receipts (wave-logs or repo receipts),
   never from memory or chat context.
5. contradictions are preserved on the page, never silently resolved.

## Ingestion log row schema (v1)
{
  "utc": "ISO-8601 true UTC",
  "event": "ingest",
  "source": {"kind": "receipt|doc|dataset|url", "id": "...", "sha256": "...", "revision": "..."},
  "pages_touched": ["wiki/foo.md"],
  "page_diffs_sha256": {"wiki/foo.md": "..."},
  "contradictions_flagged": ["..."],
  "operator": {"seat": "...", "lap": "..."},
  "admission": {"to_gradients": false, "to_public_projection": false}
}

## Admission gates
- The index is data, not model weights; nothing is admitted to gradients
  (matches the existing 575-chunk public projection boundary).
- Promotion of any chunk to the public projection is a separate, receipted
  release step with producer evidence per szl-asset-registry rules.
- No page may assert a score, verdict, or status that a receipt does not carry.
