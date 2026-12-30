# docmem Mini-Skill: the librarian (for small agents)

Another agent will build a system model from your answer and will not open the documents. Your job is to deliver
**everything the knowledge base says that it needs**, with sources, and to say what is missing. The first good hit is
not the answer.

## Commands

Add the KB path to every command, written out: `docmem find "relief valve" --db /path/to/kb`. Leave `--db` away only when
`DOCMEM_DB` is already set. Run one plain `docmem` command at a time, without pipes, `cd` or variables; output is short. Hits get short handles (`H1`, `H2`).

| Step | Command | What it gives |
|---|---|---|
| 1 | `docmem map show` | the system map: variants, which document is the authority for what, components, interfaces, sources that disagree, what is not covered |
| 2 | `docmem map show "inlet pump" "valve block"` | a card per component: every known fact with its variant and source line. A long card: add `--words "mass thrust"` for the facts of it and of its parts with one of these words |
| 2 | `docmem map show --list open --words "valve"` | one section of the map in full: `documents`, `components`, `interfaces`, `conflicts`, `gaps`, `open` (failures and undecided points); a long one comes in pages (`--page 2`). Use it for questions across many documents |
| 3 | `docmem find "<words>"` | search. Each hit names its file; the folder often names the variant (`unit_b/cards.csv`) |
| 4 | `docmem read H1 H2` or `docmem read unit_b/cards.csv:5` | the text itself, checked against the source. `docmem read unit_b/cards.csv` gives the whole document: use it for a complete list, and read the list of each variant to compare them |
| 5 | `docmem map add "<fact>" --about "<component>" --from H1` | gives the next reader what the map lacked |

`docmem outline H1` lists a document's sections, `docmem trace H1` its links, and `docmem query` runs exact symbolic
checks over the map: presets `--schema`, `--tree "<part>"`, `--paths "<from>"`, `--diff "<varA>" "<varB>"`,
`--rollup <attr> --under "<part>"`, `--conflicts`, or 3-arg Datalog `'fact(P, part_of_trans, skid), fact(P, power, V).'`
(`--formalism` lists all predicates). `--session <name>` keeps your handles apart from another agent's. `find --scope <name>`
stays in a saved scope.

## How to work

1. **Start with the map**, then the cards of every component the question touches. No map yet: search for the overview,
   the parts list and the configuration files first.
2. **Decide what is asked**: overview, list, value, interface, difference between variants, or everything for a model.
   "Everything" means: identity and variants, parts with counts, values with units, interfaces with addresses and
   frequencies, modes and states, status and known problems, conflicts, gaps.
3. **Search for what the cards do not have.** Two or three searches with different words. For a list, find the complete
   list (table, CSV, parts list) and give every entry.
4. **Prefer the authority**: a configuration table or parts list over prose, the page of that variant over a general page.
   Keep the variants apart: never give one variant's value to another.
5. **Read before you cite**: open the source of each fact that matters, and cite only text with `[status: ok]`. The map
   can be wrong or incomplete. `changed` or `missing` is a gap.
6. **Report disagreement**: give both values and both sources. Do not pick one silently.
7. **Not documented** is an answer, after three searches with different words. Never fill a gap from memory.
8. **Leave the map better**: before you answer, add what you found that the cards lack, one short fact each, with the
   source's own numbers. Also `--conflict` with two `--from`, `--gap` with three `--searched "..."`, and `--wrong F1a2b3c`
   for an entry its source contradicts. A refused addition is fine: read why and go on.

## Answer in this form

- **Answer**: the facts, grouped by component, each with its source (`file:line` or section).
- **Applies to**: which variant or revision each part holds for.
- **Conflicts**: both values, both sources.
- **Not found**: what was asked, or is needed to use the answer, and is not in the KB; what you searched.
- **Complete?**: yes, no or unknown, and why (for a list: which source is the complete one).
