"""Index pages for a vault: every term with the notes and sections it occurs in.

Written by `docmem vault` under <scope>/_index/, one page per kind of term, grouped by first letter:

    Identifiers    controlled IDs (REQ-123, CAB 7) found in the section text, by the database's ID prefixes
    Concepts       concepts `docmem improve` merged across documents, matched by name and other names
    Ontology       ontology concepts `docmem classify` linked documents and sections to (by meaning, with
                   the similarity score; not a text match)
    Learned terms  the catalog's learned aliases
    Phrases        terms you choose (--terms FILE), each with its other names
    Topics         link targets: every page the sections link to, in the vault or not

Terms are matched in the exported (verified) section text: whole words, ignoring case; link URLs and
image paths are not searched. An entry lists each section with its number of mentions, in export order.
"""

import re
from collections import Counter, defaultdict

import yaml

from . import identifiers

LINK_KINDS = ("wiki", "url", "confluence", "file")
URL_PART = re.compile(r"\]\([^)\n]*\)")
HEADING_UNSAFE = re.compile(r"[#|^\[\]\n]")
LABEL_UNSAFE = str.maketrans({"|": "-", "[": "(", "]": ")"})
SEP = " › "


def read_terms_file(path):
    """Phrases from a file: one per line, `Term = other name; other name`, `#` starts a comment line."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, rest = line.partition("=")
        name = name.strip()
        if name:
            out.append({"name": name, "aliases": [a.strip() for a in rest.split(";") if a.strip()]})
    return out


def phrase_matcher(entries, min_len=2):
    """(pattern, {casefolded variant: entry name}) for entries with a name and aliases; None if empty."""
    variant = {}
    for e in entries:
        for v in [e["name"], *e.get("aliases", [])]:
            v = re.sub(r"\s+", " ", str(v)).strip()
            if len(v) >= min_len:
                variant.setdefault(v.casefold(), e["name"])
    if not variant:
        return None, {}
    body = "|".join(re.escape(v).replace(r"\ ", r"\s+") for v in sorted(variant, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.IGNORECASE), variant


def searchable(text):
    return URL_PART.sub("]", text)


class Index:
    def __init__(self, note_form, sections, paths, heading_subpath, max_refs=200):
        self.note_form, self.max_refs = note_form, max_refs
        self.order = {}
        self.where = {}
        for uri, ss in sections.items():  # sections are in export order
            for s in ss:
                self.order[s["section_id"]] = len(self.order)
                self.where[s["section_id"]] = (uri, s["path"], heading_subpath(s["path"], paths.get(uri, [])))

    def section_link(self, sid):
        uri, path, sub = self.where[sid]
        target = self.note_form(uri) + (f"#{sub}" if sub else "")
        return f"[[{target}|{path.translate(LABEL_UNSAFE)}]]"

    def page(self, title, intro, entries):
        """entries: {term: (header or "", Counter{section_id: mentions})}."""
        lines = ["---", yaml.safe_dump({"title": title, "tags": ["docmem", "docmem/index"]},
                                       allow_unicode=True, sort_keys=False).rstrip(), "---", "",
                 f"# {title}", "", intro, ""]
        groups = defaultdict(list)
        for term in entries:
            first = term[:1].upper()
            groups[first if first.isalpha() else ("0-9" if first.isdigit() else "Other")].append(term)
        order = sorted(groups, key=lambda g: (g == "Other", g == "0-9", g))
        lines += [" · ".join(f"[[#{g}]]" for g in order), ""]
        for g in order:
            lines += [f"## {g}", ""]
            for term in sorted(groups[g], key=lambda t: (t.casefold(), t)):
                header, refs = entries[term]
                notes = {self.where[sid][0] for sid in refs}
                scored = any(isinstance(v, float) for v in refs.values())
                count = (f"{len(refs)} sections of {len(notes)} notes" if scored else
                         f"{sum(refs.values())} mentions in {len(refs)} sections of {len(notes)} notes")
                lines += [f"### {HEADING_UNSAFE.sub('-', term).strip() or '-'}", "",
                          (header + " · " if header else "") + count, ""]
                ranked = sorted(refs, key=lambda sid: self.order[sid])
                for sid in ranked[:self.max_refs]:
                    v = refs[sid]
                    lines.append(f"- {self.section_link(sid)}" +
                                 (f" (score {v:.2f})" if isinstance(v, float) else f" ×{v}" if v > 1 else ""))
                if len(ranked) > self.max_refs:
                    lines.append(f"- … and {len(ranked) - self.max_refs} more sections")
                lines.append("")
        return "\n".join(lines)


def match_terms(sections, pattern, canonical):
    found = defaultdict(Counter)
    for ss in sections.values():
        for s in ss:
            if s["status"] != "ok" or not s.get("text"):
                continue
            for m in pattern.finditer(searchable(s["text"])):
                term = canonical(m.group())
                if term:
                    found[term][s["section_id"]] += 1
    return found


def topic_entries(links, linker, index):
    found, header = defaultdict(Counter), {}
    for link in links:
        sid = link.get("source_section_id")
        if link.get("kind") not in LINK_KINDS or sid not in index.where:
            continue
        name = link["target"]
        found[name][sid] += 1
        if name not in header:
            inside = linker.internal({**link, "destinations": [
                {k: v for k, v in d.items() if k not in ("section_status", "section_candidates")}
                for d in link.get("destinations", [])]})
            header[name] = (f"[[{inside}|note]]" if inside else "") + \
                           (f"{' · ' if inside else ''}[original ↗]({link['target_url']})"
                            if link.get("target_url") else "")
    return {name: (header.get(name, ""), refs) for name, refs in found.items()}


def ontology_entries(concepts, sections, index):
    first = {uri: ss[0]["section_id"] for uri, ss in sections.items() if ss}
    out = {}
    for c in concepts:
        refs = {}
        for item in c.get("items", []):
            sid = item.get("section_id") or first.get(item.get("uri"))
            if sid in index.where and isinstance(item.get("score"), (int, float)):
                refs[sid] = max(refs.get(sid, 0.0), float(item["score"]))
        if refs:
            name = c["name"] if c["name"] not in out else f"{c['name']} ({c.get('scheme', '')})"
            out[name] = (f"scheme `{c.get('scheme', '')}`" + (f" · {c['definition']}" if c.get("definition") else ""),
                         refs)
    return out


def write_indexes(root, scope_dir, names, sections, links, linker, heading_subpath, terms, phrases,
                  max_refs=200, targets=None):
    """Write the index pages under root/_index/; returns {page title: number of entries}. Links are written with
    `targets` (docmem.vault.Targets) so they resolve from any folder that holds the vault's files."""
    index = Index(linker.note_form, sections, linker.paths, heading_subpath, max_refs)
    pages = []
    prefixes = terms.get("id_prefixes", list(identifiers.DEFAULT_PREFIXES))
    ids = match_terms(sections, identifiers.compile_pattern(prefixes), lambda a: re.sub(r"[ \t\-]+", "", a))
    pages.append(("Identifiers", "Controlled identifiers found in the text (prefixes: "
                  + ", ".join(prefixes) + "). Spelling variants (`REQ 12`, `REQ-12`) count as one.",
                  {k: ("", v) for k, v in ids.items()}))
    for title, intro, entries in (
            ("Concepts", "Concepts merged across documents by `docmem improve`, found by name or other name.",
             [{"name": c["name"], "aliases": c.get("aliases", [])} for c in terms.get("concepts", [])]),
            ("Learned terms", "Terms the catalog learned from searches.",
             [{"name": t} for t in terms.get("learned", [])]),
            ("Phrases", "Chosen phrases (`docmem vault --terms FILE`), found by name or other name.", phrases)):
        pattern, variant = phrase_matcher(entries, 3 if title == "Concepts" else 2)
        found = match_terms(sections, pattern, lambda m: variant.get(re.sub(r"\s+", " ", m).casefold())) if pattern else {}
        aliases = {e["name"]: e.get("aliases", []) for e in entries}
        pages.append((title, intro, {k: ("also: " + ", ".join(aliases[k]) if aliases.get(k) else "", v)
                                     for k, v in found.items()}))
    pages.append(("Ontology", "Ontology concepts `docmem classify` linked documents and sections to, by meaning "
                  "(cosine similarity of their passages to the concept), not by the words in the text. A document "
                  "links to its note.", ontology_entries(terms.get("ontology", []), sections, index)))
    pages.append(("Topics", "Every page the sections link to, with a link to its note when it is in the vault "
                  "and to the original when it has a web address.", topic_entries(links, linker, index)))
    out = root / "_index"
    counts = {}
    hub = [f"# {scope_dir} indexes", ""]
    for title, intro, entries in pages:
        if not entries:
            continue
        out.mkdir(exist_ok=True)
        name = f"{scope_dir} {title.lower()}"
        (out / f"{name}.md").write_text(index.page(title, intro, entries), encoding="utf-8")
        counts[title] = len(entries)
        hub.append(f"- [[{targets.form(f'{scope_dir}/_index/{name}.md')}|{title}]]: {len(entries)} entries")
    if counts:
        (out / f"{scope_dir} indexes.md").write_text("\n".join(hub) + "\n", encoding="utf-8")
    return counts
