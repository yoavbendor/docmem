# Using docmem for engineering research and system modeling

Use this guide when the task is to investigate a system, connect evidence across documents, compare components, or build an evidence-backed technical description or SysML model. For corpus discovery, ingestion, index maintenance, or link changes, follow [builder/AGENTS.md](builder/AGENTS.md). For small agents, and for any agent that answers questions about a KB on behalf of another, use the librarian guide [MINI_SKILL.md](MINI_SKILL.md) (`docmem map`, `find`, `read`, `map add`): it defines what an answer must contain.

Start with `docmem map show` when the KB has a system map: it names the variants, the components, the document that is the authority for each subject, the sources that disagree and what no document covers. `docmem map show "<component>"` lists the known facts with their source lines, and `docmem query` runs symbolic multi-hop joins, variant diffs, rollups, and conflict checks ([docs/MAP.md](docs/MAP.md)). Treat both as leads and read the source before citing.

Before you write or change code that calls a model in a loop, read [docs/HARNESS.md](docs/HARNESS.md): Claude Haiku goes over the Anthropic API, and a harness of your own fits in as one class.

## Start with the right corpus

Use the knowledge base (KB) named in the task. For example, an engineering prose index may live at `$HOME/.local/share/docmem/kb`. A project-specific KB may cover a narrower set of systems. Scope the question by program, vehicle, build or hardware revision, and operating mode where they affect the answer. Keep the prose KB and any SysML model DB distinct.

Run commands from the docmem repository root. The [README](README.md) explains the workflows and [WORK.md](WORK.md) covers setup. Use the installed CLI help for exact flags.

For a mixed engineering KB, configure `DOCMEM_CONFLUENCE_URL` and load the authorized Confluence token before reading Confluence passages. Keep the local bridge available for SharePoint, Polarion, and published Visio sources. Retrieval can need source credentials even with `--no-answer`.

```bash
DOCMEM="$PWD/.venv/bin/docmem"
KB="$HOME/.local/share/docmem/kb"
export DOCMEM_CONFLUENCE_URL=https://confluence.corp.example
"$DOCMEM" --help
"$DOCMEM" ask --help
```

## Find and verify evidence

1. **Find the exact item.** Use `catalog lookup` for a fast zero-URI-read local lookup across controlled part/spec IDs (`id_prefixes` in `docmem.json`), learned aliases, and engineering entities (exact and `DocEntity_name` fuzzy vector match). Use `identifiers` for a specific engineering ID (e.g. `BH`, `SY`, `AS`, `ITM`, `CAB`, `CAM`, `REQ`, `ICD`, `ECU`, `PCB`, `PN`, `BOM`). Use `kwsearch` for exact names, part numbers, port labels, acronyms, and revision strings. A catalog or identifier hit records a pointer; read its enclosing section to establish what the mention means.
2. **Find the mechanism or relationship.** Run `ask --no-answer --json --keywords --context section` for verified evidence combining semantic and keyword retrieval. Search the main question, then search the narrow missing facts separately, such as the source port, destination, signal direction, or applicable build. Use `--split` for questions spanning several named subjects. Use `--links` to follow source or shared links, and `--terms` for documents that share distinctive terms. When a SKOS ontology is loaded in the KB, `ask`, `find`, `trace`, and `refresh-topic` automatically use it (zero-LLM pivot expansion and concept breadcrumbs) to bridge siloed, unlinked documents—pass `--no-ontology` to opt out, or inspect corpus taxonomy coverage with `concepts --tree`. Verified hits are recorded in the demand-driven learned index by default (zero Lance writes on read); pass `--no-learn` for private queries, or use `catalog pin` to explicitly record a verified term-to-passage alias.
3. **Read across sections and documents.** Use `documents --uri` on a promising revision URI to read the entire indexed document in source order. Follow the referenced ICD, drawing, requirement, or part definition and read the target section. For a difficult issue, build an evidence trail across those sources. Each step should say which fact links it to the next.
4. **Verify before citing.** Use passages with read-back status `ok`. Treat changed, missing, or unavailable passages as gaps and record which revision or section you could not read. Cite the source title, revision URI, section path, and line or drawing page when available. A search result, catalog hit, or graph link points you to evidence. The verified passage supplies the claim. When a task needs an exhaustive list, enumerate the indexed documents or use a source inventory and state the scope of that list.

```bash
"$DOCMEM" catalog lookup --db "$KB" 'MulticamSplitter'
"$DOCMEM" identifiers --db "$KB" ITM-1001
"$DOCMEM" kwsearch --db "$KB" 'SYS-A logger simulated sensors'
"$DOCMEM" concepts --db "$KB" --tree
"$DOCMEM" ask --db "$KB" --no-answer --json --keywords --context section --links 5 \
  'Which interfaces connect the simulated sensors to the SYS-A B0 logger?'
"$DOCMEM" documents --db "$KB" --uri "$REVISION_URI"
```

Use `ask --diligent` when asking docmem's configured chat model to synthesize an answer with claim-level citations and explicit conflicts. Use `--hops` when that model should drive follow-up retrieval. Check the resulting citations before incorporating its conclusions.

## Compare components and build the technical description

- Identify each candidate by its engineering ID, part number, role, system variant, and source revision. Search each candidate separately. Search for what changes between variants, using terms from the sources and the relevant interface names.
- Compare the same attributes on both sides. Use function, inputs and outputs, interface and protocol, peer and direction, power or physical constraints, and applicable builds as relevant. Record differences, common behavior, conflicting statements, and missing evidence with a citation for each significant claim.
- Treat same-name matches, vector similarity, shared neighbors, and generated entity links as leads. Establish identity, equivalence, or substitutability from explicit evidence. Check operating conditions and interface constraints before carrying a conclusion from one variant to another.
- Describe the system boundary and context first. Then cover parts and roles, interfaces and flows, operating modes or variants, and governing requirements. Keep a trace from each important claim to evidence and mark inferences and open issues.

## Use Visio as evidence

```bash
"$DOCMEM" documents --db "$KB" --visio
"$DOCMEM" documents --db "$KB" --uri "$VISIO_REVISION_URI"
"$DOCMEM" media "$VISIO_FILE_TITLE"
```

`documents --visio` enumerates indexed published `File:…vsdx` revisions. For each selected entry, read its verified drawing information, embedded change log, AI-generated description, connectors, and shape text first. Resolve the PNG and original through `media`. Check that the returned text revision URI matches the indexed revision before combining them. The comparison concerns text revisions. When asset digests are available, verify the downloaded file against its own digest separately.

Give the vision model the PNG, the verified text, the drawing title and page, and a focused question. Ask it to check geometry, endpoints, and labels against the image. Carry source connector IDs and uncertainty into the result. Treat an inferred or unresolved endpoint as a candidate until confirmed. Retrieve the original `.vsdx` when you need native topology or a page other than the single published preview. Report missing images or revisions explicitly.

## Model from the evidence

- On large multi-project KBs, define a named working set first (`docmem scope --db "$KB" save <name> --title ... --exclude-title ...`) so unrelated programs/builds cannot leak into retrieval (`docmem find --db "$KB" --scope <name> ...`) or fact extraction. Use `docmem outline --db "$KB" H1` for a zero-URI-read table of contents and `docmem read --db "$KB" H1 H2` to verify multiple sections in one call.
- To stream verified, `rsysdsl`-aligned modeling facts (`part`, `attribute`, `connection`, `requirement`, `state`) one batch at a time with deterministic quote + numeric verification, run `docmem next-fact --db "$KB" --scope <name> --batch 3` (and `--export-kg out.json` for `rsysdsl reconcile`). `incomplete` in its answer names sections that could not be mined yet; call again later. `docmem query --scope <name>` asks the mined facts. Add `--section "<Doc › Section>"` (repeatable) to mine only a spec-dense section you found with `find`, instead of the scope's title order.
- Map components and roles to part definitions and usages, interface endpoints to ports, and supported flows and connections to the applicable model elements. Give variants explicit scope. Record the evidence for each meaningful relationship and carry unresolved interfaces and conflicting sources into a modeling issue list.
- To have a model write the rsysdsl model from a scope end to end, use the modeling agent loop in the rsysdsl repository (`tools/modeling_loop/`, see [docs/PIPELINE.md](docs/PIPELINE.md)); it calls these docmem commands.
- Use the target model repository's conventions for names, packages, provenance, and validation. If a model DB exists, inspect resolved elements with `model-show --db "$MODEL_DB" 'Qualified::Name'` and stored findings with `model-gaps --db "$MODEL_DB"`.
- If the project provides an alignment, use `ask --with-model "$ALIGN_DIR" --model-db "$MODEL_DB"` from the prose KB, or `ask --with-prose "$ALIGN_DIR" --prose-db "$KB"` from the model DB. Inspect whether a match was directly supported, propagated, or found by query. Validate proposed model elements and connections against the cited sources and the project's model checker. See [SysML v2 and alignment](README.md#sysml-v2-models-scan-sysml).
