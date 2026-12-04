# docmem Mini-Skill (for Small / Context-Limited Agents)

You only need **4 commands** to surf a `docmem` KB. Never guess flags or copy long URIs — use short handles (`H1`, `H2`, ...).

## Commands

1. **Find** (fast, zero URI reads — returns short handles `H1`, `H2`, ...; automatically uses loaded ontology concepts to surface unlinked cross-doc hits and show concept breadcrumbs; pass `--scope <name>` to restrict to a saved project scope, or `--no-ontology` to disable):
   ```bash
   docmem find --db "$KB" --scope <name> "<part ID, subsystem, or question>"
   ```
2. **Read** (verified read-back — always read before citing; check `[status: ok]`; supports multiple handles at once):
   ```bash
   docmem read --db "$KB" H1 H2
   ```
   Use `--full` only if the section was truncated and you need the whole document. Use `docmem outline --db "$KB" H1` for a zero-URI-read table of contents with per-section handles.
3. **Trace** (fast, zero URI reads — follow links, controlled IDs, ontology concepts, and mentioned entities; pass `--no-ontology` to disable concept hops):
   ```bash
   docmem trace --db "$KB" H1
   docmem trace --db "$KB" ITM-1042
   ```
   `trace` assigns new handles (`H5`, `H6`, ...) to linked and concept-sibling passages so you can `read` them next.
4. **Note** (save verified facts so you don't forget them across hops):
   ```bash
   docmem note --db "$KB" "Pyro-fuse cutoff <= 12 ms" --from H1
   docmem note --db "$KB"
   ```
   When pulling structured modeling facts from a scoped corpus, you can also run `docmem next-fact --db "$KB" --scope <name> --batch 3` to get verbatim-verified `part`/`attribute`/`connection`/`requirement`/`state` facts one batch at a time.

## Rules

- **Never cite a handle you haven't `read` with `[status: ok]`.** If `read` shows `changed` or `missing`, report it as a gap.
- **Don't re-read `(already read)` handles** — run `docmem note --db "$KB"` to review facts you already pinned.
- **If `find` returns 0 hits**, retry with a shorter keyword, a part ID (e.g. `ITM-1042`, `REQ-01`), or a broader subsystem name.
- **If a fact is not in any verified passage**, say so explicitly instead of guessing.
