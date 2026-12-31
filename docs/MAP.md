# The system map and its cards

## What it is

The system map is a short description of the system that a knowledge base (KB) is about, made from its documents. It
answers the questions a reader has *before* a search: What is this system? Which versions of it exist? What is it made
of? Which document do I trust for what? Where do the sources disagree, and what do they not say?

`docmem find` finds passages for someone who knows what to ask. The map tells them what to ask.

It has two levels:

| | Command | Size | Use |
|---|---|---|---|
| **overview** | `docmem map show` | one to two pages, also for a large KB | find your way |
| **card** | `docmem map show "inlet pump"` | one per component, grows with what is known | collect the facts |

`docmem map find "what limits the flow"` gives the single claims nearest in meaning, with their sources, when you do not
know which component to ask for. `map show` does the same for a name that has no card.

The map holds claims and line numbers, not copies of the text. It is a guide to the documents, not a source. Read the
cited line before you rely on a fact.

## Where it helps

- **Open requests**: "get me everything I need to model X". Search finds the good hits and misses the topics nobody
  thought to search for. The overview and the cards show them.
- **Lists and counts**: which parts exist, how many, in which version.
- **Product lines**: the versions stay apart, and an equal value is shown once with all versions it holds for.
- **Contradictions**: two documents that disagree are named with both sources. One search rarely shows both.
- **What is missing**: the map names subjects no document covers, so the reader can stop searching and ask for a source.
- **Fewer steps** for a small agent that starts without knowledge of the system.

It helps little with a single precise question that names its subject: search alone does that well. It is not needed for
a KB of a few pages.

## How it is built

```
documents ──► 1 sort ──► 2 read ──► 3 join names ──► 4 overview ──► 5 conflicts ──► overview + cards
              (large KB)  one record   versions,        what matters    per component     ▲
                          per document one name each                                      │
                                                           readers: docmem map add ───────┘
```

1. **Sort** (from 60 documents, or with `--about "<the system>"`): the model sees names and chapter headings, and picks
   the documents about the system. Others are not read. `--every` reads all.
2. **Read**: each document once, one model call per 24,000 characters. The result is a record: what the document is,
   its components, facts, interfaces and open points, each with its line. A claim is dropped when its numbers are not
   in the document.
3. **Join names**: "ctrl_board", "Control Board" and "main controller" become one component when they are certainly the
   same. Versions get one name too.
4. **Overview**: the model picks the main components, the key documents and the subjects that are not covered.
5. **Conflicts**: statements about one component from different sources are compared.

A later build reads only new and changed documents, then repeats steps 3 to 5. So the map grows with the KB.

One build runs at a time on a KB. A second one says so, waits, and then reads only what the first has not. Readers can
add to the map while a build runs. To read faster, give one build more `--workers`.

## The overview

| Section | Content |
|---|---|
| System | what the system is, in a few sentences |
| Variants | the versions of the system, with one line each |
| Documents | what each is, and which one to use for what |
| Components | the main blocks, with the versions they are in, how many, what they belong to and how many facts are known |
| Interfaces | connections with both ends stated |
| Sources that disagree | the contradiction and both sources |
| Not covered | subjects no document seems to cover: search before you rely on it |
| Open or broken | what the documents themselves call undecided or failed |

Every section has a maximum length. What does not fit is in the cards, or in full with
`docmem map show --list documents|components|interfaces|conflicts|gaps|open`. `--words "mass thrust"` keeps only the entries
that have one of the words, in a list or in a card.

## A card

A card collects everything known about one component from all documents. (Invented example.)

```
# Inlet pump
Also called: pump_1, P1, feed pump
In variants: Rig A ×1, Rig B ×2
Part of: feed system
Has parts: motor, relief valve
See also the cards: pump controller (6)

## Facts (ID, statement, [variant], source)
- F3a91c2 rated flow: 40 l/min [Rig A, Rig B] `rig_a/parts.csv:4`, `rig_b/parts.csv:4`
- F77b0e1 rated voltage: 24 V [Rig A] `rig_a/parts.csv:4`
- F01d9aa rated voltage: 28 V [Rig B] `rig_b/parts.csv:4`
- A5c2f10 the relief valve opens at 8 bar `manual.md:118`

## Interfaces
- pump bus: pump controller → inlet pump, CAN (address 0x21) `base/pump.yaml:12`

## Sources that disagree
- Mass is 3.1 kg in the parts list and 3.4 kg in the manual (F5e0c77, F90ab12)
```

- **ID**: `F…` came from the build, `A…` was added by a reader. A correction names the ID.
- **[variant]**: the versions a fact holds for. None means that the document does not say.
- **Source**: `docmem read rig_a/parts.csv:4` shows that line, checked against the file.
- **See also** points to cards with a similar name that were not certain to be the same thing.
- `REPORTED WRONG`: a reader found that the source says something else. `STALE`: the source changed after a reader's
  addition.
- **"Only what readers happened to add"**: no build has read the documents about this component. Search for the rest.

## What readers add

```bash
docmem map add "The relief valve opens at 8 bar" --about "inlet pump" --from H3
docmem map add "Mass is 3.1 kg or 3.4 kg" --about "inlet pump" --conflict --from H3 --from H7
docmem map add "No document gives the start current" --gap --searched "start current" --searched "inrush" --searched "peak current"
docmem map add "The manual says 9 bar" --wrong A5c2f10 --from H9
```

The reader must have read the source in the same session, the numbers must be in it, and a repeat is refused. Additions
correct and complete a map; they do not replace the build. Additions never change how search ranks.

## Where it is stored

The map is in Lance tables in `<KB>/store`, next to the index:

| Table | A row is |
|---|---|
| `map_documents` | a document that was read: what it is, what it is the authority for |
| `map_claims` | a component, fact or interface a document states: typed columns, a vector, and a link to its source |
| `map_joined` | what joining them decided: names, versions, overview, conflicts, gaps |
| `map_triage` | which documents were chosen, and the subject |
| `map_added` | what a reader added, with a vector |

The link is a Lance `blob.v2` reference, as passages have it: to the line in a text file, and to the whole file for a
PDF or another file that is converted first. The vectors serve `map find`; how `docmem find` ranks does not change.

A card is not stored. It is put together from the claims when it is shown, so an addition is in it at once.

While a build runs, readers see each document's old record or its new one, never a mixture. A build that is stopped
keeps what it has read. `docmem compact` also tidies these tables.

To start again, delete the `map_*` folders in `<KB>/store` while nothing uses the KB: the documents and the index are
untouched, but readers' additions are lost. A map made by an older docmem (`<KB>/map`) is not read: build it again.

## Symbolic queries (`docmem query`)

When a question needs multi-hop joins, transitive hierarchy/connectivity, variant comparisons, multiplicity-aware SI
rollups, or deterministic unit- and bound-aware conflict checks over the compiled map, run `docmem query`:

```bash
docmem query --formalism                                             # predicates, rules, presets, and examples
docmem query --db "$KB" --schema --atoms pump                        # canonical parts, variants, and attributes
docmem query --db "$KB" --tree "Feed System"                         # transitive BOM subtree with counts & sources
docmem query --db "$KB" --paths PDU --to Motor                       # multi-hop signal/power chains with sources
docmem query --db "$KB" --diff "Rig A" "Rig B"                       # deterministic variant delta table
docmem query --db "$KB" --rollup mass --under "Feed System" --variant "Rig B"
docmem query --db "$KB" --conflicts --verify                         # SI-, temperature-, & bound-aware conflicts
docmem query --db "$KB" 'fact(P, part_of_trans, feed_system), fact(P, power, V).' --proof
```

- **Small-model friendly:** `fact(Subject, Relation, Object)` and `stmt(Id, Subject, Relation, Object)` expose a uniform
  3/4-argument view across parts, attributes (canonical and as-written synonyms), connections, and requirements, and
  missing atoms or wrong arities emit actionable `fix:` / `hint:` suggestions instead of silent failures.
- **Conflicts** are quantities of one part and variant that cannot both hold, in any units: `52 W` against `max 50 W`, not
  `45 W`. They are candidates, so read both sources. Text is not compared; the conflicts `map build` found are in
  `known_conflict`.
- **Totals** (`--rollup`) add up mass, power, energy, data size and cost, times the counts; a "unit mass" is the mass of one. A limit (`max 50 W`), a value
  the documents disagree on and a part without a value are named and not added; `complete` means that there is none.
- **Variants:** a path or a chain of parts holds in one variant as a whole. `--diff` lists apart what only one variant states:
  the documents may just not say it of the other.
- **`--verify`** reads each cited source again, as `docmem read` does, and marks it `ok`, `changed`, `missing`, `unavailable` or
  `unverified` (nothing to compare with). It works for queries, `--conflicts`, `--tree`, `--paths`, `--diff` and `--rollup`; a path
  is only `ok` when every hop is. It says that the source is unchanged, not that it supports the claim.
- `docmem librarian` and `docmem gather` do not use these queries: whether they improve a model's answers is not measured; `tools/query_eval.py`
  asks the same questions with and without them.
- The answers are as good as the map. A small local model skips values and joins names that differ: read `--schema` first.
- Pass `--scope <name>` to add the facts that `docmem next-fact` mined from that scope (also `req` and `state_trans`), given out or
  still queued. They come on top of the whole map: the scope does not narrow the map's own facts. A name such as "not stated" or
  "TBD" leaves that end of a connection open, so nothing is joined through it.
- Pass `--facts` to inspect the compiled facts. An empty result means that the map has no such fact, not that it is not so:
  go on with `docmem find` and `docmem read`.

## Limits

- The model decides what is a component and which names are the same. Look at the overview once after a build.
- Two builds of the same documents differ in wording and grouping.
- "Not covered" and "disagree" are leads, not proof.
- On well-written articles, where search alone finds most facts, the map saves commands but does not make broad answers
  better ([results on 401 articles](eval/2026-12-22-map-at-scale/RESULTS.md)).
