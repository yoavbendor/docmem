import sys

USAGE = """usage: docmem <command> ...

  scan   cut markdown files into sections and passages (JSON lines on stdout)
  scan-structured  scan local XLSX, XLSM, CSV, and ARXML files with source-verified row/element context
  scan-wiki  a random sample of English Wikipedia articles, read from the dump (JSON lines on stdout)
  scan-confluence  the pages of Confluence spaces, linked to their versions (JSON lines on stdout)
  crawl-heads  add priority crawl roots or retry failed sources in the shared frontier
  crawl        process the shared crawl frontier
  scan-mediawiki   pages of any MediaWiki by title, category or links, linked to their revisions (JSON lines)
  media  resolve a published Visio file page to its original and PNG preview
  images    find the pictures of the indexed documents by what is said about them, and save them
  topology  expose Visio shapes, connections and geometry
  identifiers  find passages linked to an exact engineering identifier
  documents  enumerate indexed Visio or DOCX files, or read verified passages of one document
  get-next-document  export one document from a saved scope using a caller-owned cursor
  get-next-section   read one indexed section using a caller-owned cursor
  export    export a saved scope in one pass: sections, assets, links and a coverage report
  vault     write an export as an Obsidian vault, or --check a vault's links and headings
  linked-documents  traverse indexed document links with source provenance
  units  traverse verified paragraphs, rows, XML elements and figures in one document
  relationships  propose, review and query evidence-backed agent connections
  cache  show persistent source cache usage and size limit
  docx-pdf  enrich indexed SharePoint Word documents and retrieve their cached assets
  scan-sysml a SysML v2 textual model as JSON lines, for a model DB only (never a prose DB)
  model-resolve  resolve a model DB's references to qualified names; write the edges and metaclasses (no LLM)
  model-show     one model element: metaclass, owner, types, owned and inherited features
  model-export   a model DB's resolved model as a nomograph index (for sysmldiag and nomograph-sysml)
  align      link model elements to prose documents: a third store, no LLM (ALIGNDIR)
  model-check    nomograph-sysml's completeness checks on a model, stored as findings in the model DB
  model-gaps     the stored model findings, by check and under a qualified name
  index  store a scan's stream (stdin) in docmem's store: vectors and provenance, no text
  ask    answer a question from the index, reading the passages back from the files
  eval   run a question set and score retrieval and answers
  stats  what the index holds and how big it is
  scan-wiki  random Wikipedia articles from the dump (by HTTP Range), linked to their revisions
  refresh    close the index's gaps with one more read per source
  rebuild    refresh one indexed source and rebuild its index and derived content
  refresh-topic  select and refresh documents related to systems or topics
  improve    link entities across documents, group topics (stored records only, no source reads)
  kwsearch   BM25 keyword search over an index's passages (no vectors, no LLM)
  ontology   load a SKOS concept scheme (IPTC Media Topics JSON or SKOS RDF) into an index (no LLM)
  classify   link documents and sections to their nearest concepts by stored vectors (no LLM)
  concepts   a document's concepts with scores, or the top levels of the concept tree
  wiki-categories  the Wikipedia category tree of the indexed articles as a SKOS file (dump read, no LLM)
  upgrade-hierarchy  add or refresh multi-level atomic unit and section/page centroid embeddings in place
  upgrade-enrichment  re-read existing documents and upgrade to engineering-native enrich/3
  catalog    fast zero-URI-read catalog lookup and demand-driven learned index management
  find       small-agent zero-URI-read search returning short handles (H1, H2, ...)
  read       read and verify one or more sections/documents by short handle (H1 H2 ...), passage ID, or URI
  outline    zero-URI-read table of contents for a document (assigns short handles H... to each section)
  trace      zero-URI-read graph trace (links, references, entities) from a handle, ID, or URI
  note       pin or list verified facts with citations in a lightweight research session
  map        the system map: build it from the documents, show the overview or a component's card, add to it
  query      symbolic Datalog queries with proof trees and unit-aware conflict checks over the system map
  librarian  an agent that answers a request with sources (Claude Haiku or stronger, outside Claude Code)
  gather     collect the facts for a request with sources; made for small local models, which only pick from lists
  scope      create, inspect, or delete named project document scopes (zero LLM, zero URI reads)
  next-fact  generate the next verified, provenance-backed modeling fact(s) from a named scope
  models     inspect or pre-download the bundled Apache 2.0 local Gemma 4 E2B weights
  relink     store links to the web pages of an index made before docmem did
  compact    compact Lance fragments, materialize deletions, and prune old table versions
  decide-check  send one request to a decision model (DOCMEM_DECIDER_*) and print the parsed and raw answer
"""

_COMMAND_HINTS = {
    "search": "find",
    "lookup": "find",
    "get": "read",
    "open": "read",
    "show": "read",
    "view": "read",
    "toc": "outline",
    "links": "trace",
    "graph": "trace",
    "notes": "note",
    "facts": "next-fact",
    "next": "next-fact",
    "model": "models",
    "vacuum": "compact",
    "prune": "compact",
}

_ALL_COMMANDS = (
    "find", "read", "outline", "trace", "note", "map", "query", "gather", "librarian", "scope", "next-fact", "models", "catalog", "ask", "identifiers",
    "kwsearch", "documents", "get-next-document", "get-next-section", "export", "vault", "units", "relationships", "media", "images", "topology",
    "linked-documents", "stats",
    "compact", "relink", "index", "scan", "scan-structured", "scan-wiki", "scan-confluence", "scan-mediawiki",
    "scan-sysml", "crawl", "crawl-heads", "refresh", "refresh-topic", "rebuild", "improve",
    "upgrade-hierarchy", "upgrade-enrichment", "ontology", "classify", "concepts",
    "wiki-categories", "model-resolve", "model-show", "model-export", "model-check",
    "model-gaps", "align", "cache", "docx-pdf", "eval", "decide-check",
)


def main():
    from . import trace_log

    args, trace_level, log_path, to_stderr = trace_log.parse_global_args(sys.argv[1:])
    if not args or args[0] in ("-h", "--help"):
        print(USAGE)
        return
    lead = []  # `docmem --db KB find ...` means `docmem find --db KB ...`
    while args and (args[0] == "--db" and len(args) > 1 or args[0].startswith("--db=")):
        n = 2 if args[0] == "--db" else 1
        lead, args = lead + args[:n], args[n:]
    if not args:
        print(USAGE)
        return
    cmd, argv = args[0], args[1:]
    if lead:  # a sub-action (`map show`) keeps its place before the options
        at = 1 if cmd in ("map", "catalog", "scope") and argv and not argv[0].startswith("-") else 0
        argv = argv[:at] + lead + argv[at:]
    db_hint = trace_log.extract_db_arg(argv)
    if trace_level > 0:
        trace_log.configure(
            trace_level=trace_level,
            log_path=log_path,
            to_stderr=to_stderr,
            db_hint=db_hint,
        )
    if cmd == "find":
        from .surf import find_main as m
    elif cmd == "read":
        from .surf import read_main as m
    elif cmd == "outline":
        from .surf import outline_main as m
    elif cmd == "trace":
        from .surf import trace_main as m
    elif cmd == "note":
        from .surf import note_main as m
    elif cmd == "images":
        from .images import main as m
    elif cmd == "map":
        from .sysmap import main as m
    elif cmd == "query":
        from .query import main as m
    elif cmd == "librarian":
        from .librarian import main as m
    elif cmd == "gather":
        from .gather import main as m
    elif cmd == "scope":
        from .facts import scope_main as m
    elif cmd == "next-fact":
        from .facts import next_fact_main as m
    elif cmd == "get-next-document":
        from .document_cursor import main as m
    elif cmd == "get-next-section":
        from .section_cursor import main as m
    elif cmd == "export":
        from .export import main as m
    elif cmd == "vault":
        from .vault import main as m
    elif cmd == "scan":
        from .scan import main as m
    elif cmd == "scan-structured":
        from .structured import main as m
    elif cmd == "scan-wiki":
        from .scan_wiki import main as m
    elif cmd == "scan-confluence":
        from .scan_confluence import main as m
    elif cmd == "crawl":
        from .crawl import main as m
    elif cmd == "crawl-heads":
        from .crawl_heads import main as m
    elif cmd == "scan-mediawiki":
        from .scan_mediawiki import main as m
    elif cmd == "media":
        from .media import main as m
    elif cmd == "topology":
        from .topology import main as m
    elif cmd == "identifiers":
        from .identifiers import main as m
    elif cmd == "documents":
        from .documents import main as m
    elif cmd == "units":
        from .units import main as m
    elif cmd == "relationships":
        from .relationships import main as m
    elif cmd == "cache":
        from .source_cache import main as m
    elif cmd == "docx-pdf":
        from .docx_pdf import main as m
    elif cmd == "scan-sysml":
        from .scan_sysml import main as m
    elif cmd == "model-resolve":
        from .sysml_resolve import resolve_main as m
    elif cmd == "model-show":
        from .sysml_resolve import show_main as m
    elif cmd == "model-export":
        from .model_export import export_main as m
    elif cmd == "model-check":
        from .model_check import check_main as m
    elif cmd == "model-gaps":
        from .model_check import gaps_main as m
    elif cmd == "align":
        from .align import align_main as m
    elif cmd == "index":
        from .index import main as m
    elif cmd == "ask":
        from .ask import main as m
    elif cmd == "eval":
        from .evaluate import main as m
    elif cmd == "refresh":
        from .refresh import main as m
    elif cmd == "linked-documents":
        from .linked_documents import main as m
    elif cmd == "refresh-topic":
        from .refresh_topic import main as m
    elif cmd == "rebuild":
        from .rebuild import main as m
    elif cmd == "improve":
        from .improve import main as m
    elif cmd == "stats":
        from .ask import stats_main as m
    elif cmd == "kwsearch":
        from .keywords import main as m
    elif cmd == "ontology":
        from .ontology import ontology_main as m
    elif cmd == "classify":
        from .ontology import classify_main as m
    elif cmd == "concepts":
        from .ontology import concepts_main as m
    elif cmd == "wiki-categories":
        from .wiki_categories import main as m
    elif cmd == "upgrade-hierarchy":
        from .hierarchy import main as m
    elif cmd == "upgrade-enrichment":
        from .catalog import upgrade_enrichment_main as m
    elif cmd == "catalog":
        from .catalog import catalog_main as m
    elif cmd == "relink":
        from .store import relink_main as m
    elif cmd == "compact":
        from .kb import compact_main as m
    elif cmd == "models":
        from .local_llm import models_main as m
    elif cmd == "decide-check":
        from .decide import check_main as m
    else:
        import difflib

        suggestion = _COMMAND_HINTS.get(cmd.lower())
        if not suggestion:
            matches = difflib.get_close_matches(cmd, _ALL_COMMANDS, n=1, cutoff=0.5)
            suggestion = matches[0] if matches else None
        if suggestion:
            msg = (
                f"docmem: unknown command {cmd!r}. Did you mean `docmem {suggestion}`?\n"
                "Core research commands: `docmem find`, `docmem read`, `docmem trace`, `docmem note`."
            )
            with trace_log.trace_command(cmd, argv, db_hint=db_hint):
                raise SystemExit(msg)
        with trace_log.trace_command(cmd, argv, db_hint=db_hint):
            raise SystemExit(USAGE)
    with trace_log.trace_command(cmd, argv, db_hint=db_hint):
        m(argv)


if __name__ == "__main__":
    main()
