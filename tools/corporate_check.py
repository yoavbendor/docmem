"""Run docmem's wiki pipeline over the corporate-shaped corpus (tools/corporate_corpus.py) and check what a reader
of the wiki would need to conclude, against the corpus's truth.json.

    python3 tools/corporate_check.py OUT     # writes the corpus, the KB, the export and the vault under OUT

Offline: embeddings are a deterministic hash, no model is called. Each check prints PASS, GAP (a known shape
docmem does not handle yet) or FAIL; the exit status is 1 when any check FAILs. tests/test_corporate_corpus.py
runs the same checks under pytest.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import re
import stat
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import corporate_corpus  # noqa: E402

SCOPE = "skid"


class HashEmbedder:
    spec, dims = "fake:corporate", 32

    def embed(self, texts, *, batch_size=None):
        out = []
        for t in texts:
            v = np.zeros(self.dims, dtype=np.float32)
            for w in str(t).lower().split():
                v[sum(map(ord, w)) % self.dims] += 1.0
            out.append(v / (float(np.linalg.norm(v)) or 1.0))
        return out


def scan_lines(corpus: Path) -> list[str]:
    from docmem import scan
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        scan.main(["--reader", "all", str(corpus)])
    return buf.getvalue().splitlines()


def _passages(lines):
    return [r["text"] for r in map(json.loads, lines) if r.get("type") == "passage"]


def build(out: Path) -> dict:
    """Corpus -> KB -> saved scope -> export -> vault. Returns the paths and the truth."""
    from docmem import export, facts, index, kb as kb_mod, sources, store, vault
    truth = corporate_corpus.write(out)
    corpus, db = out / "corpus", out / "kb"
    db.mkdir(parents=True, exist_ok=True)
    cfg = {"protocol": 1, "store": store.STORE_FORMAT, "embed": HashEmbedder.spec, "dims": HashEmbedder.dims,
           "id_prefixes": list(store.DEFAULT_ID_PREFIXES), "embed_entities": True}
    (db / "docmem.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    saved = (sources._disk_cache, store._cfg, store._kb, store.configure)
    try:
        sources._disk_cache = None
        store._cfg = cfg
        kb = kb_mod.KB(db, HashEmbedder())
        store._kb, store.configure = kb, (lambda *a, **kw: None)
        lines = scan_lines(corpus)
        asyncio.run(index.run(lines, index.parser().parse_args(
            ["--db", str(db), "--no-enrich", "--no-keywords"])))
        data = asyncio.run(facts.build_scope(kb, uri_prefixes=[corpus.resolve().as_uri()]))
        data["name"] = SCOPE
        facts._write_private_json(facts.scope_path(db, SCOPE), data)
        with contextlib.redirect_stdout(io.StringIO()):
            export.main(["--db", str(db), "--quiet", SCOPE, str(out / "export")])
    finally:
        sources._disk_cache, store._cfg, store._kb, store.configure = saved
    vault.write_vault(out / "export", out / "vault")
    return {"out": out, "corpus": corpus, "export": out / "export", "vault": out / "vault", "truth": truth,
            "passages": _passages(lines)}


# --- checks: each returns (ok, detail) -------------------------------------------------------------------------

def _docs(run):
    return [json.loads(line) for line in (run["export"] / "documents.jsonl").read_text().splitlines() if line]


def _notes(run):
    return {p.relative_to(run["vault"]).as_posix(): p.read_text(encoding="utf-8")
            for p in run["vault"].rglob("*.md")}


def _source_of(text):
    """The corpus-relative path of the file a note was made from (its front matter's `source:`)."""
    m = re.search(r"^source: (\S+)$", text, re.M)
    path = unquote(urlsplit(m.group(1)).path) if m else ""
    return path.split("/corpus/", 1)[-1] if "/corpus/" in path else None


def _note_for(run, key):
    """The vault note made from corpus file ``key``, found by its source path: names and folder names repeat
    (Engineering/, Engineering/Archive/ and Engineering/Drafts/ each hold a System Specification)."""
    rel = run["truth"]["files"][key]
    return [(n, t) for n, t in _notes(run).items() if _source_of(t) == rel]


def every_document_exported(run):
    docs = _docs(run)
    bad = [d.get("title") for d in docs if d.get("status") not in (None, "ok")]
    return len(docs) == len(run["truth"]["files"]) and not bad, f"{len(docs)} documents, not ok: {bad}"


def _flat(text):
    """Text as a reader sees it: markdown links as their label, whitespace collapsed."""
    return re.sub(r"\s+", " ", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)).strip()


def every_passage_in_vault(run):
    """Each passage the scan read is somewhere in the vault: no text is lost between the index and the notes.
    Worksheet rows are left out: the vault writes them as a table, not as the row records the index holds."""
    text = _flat("\n".join(_notes(run).values()))
    prose = [p for p in run["passages"] if not re.match(r'(Inferred header row|\{"worksheet")', p)]
    lost = [p[:60] for p in prose if _flat(p) not in text]
    return not lost, f"{len(prose)} passages, lost: {lost}"


def same_name_notes_distinct(run):
    names = [n for n in _notes(run) if "ICD" in n and "Thermal" not in n and "index" not in n.lower()]
    folders = {"SKID-B0", "SKID-B1", "Archive"}
    seen = {f for f in folders if any(f in n for n in names)}
    return seen == folders, f"ICD notes: {sorted(names)}"


def wide_row_kept(run):
    w = run["truth"]["wide_row"]
    text = "\n".join(t for n, t in _notes(run).items() if "BOM" in n)
    return w["text"] in text and w["column"] in text, f"'{w['text']}' under column {w['column']!r}"


def requirement_ids_present(run):
    text = "\n".join(t for n, t in _notes(run).items() if "requirements" in n.lower())
    missing = [r for r in run["truth"]["requirements"] if r not in text]
    return not missing, f"missing: {missing}"


def vault_private(run):
    loose = [p for p in [run["vault"], *run["vault"].rglob("*")] if p.is_dir()
             and stat.S_IMODE(p.stat().st_mode) & 0o077]
    return not loose, f"folders readable by others: {len(loose)}"


def variant_values_present(run):
    text = "\n".join(_notes(run).values())
    missing = [f"{v}: {val}" for v, vals in run["truth"]["variant_values"].items() for val in vals.values()
               if val not in text]
    return not missing, f"missing: {missing}"


STATUS_WORDS = re.compile(r"\b(superseded|draft|archived|not current|proposed)\b", re.I)


def old_revisions_marked(run):
    """A note made from an Archive/ or Drafts/ file says so before its first section, so a reader citing it knows
    the value is not the current one."""
    unmarked = []
    for key in (*run["truth"]["superseded"], *run["truth"]["proposed"]):
        hits = _note_for(run, key)
        head = hits[0][1].split("\n## ", 1)[0] if hits else ""
        if not hits or not STATUS_WORDS.search(head):
            unmarked.append(key)
    return not unmarked, f"not marked before the first section: {unmarked}"


def current_not_marked(run):
    """The current documents carry no revision status: marking everything old would hide the values that count."""
    marked = []
    for key in run["truth"]["current"]:
        hits = _note_for(run, key)
        if not hits or "revision_status:" in hits[0][1].split("\n---\n", 1)[0]:
            marked.append(key)
    return not marked, f"marked as not current: {marked}"


def source_folder_in_note(run):
    """Each note names the folder its file came from (Interfaces/SKID-B1), so a note's text tells variants apart."""
    missing = []
    for key, rel in run["truth"]["files"].items():
        folder = str(Path(rel).parent.relative_to(corporate_corpus.ROOT))
        hits = _note_for(run, key)
        if not hits or folder not in hits[0][1]:
            missing.append(key)
    return not missing, f"no source folder in: {missing}"


def copies_linked(run):
    """Files that are one document in two formats (PDF and HTML) are linked to each other in the vault."""
    unlinked = []
    for group in run["truth"]["same_document"]:
        notes = [_note_for(run, k) for k in group]
        names = [h[0][0].rsplit("/", 1)[-1][:-3] if h else None for h in notes]
        for (hits, other) in zip(notes, reversed(names)):
            if not hits or not other or f"[[{other}" not in hits[0][1]:
                unlinked.append(group)
                break
    return not unlinked, f"not linked: {unlinked}"


def conflicts_flagged(run):
    """A value two current documents state differently is flagged in the vault (not left for the modeller to find)."""
    text = "\n".join(_notes(run).values()).lower()
    flagged = [c for c in run["truth"]["conflicts"] if "conflict" in text and c["element"] in text]
    return len(flagged) == len(run["truth"]["conflicts"]), f"flagged {len(flagged)}"


# name -> (check, known gap reason or None)
CHECKS = {
    "every document exported": (every_document_exported, None),
    "every scanned passage reaches the vault": (every_passage_in_vault, None),
    "same-named files get distinct notes": (same_name_notes_distinct, None),
    "a 20-column row is kept whole": (wide_row_kept, None),
    "requirement IDs are in the vault": (requirement_ids_present, None),
    "vault folders are private": (vault_private, None),
    "every variant value is in the vault": (variant_values_present, None),
    "old revisions are marked": (old_revisions_marked, None),
    "current documents are not marked": (current_not_marked, None),
    "the source folder is in the note": (source_folder_in_note, None),
    "PDF and HTML copies are linked": (copies_linked, None),
    "conflicting values are flagged": (conflicts_flagged,
                                       "docmem does not compare values across documents (the model loop's "
                                       "conflict finder does)"),
}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        raise SystemExit(__doc__)
    run = build(Path(argv[0]))
    failed = 0
    for name, (check, gap) in CHECKS.items():
        ok, detail = check(run)
        label = "PASS" if ok else ("GAP " if gap else "FAIL")
        failed += label == "FAIL"
        print(f"{label} {name}: {detail}" + (f"  [{gap}]" if gap and not ok else ""))
    print(f"vault: {run['vault']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
