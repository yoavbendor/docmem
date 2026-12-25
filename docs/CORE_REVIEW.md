# Core review: scan, index, store, retrieval

A review of docmem's core code and data structures. Every bug below was reproduced on the code before the change
(commit `2e75904`). `tests/test_core_integrity.py` holds the tests: they fail there and pass now, except a few that guard
what was already right.

The data model itself is sound: byte spans with hashes, content-based passage IDs, one graph table for nodes and one
for edges, one vector table per embedded field. The problems were in how writes were ordered, in what an update left
behind, and in lookups that read whole tables.

## Plan, in order of harm

1. Nothing may be lost silently (interrupted, failed or concurrent writes).
2. Nothing may be shown as verified that is not.
3. An updated index must equal a fresh one.
4. The scanner must not drop or misplace text.
5. Search must not hide failures or matches.
6. Remove the quadratic steps, then repeated code.

All six are done.

## Bugs fixed

### Lost or mixed-up data

| Bug | Effect before | Now |
|---|---|---|
| The document's hash was stored before its vectors and keywords | After an embedding failure or a crash, the next run called the document "unchanged"; it was never searchable | Texts are embedded before anything is written, and the hash is written last |
| A crash while a changed document was being replaced | Half-old, half-new content, taken as complete if the file was then reverted | The stored hash is blanked first; the next run does that document again |
| Two processes writing the keyword index took the same passage numbers | A search for "pump" returned the passage about "valve" | A lock, and numbers given out at the write |
| Two map builds at once wrote the same files | One crashed, both paid the model for the same documents, and the last overview could miss documents | One build at a time: a second waits, then reads only what is left |
| A crash between the two keyword tables | The passage could never be found by keyword | Detected when the index is opened, and written again |
| `upgrade-enrichment` deleted the old enrichment even when every model call failed, and dropped the original file name | Lost summaries, entities and names | The old enrichment stays, `docs_failed` counts it, all file fields are kept |

### Unverified text shown as "ok"

| Bug | Now |
|---|---|
| `read`, `get-next-section` and export returned the *new* text of an edited local file with status `ok` | The file is checked against the indexed hash: `changed`, without text |

### Stale data after an update

Moved units kept old offsets, renamed headings kept old vectors, titles kept old vectors, and `--prune` left summaries,
entities and centroids behind. A test now makes random edits and compares the updated index with a fresh one: nodes,
edges, vectors and keyword results are the same.

### Scanner

| Input | Before |
|---|---|
| Text directly after front matter, with no blank line | The first paragraph was dropped |
| A code block fenced with four backticks that holds one with three | `#` comments inside became headings |
| `# Learn C#` | Became "Learn C" |
| A file that starts with a byte order mark | Lost its title |
| One damaged file | Stopped the scan. Now it is reported and skipped, and `--prune` keeps what is indexed of it |

### Search

| Bug | Now |
|---|---|
| `ask --links N` with an answering model crashed | Fixed (a variable was used twice) |
| `find` in a small scope of a large KB showed few or no hits | The scope itself is searched when too few hits fall inside it |
| `find` said "No matches" when the search had failed | A visible warning with the reason |
| `--no-embed-entities` was ignored | Obeyed |
| `rare_terms` listed a term once per segment, with a wrong weight | Merged |

## Speed

Measured on one machine, old and new code one after the other, with a stand-in embedder (so without model time).

| Step | Before | After |
|---|---|---|
| Scan one 3.5 MB file with 20,000 sections | 32.0 s | 0.4 s |
| Index 2,500 new documents | 28.6 s | 21.8 s |
| Index again, nothing changed: 1,000 documents | 2.5 s | 0.12 s |
| Index again, nothing changed: 2,500 documents | 12.5 s | 0.36 s |
| Update 150 of 1,500 documents | 5.7 s | 1.7 s |
| Read 50 passages of one HTML file | 50 renderings | 1 rendering |

`tools/eval_hierarchy.py` gives the same retrieval quality before and after. A search in a very small scope takes a few
hundredths of a second longer, because it now looks inside the scope.

What changed in the data structures:

- Lookup indexes (BTree) on node `id` and `name`, edge `src` and `dst`, keyword `num` and `term`. Node and edge tables
  under 5,000 rows go without. Existing KBs get them at the next index run.
- The hashes of all documents are read once per run, not once per document.
- The keyword index is scored on flat arrays, and compacts itself when over a quarter of its rows are deleted.
- Section ends and line numbers are computed in one pass.

## What behaves differently

- **After an edit anywhere in a local file**, reading any whole section of it says `changed` until it is indexed again.
  Single passages are still checked by their own hash.
- **Renaming a heading** embeds (and, with enrichment, enriches) the passages under it again: the heading is part of
  what is embedded.
- **An interrupted update** embeds and enriches the documents it was changing again.
- **A KB that an old bug has already damaged** is not repaired by a normal run. Scan everything again and index it with
  `--force`: missing vectors and mixed-up keywords are written again (tested on KBs damaged by the old code). What an
  old `--prune` left behind stays; only a new KB is free of it.
- **Files with the scanner cases above** keep their old index until they change, or until `--force`.

## Left as it is

- Link targets that nothing links to any more stay as unused nodes.
- If an update is interrupted and the file is then reverted, some unused vector and keyword rows stay.
- Centroids are computed again at each run of a KB with a hierarchy, even when nothing changed. Skipping this safely
  needs its own "done" mark.
- The map and cards were JSON files next to the store. They are in Lance tables now ([where](MAP.md#where-it-is-stored)).
