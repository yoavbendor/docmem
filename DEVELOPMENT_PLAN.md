# Docmem enrichment: future work

The running crawl uses interactive API inference. Changes here do not alter the running
process or its index.

## Batch API enrichment

1. Choose a supported batch model and verify its actual price and quota. A live synthetic
   request to the API server using `claude-haiku-4-5` was rejected by Bedrock:
   batch inference is not supported for that model. Bedrock documents a 100-request
   minimum and a completion window of up to 24 hours for Bedrock jobs.
2. Split indexing from enrichment: index each page and persist a pending enrichment
   job with its source revision, passage hashes and request IDs. Resume outstanding
   jobs after a restart and retain individual failures for retry.
3. Submit groups through the server's batch API and apply responses by `custom_id`, only
   when the source and passage hashes still match. Record gaps and reconcile partial
   failures without losing successful responses.
4. Design handling of batch inputs and outputs explicitly: requests contain document
   excerpts, and the Bedrock batch path uploads a JSONL file to S3. Docmem's index must
   continue to exclude passage text. Confirm permitted storage and retention before use.
5. Test with synthetic data and then compare cost, latency, extraction quality and
   graph provenance against the interactive Haiku path. Keep batch opt-in.

## Local Gemma 4 E4B

1. Start with CPU inference using Google's instruction-tuned, quantization-aware
   `google/gemma-4-E4B-it-qat-q4_0-gguf` model. Its text model file is 5.15 GB;
   runtime RAM also includes context, buffers and the serving process.
2. Evaluate a CPU build of `llama-cpp-python[server]` with a version of llama.cpp
   that supports this model. Its OpenAI-compatible Python server can use a local
   port distinct from the document bridge on 8000. Configure docmem's API base and
   model explicitly when local inference is selected; keep the existing embedding
   model pinned to its index. Verify the server's JSON output and chat template.
3. An optional L40S experiment may use at most 8 GB of GPU memory in total,
   including model, context and runtime allocations. Use GPU only when the runtime
   can enforce that ceiling, and monitor actual usage; otherwise use CPU only.
4. Verify package and model compatibility, checkpoint access and disk space before
   provisioning. Do not interfere with the running crawl or other host users.
5. On synthetic and curated examples, compare extraction quality, JSON correctness,
   latency, CPU/RAM use and throughput with the remote Haiku API. Test restart and failure
   handling before treating local inference as ready.

Proof of concept (2026-11-29): Google's Q4 GGUF ran with `llama-cpp-python` 0.3.38.
On one synthetic docmem enrichment prompt, CPU-only produced valid structured output
in 21.8 seconds with 7.9 GiB peak RSS. Full GPU offload produced the same counts in
8.59 seconds, with sampled peak VRAM 4,112 MiB and peak RSS 5,271 MiB. The model
and isolated environments are configured via `DOCMEM_LOCAL_LLM_DIR`.
The OpenAI-compatible CPU server also wrote an enriched synthetic page to a temporary
docmem graph. These are single-prompt measurements, not a production quality or
performance evaluation; the running crawl still uses the remote API server.

`docmem crawl --llm api`, `--llm gemma-cpu` and `--llm gemma-gpu` select the
enrichment provider for a future run. `tools/run_local_gemma.py` starts the CPU or
GPU local server with an explicitly chosen context size; the GPU wrapper stops the
server if less than 20 GiB is free or another compute process starts. The two local
options passed synthetic end-to-end graph-write checks. Batch API enrichment is not implemented.

Local reranking and offline answering: the quantized MiniLM CPU reranker is selectable
with `ask --rerank-with local --rerank-model DIR`; weights are pre-provisioned. Compare it
on representative labeled questions against the API reranker using `tools/compare_rerank.py` before
relying on it. Cohere rerank-v3.5 and Gemini Embedding 2 are hosted models; exact output
equivalence or local weights are not established. The existing index uses local BGE-small
embeddings. A disconnected test with cached BGE, the local reranker, local Gemma and local
synthetic documents passed; live Confluence and bridge sources still require their services.
On 26 passages from an indexed schematic drawing, one comparison with the API reranker had different
top-ranked passages, 2/5 top-five overlap and 73.5% pairwise ordering agreement. This is
not sufficient to establish local reranking quality: evaluate additional stronger local
models and a representative, labeled question set before making it a default.

References: [Google's Q4 GGUF model](https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf),
[llama-cpp-python](https://github.com/abetlen/llama-cpp-python).

## Agent-readable evidence and contributed relationships

Docmem is a separate nanolance application; cognee session feedback and `improve()` do not automatically apply to it. Agents may propose connections as evidence-backed assertions. A vote increases the priority for review or retrieval, not the truth of the underlying claim.

1. Expose source-verified, ordered paragraph, table-row and figure units with stable source revision, offsets, hashes, heading and worksheet context. Keep generated descriptions visibly distinct from native source evidence. Validate with Unicode, wide tables, and unavailable/changed revisions.
2. Preserve and expose native Visio page, shape and connector IDs, endpoints, labels, geometry, and per-page images alongside vision interpretations and their model/version. Keep original identifiers and ambiguous endpoints, and compare extracted topology to actual drawings.
3. Add explicit system/variant and workbook-sheet scope based on source evidence and user-supplied mappings. Shared material must stay shared; do not infer component equivalence solely from similar names. Verify with multi-variant and shared workbook sheets.
4. Record attributed relationship assertions with stable endpoint identities, direction and relation type, source revision, evidence spans and hashes, scope, author/agent, rationale, and status. Preserve disagreements and supersession; reject invalid or stale evidence, and never silently merge source relationships with interpretations.
5. Record support, dispute and correction as separate attributed events, deduplicated by agent identity and evidence provenance. Repeated reports from the same agent or derived from the same source are not independent votes; record uncertainty and conflicting evidence rather than converting votes into probability. Establish an auditable scoring policy before making votes affect retrieval.
6. Offer agent-facing commands to propose, inspect, support and dispute assertions and follow both incoming and outgoing relationships. Surface evidence and stale status with each result. Promote only under a transparent policy and test wrong, disputed, duplicated, changed-source and cross-variant cases.
7. Optionally add document and table orientation summaries for navigation; summaries and other generated descriptions are not evidence. Measure retrieval coverage and performance on representative questions before enabling scoring or prompt changes.

Implemented initial candidate assertion, evidence, feedback and bidirectional traversal commands. Counts deduplicate contributor labels and source identities, and `ask --agent-links` exposes candidates as navigation hints only. Identity is currently caller-supplied and automatic fact promotion is not implemented. `docmem topology` exposes native Visio shapes, explicit and inferred edges, and geometry from the original; it does not yet index topology as graph nodes and its locally computed original hash is not independently verified against a publication digest. `docmem units --sheet` selects one explicit worksheet without inferring variant membership. Remaining work includes graph-indexed Visio topology, full variant/shared-sheet scoping, authenticating contributors where appropriate, evidence-directed retrieval, and evaluating ranking against curated questions.

## Markdown wiki (Obsidian) export

Done: A `docmem export` (one pass, coverage report, `target_url`), B `docmem vault` + `--check`,
C assets in notes (Visio preview and original, Word/PDF figures from `rendered/` embedded in place).
Not yet tried on a real Visio/SharePoint export (needs the gated network). D index pages (identifiers,
improve concepts, ontology classifications, learned aliases, chosen phrases, link topics -> every
section). Apollo: 15 identifiers (AS-201 ... AS-512), 26 ontology concepts over 930 classifications,
1,683 topics; the vault is written in 0.7 s.

Fixed while building D: an indexed section spans its subtree, so B wrote nested text two or three times
(Apollo 1: 155 KB -> 78 KB); each section now keeps only the text before its first subsection (the
export's `text.md` too). Links are no longer placed on heading lines (a linked heading broke every link
to it; the duplicated copy had hidden that).

Wiki media: `docmem export` writes each wiki article's images, galleries, infobox and tables by section
(media.json, from the revision it already reads), `--media-width` saves thumbnails, the vault places them.
Apollo, 15 articles: 380 media items (377 files), 23 tables (14 infoboxes); --media-width 320: 300
thumbnails saved (13 MB), 73 refused with 429 from this cloud IP and 3 skipped after five refusals in a
row (embedded from the wiki instead), 1 animated GIF over 3 MB not kept; 3 min 15 s with 2 workers.
A first run hung on an uncapped Retry-After; it is now capped at 60 s. Next: incremental re-export.

Found by exporting the Apollo Wikipedia corpus (15 articles, 344 sections, 2,943 links; all read ok):

- `wikiplain` drops a heading followed by an HTML comment (`==Service module (SM)==<!-- ... -->`):
  2 of 31 headings of "Apollo command and service module"; its subsections land under the previous
  heading, and a link to `#Command module (CM)` cannot resolve. The fix changes extracted text, so it
  needs a new extractor version and a re-index.
- Link edges keep the anchor text but not the byte offset the extractor computed; storing `offset` /
  `length` on `links_to` would let the vault place every link exactly (now 87 of 2,943 are only in the
  callout).
- `wikiplain` drops `<ref>` content, so citation URLs are not indexed and a note has no references.
- Wiki links to redirect titles (e.g. a link to a redirect of an indexed page) count as outside the
  corpus; resolving redirects at scan time would make them internal.

Vault links: an internal link was written from the vault's parent folder (`[[scope/Note]]`), so opening the scope
folder as the vault left every internal link unresolved (Obsidian then creates an empty note on click). Links are
now written by shortest unambiguous name, and note names avoid the names of notes already in the vault. The
checker (`docmem vault --check`) applies the same rule: a link must name exactly one file by its shortest name.
