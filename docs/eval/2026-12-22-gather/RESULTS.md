# A librarian harness for a small local model

Question: can Gemma 4 E2B (3 GB, on a 4-core CPU) do the librarian's work, if the harness is better?

Two collections: OreSat (35 files, 12 questions) and Apollo (401 articles, 10 questions). The score is the
share of checklist facts in the answer, graded by a second model, each answer graded twice.

| | OreSat | Apollo | contradictions |
|---|---|---|---|
| Gemma, free agent (guide + a simple loop, it decides every step) | 21-23% | not run | 7-11 in 12 answers |
| **Gemma, `docmem gather`** | **65-67%** | **69-71%** | 1 in 12, 1-2 in 10 |
| Haiku 5.5, `docmem gather` | 86-89% | 88% | 2 in 12, 3 in 10 |
| Haiku 5.5, free agent in Claude Code, with the map | about 92% | 93-95% | |

Gemma takes about 95 s per request with `gather` on the CPU, in 6 to 12 small calls. The last row comes from separate earlier runs.

## What we decided

- **A small local model uses `docmem gather`.** The harness triples what it finds.
- **Haiku or a stronger model stays a free agent** with `MINI_SKILL.md`, or `docmem librarian` outside Claude Code. The fixed steps hold it back a little.
- Even with `gather`, Gemma misses about a third of the facts. The output says that something may be missing.
  Use it to collect sourced facts offline, not as proof that something is not documented.

## Why it works

As a free agent Gemma stopped after one to four commands, answered from the overview without opening a document, and
copied the example path of the guide. It can say which of forty numbered lines matter. So code does the rest:

| Step that failed with the model | What `gather` does |
|---|---|
| writing the answer: of 83% of the facts collected, 47% were left in Gemma's own text | code prints the picked lines with their sources |
| comparing two tables: 0% | code compares them |
| opening the authority it had picked | code opens it in full |
| choosing among 700 to 1,600 lines | the embedding model keeps the nearest 160, a share for each search and component |
| subjects listed as "not covered" were reported as documented | they are not offered as facts |

## Limits of this test

- The steps were tuned on the OreSat questions. Apollo was untouched up to the last change (a share of the lines
  for every search and component), which came from reading its misses. Before it: Gemma 71-73%, Haiku 76-78%.
  So that change helped Haiku and not Gemma.
- The free agent ran in a small loop written for this test (15 commands, 40,000 characters of memory). A better loop could
  raise its score.
- Weakest with Gemma: overviews of a whole family (29%) and lists that need several documents (17-50%).
