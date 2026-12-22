# The librarian test, 2026-12-21

Can a small model (Haiku 5.5) that has only `docmem` and `MINI_SKILL.md` give another agent what it needs to model a
system? Corpus: 35 public OreSat files (web pages, card tables, YAML definitions). A larger model graded each answer
against a checklist. 12 precise questions (`precise.json`, 2 runs each) and 3 open requests of the kind "get me
everything I need to model X" (`open.json`, 82 checklist items, 2 or 4 runs each).

| | precise | open | calls, precise |
|---|---|---|---|
| before (old search, old skill) | 85% | 56% | |
| new search and job description, no map | 92% | 79% (runs 75 to 84) | 16 |
| + enrichment | 91% | 76% (74 to 78) | 14 |
| + map built from all documents | 92% | 84% (81 to 90) | 11 |
| + enrichment and map | 89% | 79% (72 to 87) | 12 |
| built map + additions from 12 other questions (`growth.json`) | 92% | 84% (80 to 88) | 12 |
| map from those additions alone, no build | 89% | 76% (74 to 77) | 16 |
| map built in two steps, names fixed after step one | 90% | 79% (77 to 82) | 13 |
| the same, all names joined afresh | not run | 85% (80 to 91) | |

Runs differ by up to 10 points on the open requests, so differences under about 5 points mean nothing here.

## What it says

- **Most of the gain came from the search fixes and from telling the librarian its job.**
- **The map adds a smaller gain on open requests, and saves a third of the commands on precise questions.**
- **Enrichment (LLM entities, summaries, relations) added nothing measurable.** It cost about as many model calls as the map.
- **A librarian can make the map, by reading every document once, not by answering questions.** 12 answered questions
  gave 35 facts, against 700 to 770 from the build. A thin card also misled: the agent took it for complete and missed
  a contradiction (processor question, 100% to 50%). Such cards now carry a warning.
- **The map should grow with new documents.** Only new files are read. Names must be joined afresh, or one component
  ends up on several cards.
- **Additions from readers are worth keeping as corrections**, not as the way to fill the map: on a built map 12 questions
  gave 7 facts and 4 gaps. They read as true to the source when checked by eye, and they include a battery capacity
  disagreement (37 and 38 Wh) that the first build missed. They did not change the scores.

## Not tested

A corpus of hundreds of documents with the map; whether the rest of the modeling loop gains from it; corrections
(`--wrong`), which no agent used.
