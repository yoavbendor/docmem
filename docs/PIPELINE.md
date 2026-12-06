# From documents to a SysML model

The modeling agent loop is part of **rsysdsl**, not docmem. The pipeline page, the loop
(`modeling_agent_loop.py`) and the one-command runner (`model_from_docs.py`) are in the rsysdsl repository:

- `docs/PIPELINE.md`: phases, tools and what each check guarantees.
- `tools/modeling_loop/`: the loop, its runner, its tests and how to run them.

docmem's part is the knowledge base the loop reads: `docmem scan` (with readers), `docmem index`,
`docmem scope save`, and the research commands the agent calls (`find`, `read`, `trace`, `note`, `next-fact`,
`scope sections`), described for the agent in [MINI_SKILL.md](../MINI_SKILL.md). The loop also imports the docmem
Python package (`docmem.llm`, `docmem.facts.variant_tag`), so run it with a Python that has docmem installed,
such as this repository's `.venv`.

Run scripts under `docs/eval/` from before 2026-12-06 call `tools/modeling_agent_loop.py` in this repository;
that file is now `tools/modeling_loop/modeling_agent_loop.py` in rsysdsl (same flags; `--rsysdsl-repo` defaults
to the rsysdsl checkout it runs from).
