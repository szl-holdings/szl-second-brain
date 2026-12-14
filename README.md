---
title: SZL Second Brain
emoji: 🧠
colorFrom: indigo
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Governed retrieval; review-gated continuous frontier memory.
tags:
  - retrieval
  - hybrid-search
  - governance
  - fail-closed
  - evidence
  - szl-holdings
---

# SZL Second Brain

<!-- szl:header v1 -->
<!-- Native identity: szl-brand@4309f6fce89179331b0b3ed8c99494e76c5be256; Orbit v2 icon. -->
<p>
  <a href="https://github.com/szl-holdings">
    <img src="https://raw.githubusercontent.com/szl-holdings/szl-brand/4309f6fce89179331b0b3ed8c99494e76c5be256/kit/logos/orbit-v2/suite/szl-icon-32.svg" alt="SZL Holdings — Orbit v2" width="32" height="32" />
  </a>
</p>

**Control before action. Evidence after.**

[Product](https://a-11-oy.com) · [Proof](https://a11oy.net) · [GitHub organization](https://github.com/szl-holdings)
<!-- /szl:header -->

A governed memory plane for SZL inference: **public handles and digests outside;
authorized content hydration inside the trusted controller**.

The public projection contains 575 governed chunks. The private 9,464-node graph
is not published, is not queried by this package, and is never admitted to
gradients. The index is data, not model weights. Lambda uniqueness remains
**Conjecture 1**.

Public retrieval handles now retain an admitted row's `sourceId` so a reviewer
can follow its citation. This is an additive handle field; model-facing
navigator handles still omit it and never expose text. The separate
[science-forum corpus pilot](https://github.com/szl-holdings/szl-science-forum-corpus/tree/330f519c8208eb2d6ba29492c778a0a40018195b)
emits compatible, rights-gated candidate rows. Its two operator-authored
summaries are included in the separate **review-required frontier** at an exact
source revision. It is **not admitted** to this 575-chunk retrieval corpus,
model weights, or the existing Hugging Face/Anatomy projections. The source
index is also [mirrored on Hugging Face at an exact revision](https://huggingface.co/datasets/SZLHOLDINGS/szl-science-forum-corpus/tree/76e90b85678b501d14090c2964f50c01907dfe1b);
that mirror does not grant training or promotion authority. An Anatomy source
refresh and provider readback are separate release steps.

## Scope and data boundary

Clinical status, PHI and patient-data handling, and synthetic-only status are not stated and are UNKNOWN. The public projection contains 575 governed chunks. The private 9,464-node graph is not published, is not queried by this package, and is never admitted to gradients. The index is data, not model weights. Model-facing navigator handles omit `sourceId` and never expose text; the console never hydrates private content.

## Source-bound evidence graph and optional agent-framework adapters
`/evidence` is a server-rendered inspector over `/api/v1/evidence-graph`. Both
use the same transaction projection, with typed public evidence handles, review
candidates, Lutar source references, a software citation proposal and an unsigned
result binding. The view does not execute tools, replay proofs, expose the private
graph or configure a model. Missing or inconsistent source evidence is explicit.

Optional LangChain, LangGraph and NVIDIA NeMo Relay factories reuse this exact
contract without adding SDKs to the default runtime. See
[the implementation and research decisions](docs/EVIDENCE_ECOSYSTEM_20261116.md)
for installation, the F4-motivated runtime check's limits, canonical A11oy/Hatun
ownership, telemetry privacy and the remaining release gates.

## Python frontend and backend

The primary page is a Python-rendered evidence console. Run it with:

## What this is NOT

- It does not publish or query the private 9,464-node graph.
- The science-forum corpus pilot is not admitted to the 575-chunk retrieval corpus, model weights, or existing Hugging Face/Anatomy projections; its mirror does not grant training or promotion authority.
- The `/evidence` view does not execute tools, replay proofs, expose the private graph, or configure a model.
- `/readyz` qualifies only the public retrieval/review surface; dense retrieval, model generation, and production deployment remain separate checks.
- Lambda uniqueness remains Conjecture 1.

```sh
python -m pip install -e ".[test]"
python -m second_brain.web
```

Open `http://127.0.0.1:8101`. The search form and `GET/POST /api/v1/query`
use the same retrieval transaction, plan and unsigned evidence receipt. The
console displays public corpus handles separately from research/formula review
candidates. It never hydrates private content. The hologram remains available at
`/hologram` and uses the combined query API. The three older ASGI module names
all resolve to `second_brain.web:app`.

`/readyz` now returns HTTP 503 if the corpus, frontier or refinement projection
is unavailable, or if the HIRAG admission opt-in was requested but is `BLOCKED`
(see [HIRAG](docs/HIRAG.md#served-runtime-opt-in)). It qualifies the public
retrieval/review surface only; dense retrieval, model generation and production
deployment remain separate checks.
Malformed POST objects and invalid `k` return HTTP 400 rather than being coerced
or clipped. Legacy plan callers may select only exact, unique handles returned
by the current retrieval; invented or altered handles return HTTP 422.

The wheel includes the Python web app and hologram assets. Historical training
receipt/evaluation files are container inputs; installations without those files
report them unavailable through their existing routes.

See [the gap analysis and primary-source research](docs/INTEGRATION_RESEARCH_20261101.md)
for the implementation decisions, remaining gaps and the proposed SZL math
experiments.

## Installed-mode guarantee

Version 1.5 packages the public corpus, schemas, and the review-gated frontier
candidate index into the wheel. Installing `szl-second-brain` in a clean
environment can build the 575-chunk index, run governed hybrid retrieval, inspect
the exact frontier state, search review candidates by handles, and perform
controller-only authorized hydration without a source checkout.

The wheel contains only public material. It contains no private graph rows,
credentials, model weights, signing keys, or execution authority. CI builds the
wheel, installs it into an isolated environment, changes outside the repository,
and proves corpus discovery, frontier discovery, retrieval, digest parity,
Living Anatomy feed generation, and authorized hydration.

An operator may still provide a different governed projection through
`SECOND_BRAIN_CORPUS` or `AYLLU_BRAIN_CORPUS`. Explicit corpus paths remain
controller decisions and must pass the same per-row digest checks.

## Continuous frontier memory

The hourly `Continuous frontier memory` workflow is a bounded discovery loop,
not autonomous retraining. It reads only eight fixed public source contracts:

- the exact `szl-formulas` formula/quant atlas;
- the canonical `szl-ouroboros` bounded-loop kernel README;
- the canonical `szl-kernels` governed suite and MiniEmbed truth card;
- the Living Anatomy README;
- the A11oy public-estate manifest;
- the Forge production-controller contract;
- the Nemo witness README;
- the reviewed, operator-authored science-forum insight index.

Each source is resolved to the latest exact commit that changed its admitted
path, fetched from immutable raw GitHub, scanned for secret-like material, and
converted into content-addressed candidates. The committed state records the
exact candidate count and digest, including 30 attributed formulas, 21
executable formulas, nine quant domains, the active kernel/model truth cards,
the A11oy public topology, Forge controller contracts, and source-document
sections.
The forum parser accepts exactly the two reviewed operator records for topics
#396 and #426 in either order. It rejects unknown or duplicate topics, unapproved
rights, duplicate JSON keys, extra raw-post fields, and a changed source count.
It consumes the producer's attribution-free public projection; private reviewer
attribution is not a required field and is rejected if reintroduced. The exact
reviewed producer bytes are retained as a regression fixture. Scheduled source
receipts bind each candidate to the discovered immutable source revision.
It contributes two `forum-insight` candidates while preserving the other 129
candidate rows byte-for-byte and keeping all candidates review-required.
This convenience sample is not a forum-wide scrape. Topic #396 comes from the
operator's text supplied in the corpus task; its forum page was not independently
accessible. Source links and original summaries grant no model-training authority.

A changed candidate set creates one content-addressed review branch and attempts
to open its pull request. When organization policy blocks Actions from opening
pull requests, the receipt reports `BRANCH_READY_EXTERNAL_PR_REQUIRED` and an
authorized founder must open that exact branch without rewriting it. The workflow
cannot force-push, merge, train, publish weights, reveal candidate content through
the public API, load the private graph, or mutate a provider. Candidate state is
always `DISCOVERED_REVIEW_REQUIRED` until a separate reviewed process acts.

This is the operational meaning of “the Brain keeps learning” here:

```text
fixed public sources
       ↓ exact path revisions + SHA-256
bounded candidate extraction
       ↓
handles-only review index
       ↓
content-addressed review PR
       ↓
human-governed acceptance or rejection
```

It is continuous evidence acquisition, not silent model self-modification.

## Public research metadata

The reviewed research snapshot adds six real metadata nodes to the existing 131
frontier candidates: Shannon on communication, Wigner on mathematics in natural
science, LeCun/Bengio/Hinton on deep learning, LeCun and colleagues on document
recognition, Angelopoulos/Bates on conformal uncertainty, and Cranmer on symbolic
regression for science. The eight reviewed Git source contracts remain exact;
the two metadata providers bring the current source count to ten.

`scripts/collect_public_research.py` accepts explicit DOI and arXiv identifiers.
It uses the public HTTPS APIs with no credentials, one connection, no redirects,
and limits of twelve requests, 256 KiB per response, 32 authors, and 96 retained
record versions. It records titles, authors, publication dates, categories,
source links and declared metadata licences. It does not download paper text,
follow supplied links, train a model, or grant execution authority. A missing
full-text licence remains `NOT_INFERRED`.

```sh
python scripts/collect_public_research.py \
  --doi 10.1002/cpa.3160130102 --report reports/research-collection.json
python scripts/refresh_frontier_memory.py
```

The collector writes `data/public-research-metadata.v1.json` atomically only
after all requested records pass. Its changes still require normal Git review;
the hourly frontier refresh consumes the reviewed snapshot without making
research API calls. Identical metadata preserves the first capture and creates
no extra node. Changed projected bytes retain the earlier capture and create a
new content-addressed version. An arXiv run also requires `--exclusive-arxiv`
after coordinating the single collector across all controlled machines; calls
are at least three seconds apart, including failures.

Research handles declare `revisionKind: metadata-capture-sha256` and include a
source identity, canonical link, observation time, and licence status. Git
handles retain exact Git revisions. Captured-byte integrity is separate from
independent source attestation. Public handles never contain paper abstracts or
captured raw bytes. Authorized hydration requires the complete offered handle,
rejects duplicate or altered source bindings, and rechecks the 180-day metadata
age even when the index has been loaded for a long time. Expired captures fail
closed; they do not grant a freshness or correctness claim.

The public research nodes use the existing lexical relevance index. There is no
new embedding model or dense-vector qualification in this release. Small local
retrieval fixtures establish software integration; they are not a general
retrieval benchmark, scientific proof, or AGI result.

## Direct Lutar invariant reference

`GET /api/v1/lutar-invariants` now exposes eight source-bound Lutar handles and
24 named Lean carriers from `lutar-lean@59d6b026b8418f59bd6535d532bdeb7551b398f0`.
The exact public `claims/locked-formulas.v1.json` bytes are retained with SHA-256
`5e0358ae4e0ff6345a42e8c2711c675fa4ec2366267205912892e9e46ecf5a6f`.
Every call rechecks the bytes. A missing or altered source returns unavailable
and HTTP 503; current upstream head freshness is not inferred from this pin.

The existing Anatomy feed includes this reference as a separate
`lutar_invariants` section with its own readiness. Its readiness does not change
the older frontier readiness field, candidate count or candidate-set digest.
The reference is handles-only, not a proof replay. It names source declarations,
not permission to execute code or a claim that a deployed runtime implements
those theorems. Locked-eight membership, Lambda's false-as-stated unconditional
uniqueness status, and all existing authority boundaries are preserved.

The offline controller helper `second_brain.lutar_reference.curriculum_candidates`
produces 16 **REVIEW_REQUIRED** source-attributed statement/domain/limit examples
for a proposed next-run curriculum. These are not proof completions, not a model
evaluation and not training approval. They are not added to the 575-chunk corpus,
the existing frontier, the BrainNavigator weights, or the private graph. Running
Flagship54 and the reviewed Flagship55 launch gates remain untouched. See
`train/build_lutar_context_candidates.py` for an explicit, exclusive-output export.

## Formula and quant authority

The frontier memory consumes `szl-holdings/szl-formulas` as the active executable
kernel and its source-attributed formula/quant atlas. The atlas preserves all 30
attributed records and nine quant domains while keeping three different concepts
strictly separate:

- per-obligation `PROOF_STATUS` on the 21 executable functions;
- source-reported status on the attributed formula corpus;
- membership in the locked-proven set of exactly eight formulas.

No status string promotes a formula. The F-number-to-executable mapping remains
`UNKNOWN_NOT_INFERRED`, and Lambda remains `CONJECTURE_1_OPEN_ADVISORY_ONLY`.
Empirical and conjectural records are evidence or review inputs, never execution
authority.

## Retrieval modes

`HybridSecondBrain` is an engine-neutral retrieval coordinator:

```text
BM25 candidates
      +
optional revision-pinned dense candidates
      ↓
reciprocal-rank fusion
      ↓
optional reranker
      ↓
source-diversity limit
      ↓
optional HIRAG admission gate (served opt-in, default off)
      ↓
handles + source/content digests only
```

The public Space deliberately has no opaque dense provider configured, so it
reports `BM25_ONLY`. A trusted Forge deployment can inject a qualified dense
provider and reranker. If a provider fails, the response either blocks or
explicitly reports `BM25_FALLBACK_DENSE_UNAVAILABLE`; it never claims a hybrid
run that did not occur. Similarity and ranking are never represented as
correctness.

HIRAG admission is off by default: ranking receipts for non-empty queries report
`admission: NOT_APPLIED`, and `/api/v1/retrieval-capabilities` and `/readyz`
report `hirag_admission.state: NOT_APPLIED` with reason `OPT_IN_NOT_ENABLED`.
The console page and the retrieval payloads are unchanged.

Setting `SECOND_BRAIN_HIRAG_ADMISSION=1` applies admission to the brain-corpus
handles of `/`, `/api/v1/query`, `/api/v1/hybrid`, `/api/v1/evidence-graph` and
`/evidence`, using the committed metadata in
`data/corpus-admission-metadata.v1.json`. The opt-in requires an owner decision
first: its ingestion timestamp is a repository commit time standing in for a
controller-measured one, and that substitution is not ratified. The metadata
declares no per-row licence, and the shipped corpus's 30-day freshness window
closed on 2026-09-28. Every node is therefore refused, which has these effects:

- Those corpus queries abstain (`ABSTAIN_NO_GROUNDED_HANDLES`).
- `/api/v1/evidence-graph` and `/evidence` return HTTP 503
  `PARTIAL_OR_UNAVAILABLE`.
- Review-candidate handles in the same responses are still returned, because
  they are not gated.

`public_runtime_mode` stays `BM25_ONLY`. The legacy `/retrieve`,
`/api/v1/retrieve`, `/plan`, `/api/v1/plan` and `/api/v1/navigator` routes and the
frontier routes are not gated and are listed in
`hirag_admission.ungated_routes`. Any other value, or a missing, malformed or
stale sidecar, gives `BLOCKED`. See
[HIRAG](docs/HIRAG.md#served-runtime-opt-in).

## Local persistent memory prototype

`second_brain.local_memory.LocalMemory` is an opt-in, stdlib SQLite/FTS5
store for a trusted local controller. It has no API keys, provider calls, or
network ingestion. It is separate from the admitted public corpus, the hourly
review frontier, and all public routes. Search returns provenance handles;
text needs an explicit controller authorizer. Unknown-rights sources remain
metadata-only. See [local memory usage and limits](docs/LOCAL_MEMORY.md).

## Authorized hydration

`AuthorizedHydrator` and `AuthorizedFrontierHydrator` are library-only controller
components. They require:

- a non-empty principal ID and tenant ID;
- an immutable policy revision;
- an explicit per-node authorization callback;
- matching node identity, source, and SHA-256;
- an untampered public corpus or frontier-candidate row.

Any denial, provider error, duplicate, unknown handle, source mismatch, or digest
mismatch fails the whole hydration request closed. Hydrated text is never exposed
by the public FastAPI application.

```python
from second_brain import (
    AuthorizedFrontierHydrator,
    AuthorizedHydrator,
    HybridSecondBrain,
    frontier_search,
)

retriever = HybridSecondBrain(
    dense_provider=my_dense_provider,
    reranker=my_reranker,
)
context = retriever.context("locked formula authority", k=6)

hydrator = AuthorizedHydrator(my_authorizer)
hydrated = hydrator.hydrate(
    context["handles"],
    principal_id="principal-123",
    tenant_id="tenant-abc",
    policy_revision="<full immutable revision>",
)

review = frontier_search("formula quant anatomy ouroboros", k=12)
review_hydrator = AuthorizedFrontierHydrator(my_frontier_authorizer)
review_content = review_hydrator.hydrate(
    review["handles"],
    principal_id="reviewer-123",
    tenant_id="tenant-abc",
    policy_revision="<review policy revision>",
)
```

## Public surfaces

The table describes the application built from this repository. The installed
wheel and the hosted Space have separate verification records.

| Surface | Contract |
|---|---|
| `GET /health` | Base 575-chunk index state |
| `GET /api/v1/index` | Public chunk counts by source |
| `GET /api/v1/retrieve?q=` | Legacy lexical handles-only retrieval |
| `GET /api/v1/navigator?q=` | Legacy navigator context |
| `GET /api/v1/hybrid?q=` | Governed retrieval with an explicit ranking receipt |
| `POST /api/v1/hybrid` | JSON alias for governed retrieval |
| `GET /api/v1/retrieval-capabilities` | Truthful runtime capability declaration, including `hirag_admission` state |
| `GET /api/v1/frontier-status` | Exact candidate/source/digest state, no content |
| `GET /api/v1/frontier-handles?q=` | Handles-only review-candidate search |
| `GET /api/v1/anatomy-feed` | Read-only Brain/formula/quant/Ouroboros feed for Living Anatomy |

### Standalone Space readback

On December 1, 2026 (UTC), six public GET requests to the prefixed Space
returned HTTP 200: health, retrieval capabilities, frontier status, frontier
handles, hybrid retrieval and the Anatomy feed. Health reported 575 chunks.
Frontier status reported 10 sources, 144 candidates, handles-only access and
no execution or training authority. [Space at the observed revision](https://huggingface.co/spaces/SZLHOLDINGS/szl-second-brain/tree/5c3b7e3c8b33ea0002403e3b452c84bd39bbde29).

The repository's parity check compared 54 required files at that Space revision
with GitHub commit `06e5bff`. It found 45 matching blobs, six changed blobs
and three missing files. The Space also contained 13 paths outside the source
manifest. Deployment of this GitHub revision remains unverified. The separate
unprefixed target in issue #16 still needs its own publisher receipt and
source-bound runtime check. [Source revision](https://github.com/szl-holdings/szl-second-brain/tree/06e5bff9616f7be5804651767acefbc05a3890a8) · [Publication issue](https://github.com/szl-holdings/szl-second-brain/issues/16).

GitHub is the source of truth. Apache-2.0. Doctrine v11. The estate publishes
models, datasets and Spaces under the [SZLHOLDINGS organization](https://huggingface.co/SZLHOLDINGS).

## Lutar evidence lineage

`/lutar` and `/api/v1/lutar-lineage` expose the same read-only projection of
the pinned Lutar document: eight claim references and 24 carrier names, not
newly replayed proofs. The main console links to the inspector, and the
existing Anatomy feed includes the identical projection.

The optional `scenario=withhold-source` is a labeled in-memory rehearsal: it
removes reference support without changing files or invoking actions. Actual
missing/changed source bytes return HTTP 503. Proof replay, semantic review,
runtime refinement and model evaluation remain separate and unverified here.
No training, execution, promotion or merge authority is granted.

See [the architecture and research boundaries](docs/lutar-lineage-architecture.md)
and the [frontier reference audit](docs/FRONTIER_REFERENCE_AUDIT_20261116.md),
which compares AlphaProof Code, Harvard CS2680, governed agent memory, typed
routing, retrieval and measurement without granting new execution authority.
The unchanged Space publication contract remains review-gated and `publish=false`.

## Lutar scope-challenge development protocol

The offline [development protocol](experiments/README.md) pairs declared theorem
scope with broken-premise, unavailable-evidence and runtime-overclaim controls.
It partitions the context pack by entire locked-formula families, rejects the
all-16 export for this experiment, requires complete prediction coverage and
reports explicit metric denominators. These public fixtures are not a blind
benchmark, independently checked new proofs, model-training results or a
qualification gate. Nothing is added to public HTTP payloads, the 575-chunk
corpus, the private graph or current training jobs.
