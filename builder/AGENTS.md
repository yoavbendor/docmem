# Building and maintaining a docmem knowledge base

Use this guide for corpus discovery, source onboarding, crawling, reindexing, enrichment, link quality, and retrieval optimization. Read the [research guide](../AGENTS.md) for the evidence and modeling workflows the KB must support.

## Identify the store and the goal

- Confirm the target KB, source scope, and intended change. Start with `docmem stats`, a few representative queries, and targeted `documents --uri` read-backs. Inspect relevant crawl statuses and completion records in the KB's `crawl_queue.sqlite3` and `crawl.log`. Count discovery, indexing, usable read-back, and media publication separately.
- Keep the canonical source identity, revision or version URI, extractor, and byte-range checksums. Reuse the configured embedding model for an existing KB. Keep prose, SysML, and alignment stores at their respective paths.
- Use docmem scanners, indexer, and crawler for writes. For a new extractor, emit the existing protocol and implement matching read-back. Scanner streams carry source text transiently. Use controlled storage for those streams, avoid committing them, and retain source and passage digests in the index.

Commands below assume a shell in the docmem repository root. Use the KB for the task. A local index and bridge are shown as examples. Configure source authentication for read-back and the chat provider for enrichment. See [setup](../WORK.md) and `docmem <command> --help` for the installed version.

```bash
DOCMEM="$PWD/.venv/bin/docmem"
KB="$HOME/.local/share/docmem/kb"
BRIDGE_API="http://127.0.0.1:8000/w/api.php"
"$DOCMEM" stats --db "$KB"
```

## Discover, qualify, and ingest sources

1. Start with authoritative roots. Follow requirements, ICDs, design descriptions, drawings, and maintained cross-references that apply to the intended project and revision. Keep a manifest of candidate sources, canonical identities, source types, and coverage. Resolve aliases using stable source IDs, such as SharePoint drive and item IDs when available. Record access errors and exclusions with a reason.
2. Choose the existing scanner for the source: `scan` for local text, `scan-confluence` for a page or space, `scan-mediawiki` for bridge/MediaWiki pages, and `scan-sysml` for a separate model DB. Use exact titles for bridge `File:` pages, including when category or article-link discovery omits them.
3. For a targeted update, scan the exact sources and index the completed stream. Check representative document and passage hashes and all affected link kinds. Confirm the expected titles, headings, and revisions through the same retrieval entry points used by agents. Use `--force` when unchanged document text must be reprocessed for an extractor or link-schema change.
4. Use `--prune` only for an explicitly scoped, complete inventory where removing unseen entries is intended. A partial MediaWiki scan still declares the wiki as its root, so keep pruning out of targeted scans. Diagnose a changed or unavailable source at the source or resolver and then replay that source, preserving its revision provenance.

```bash
"$DOCMEM" scan-mediawiki --api "$BRIDGE_API" --title "$PAGE_TITLE" \
  --extractor wikiplain/2 > "$SCAN_STREAM" &&
"$PWD/.venv/bin/python" tools/check_stream.py "$SCAN_STREAM" &&
"$DOCMEM" index --db "$KB" "$SCAN_STREAM"
```

For bulk traversal, use `crawl-heads --file` with supported Confluence or Polarion URLs and local bridge `File:` page URLs, one per line. Heads run ahead of the pending frontier and can revisit a completed source. An active worker serves the updated frontier. Start a worker only when needed. Use `--retry-failed` after addressing failures and reserve `--revisit-all` for a corpus-wide replay.

```bash
"$DOCMEM" crawl-heads --db "$KB" --file "$ROOTS_FILE"
"$DOCMEM" crawl --db "$KB" --enrich
```

## Build the system map

After indexing, run `docmem map build`. It reads new and changed documents with the configured model (one call each) and joins them. Read `docmem map show` yourself once: check that variants are kept apart, that each configuration table or parts list is named as an authority, and that names for one component are joined. Rebuild after each corpus update. Look at entries readers reported with `map add --wrong` and at gaps they recorded: a gap is a request for a source.

## Publish Visio media and verify the result

Acquire the original through an authorized SharePoint download. Record the SharePoint item identity and revision evidence available at download. Publish the original with the local bridge's Visio publisher. The publication produces a `File:` page with drawing information, the embedded change log when present, a PNG of the selected page, its vision description, and extracted shape and connector text. Record which page was rendered and which pages have source text.

Queue the published Visio `File:` page URL or scan its title explicitly. Verify the indexed revision with `documents --visio` and read its text via `documents --uri`. Check that `media` resolves both the PNG and original. Compare the revision URIs and check media bytes against known asset checksums when available. Record a drawing with only SharePoint shape text as text coverage, and record media publication after the original and preview are available.

## Improve retrieval and links

- Prefer links supported by source text or structured source IDs. Preserve the anchor and its byte range, source and target revisions where available, and the relationship's meaning. Keep mentions, document links, proposed equivalences, and physical connectivity distinguishable. If source permissions or ambiguity prevent target verification, record the gap.
- Fix lost or misrouted links in the source mapping, bridge conversion, or extractor. Re-index affected sources and test with an exact identifier lookup, a source-to-target retrieval query, and a known ambiguous or unrelated case. For engineering identifier changes, check that existing documents have been replayed before reporting corpus coverage.
- Use `index --enrich` or `crawl --enrich` for summaries, topics, entities, and relations. Use `refresh` for recorded enrichment gaps. Preview entity and topic consolidation with `improve --dry-run` before applying it. Review proposed `same_as` merges with variant, part-number, and interface evidence. Treat similarity and generated relations as candidates for verification.
- Use `align` for prose-to-SysML navigation in its own output directory. Use `--from-provenance` when the model already supplies compatible source annotations. Check direct or explicit links and propagated links separately when measuring coverage.
- Measure changes with the same questions and corpus. Include exact IDs, multi-source questions, component comparisons, and cases with insufficient evidence. Use `eval` or repeatable `ask --no-answer --json` queries. Compare retrieval and source coverage, verified read-back, false merges or links, and latency before changing chunking, ranking, or enrichment settings.

## Maintain store size, catalog, and enrichment upgrades

- **Load and maintain an engineering SKOS ontology (zero LLM cost):** customize `examples/engineering_ontology.ttl` for your subsystems/disciplines and load it once with `docmem ontology load --db "$KB" --skos ... --scheme eng`. Once loaded, `index`, `upgrade-hierarchy`, and `compact` automatically classify documents and sections using the spherical Weiszfeld centroids (`--no-ontology` opts out), and `ask`, `find`, `trace`, and `refresh-topic` automatically use the taxonomy. Inspect coverage with `docmem concepts --db "$KB" --tree`.
- **Compact and prune old Lance versions:** preview reclaimable space with `compact --dry-run`, then run `compact` (which also flushes pending learned aliases, refreshes loaded ontology classifications, and tidies the keyword index). Add `--delete-unverified` only when no other writer (`crawl`, `index`, `upgrade-hierarchy`, `upgrade-enrichment`) is running. Periodic crawl maintenance compacts and prunes old versions every 100 completed pages.
- **Upgrade existing KBs to engineering-native `enrich/3`:** run `upgrade-enrichment --dry-run` to see how many documents need upgrading, then `upgrade-enrichment --limit N` to re-read documents, regenerate engineering entities/summaries/topics, embed `DocEntity_name` (unless `embed_entities` is `false` in `docmem.json` or `--no-embed-entities` is passed), and scan controlled IDs and active learned terms.
- **Manage the learned catalog:** inspect hit counts with `catalog stats`, flush pending sidecar aliases with `catalog flush`, and prune rarely used terms with `catalog prune --min-hits N [--unused-days D] [--dry-run]`. Edit `id_prefixes` or `embed_entities` in `docmem.json` to tune controlled-part extraction and entity embeddings per KB, and set `DOCMEM_EMBED_BATCH_SIZE` (default `256`) to tune batching for local or external (`openai:*`) embedding servers.

```bash
"$DOCMEM" ontology load --db "$KB" --skos examples/engineering_ontology.ttl --scheme eng
"$DOCMEM" classify --db "$KB" --scheme eng --level both
"$DOCMEM" concepts --db "$KB" --tree
"$DOCMEM" compact --db "$KB" --dry-run
"$DOCMEM" compact --db "$KB" --delete-unverified
"$DOCMEM" catalog stats --db "$KB"
"$DOCMEM" catalog prune --db "$KB" --min-hits 2 --dry-run
"$DOCMEM" upgrade-enrichment --db "$KB" --dry-run
"$DOCMEM" upgrade-hierarchy --db "$KB" --batch 1000
```

Report the scope, sources added or replayed, validated links, read-back failures, queue state, media coverage, and remaining gaps. Keep credentials and passage text out of operational logs.

See the [scan protocol and storage contract](../README.md#the-stream-protocol-1), [crawl operations](../README.md#confluence-pages-scan-confluence), [MediaWiki ingestion](../README.md#any-mediawiki-scan-mediawiki), and [model alignment](../README.md#alignment-with-a-model-db).
