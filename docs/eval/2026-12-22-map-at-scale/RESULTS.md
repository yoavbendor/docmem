# The system map on 401 articles (Apollo)

The knowledge base holds 401 encyclopedia articles around the Apollo programme, enriched. Haiku 5.5 built
the map and answered the questions through Claude Code with `MINI_SKILL.md`. A second model call graded each
answer against a checklist written from the articles.

## Building the map

| | |
|---|---|
| sorted by name and headings | 3 calls: 91 to read, 109 background, 201 off topic |
| model calls, time | 163 calls, 43 minutes (12 at a time) |
| in the map | 5,981 facts, 1,779 names, 78 conflicts, 558 open or failed points |
| claims refused | 42, because their numbers are not in the source |

## Answers with and without the map

| Checklist facts found | no map | map, first run | map, after the fixes below |
|---|---|---|---|
| 10 precise questions, 2 runs each | 90% | 95% | 93% |
| 3 "everything about" questions, 2 runs each | 93% | 91% | 91% |
| 3 questions across many articles, 3 runs each | 79% | 78% | 80% |
| commands per precise answer | 11.3 | 8.6 | 9.1 |

Differences of under about 5 points are noise at this number of runs. So on a collection of well-written
articles, where search alone already finds most facts, **the map saves commands on precise questions but does
not raise the quality of broad answers.** On the 35-file product collection (`../2026-12-21-librarian/`), where
facts are spread over tables, configuration files and web pages, it helped a little on open requests, also within
the range of noise.

## What the test showed, and what changed

| Found | Changed |
|---|---|
| Cards of large components reach 26 KB | `--words "mass thrust"` keeps the facts with one of the words |
| The mass of an assembly is recorded on the cards of its parts, and readers did not go there | a filtered card also shows its parts' facts with those words |
| 558 open points and 489 interfaces, with no command that lists them all | `docmem map show --list open`, `interfaces`, `conflicts`, ... |
| Readers asked for the same long list up to eight times, because their tool cut it | lists come in pages |
| Versions of a spacesuit were described as versions of the spacecraft | the joining step sees which variant names belong to one component only (not yet checked on a new build) |
| `docmem read unit_b/cards.csv`, the name the map gives for an authority, was refused | a document's name opens the whole document |

The questions are in `precise.json`, `open.json` and `across.json`. The "after" column was measured before the
last change, and on the same questions that led to the fixes.
