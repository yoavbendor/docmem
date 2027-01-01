# docmem

> At work: see [WORK.md](WORK.md) to set up from a fresh clone and run the decision-model evaluation.
>
> Documents to SysML model: the modeling agent loop lives in **rsysdsl** (`tools/modeling_loop/`, pipeline in its `docs/PIPELINE.md`); docmem is the knowledge base it reads. See [docs/PIPELINE.md](docs/PIPELINE.md).
> Other file formats: `docmem scan --reader pdf|docx|visio|html|rst|csv|excel|all` (`docmem scan --list-readers`; plugins via the
> `docmem.readers` entry point, see `docmem/readers.py`).

Index documents into **Lance tables written by nanolance**, keeping vectors and provenance rather than passage text.
The separately managed, private source cache can retain source content on disk for version-validated reuse.
docmem does not need cognee or Ladybug: its store is `docmem/kb.py` (see *The store*).
Questions are answered by reading the cited byte ranges back from the files. Your OpenAI-compatible
server writes the answers.

```
docmem scan  corpus/  ──JSON lines──▶  docmem index --db kb/      (graph + vector tables, written by nanolance)
                                              ▲
docmem ask / docmem eval  ── vector search ───┘ ── file:// offset+length ──▶ text ──▶ your chat model
```

## Setup

```sh
bash tools/work/setup.sh      # .venv with nanolance and docmem; fetches the embedding model
```

or by hand:

```sh
uv venv && source .venv/bin/activate
uv pip install <nanolance>/bindings/python -e .
```

Everything installed is in `pyproject.toml`: nanolance, numpy, pyarrow, pydantic, filelock, fastembed, openai,
mwparserfromhell, rdflib and openpyxl, and their own
dependencies, about 45 packages in all. `azure-identity` is optional (`docmem[entra]`).

A server behind a corporate TLS proxy: set `DOCMEM_CA_BUNDLE` to the PEM file of the CA certificates to trust for the
calls to `--api-base` (chat and embeddings).

### Corporate OpenAI / Anthropic API server with short-lived tokens

If your organization serves models behind an OpenAI/Anthropic-compatible gateway and issues short-lived bearer tokens via an internal CLI, point `DOCMEM_AUTH=token-cmd` at that command:

```sh
export DOCMEM_AUTH=token-cmd
export DOCMEM_TOKEN_CMD="your-auth-cli get-token"
export DOCMEM_API_BASE=https://llm.corp.example/v1
export DOCMEM_MODEL=claude-haiku-4-5
```

The token is resolved on demand and never stored in the docmem index.
The default local embedding model works with any OpenAI-compatible chat server.

## Use

`index`, `crawl`, `docx-pdf`, and `rebuild` use LLM graph enrichment by default and require a configured chat model. Pass `--no-enrich` to skip it. For DOCX files, this does not disable the separate vision descriptions.

```sh
docmem scan ~/docs | docmem index --db ~/kb          # first time, and after any edit (only changes are re-embedded)
docmem scan ~/docs | docmem index --db ~/kb --prune  # also forget files deleted from ~/docs

export DOCMEM_API_BASE=https://your-server/v1 DOCMEM_API_KEY=... DOCMEM_MODEL=your-model
docmem ask --db ~/kb "how is the retry budget computed?"
docmem eval --db ~/kb --questions my_questions.jsonl --judge --out report/
docmem stats --db ~/kb
```

- **Key handling:** `--api-base`, `--api-key` and `--model` can replace the environment variables. The key is never written to disk.
- **Embeddings:** local `fastembed:BAAI/bge-small-en-v1.5` by default, no key needed. To embed on your server, create the
  index with `--embed openai:text-embedding-3-small --embed-dims 1536`. `kb/docmem.json` pins the model, since
  questions must be embedded with the same one.
- **ask options:**
  - `-k 6`: passages given to the model.
  - `--diligent`: request claim-level citations, source conflicts and explicit uncertainty about completeness.
  - `--answer-tokens N`: set the output budget for each answer call when the default is insufficient.
  - `--context section`: give the whole enclosing section, up to `--max-bytes`.
  - `--rerank 20`: fetch 20 candidates and let the chat model keep the best k. Add
    `--rerank-with cohere` to use a Bedrock-compatible Cohere Rerank endpoint instead; the chat model then answers
    from the reranked passages. This reranks the initial retrieval, not follow-up searches.
  - `--rerank-with local --rerank-model /path/to/model`: use a pre-provisioned quantized
    `Xenova/ms-marco-MiniLM-L-6-v2` ONNX cross-encoder on CPU. This is a different model from
    Cohere: scores and ordering are not interchangeable. Long passages are split at the model's
    own context length and ranked by their best-scoring chunk. The model directory must contain
    `config.json`, `tokenizer.json`, and `onnx/model_quantized.onnx`; inference does not download it.
  - `--no-answer`: skip answer generation; Cohere reranking still calls the configured API server if selected.
- **Timing:** `ask` reports query embedding, vector search, initial source reads,
  reranking and answer time. Source-read timings group passages by Confluence, bridge SharePoint,
  bridge Polarion, published media and other sources, and also list per-document reads. Repeated
  passages may use the process's in-memory source cache. `answer_s` includes follow-up work when
  hops are enabled; `answer_model_s` times answer calls, and follow-up search timings are separate.
- **Changed files:** every passage's SHA-256 is checked when it is read back. A file changed since indexing shows
  `[CHANGED: re-run scan | index]`, and that passage is not given to the model.
- **Unavailable sources:** `ask` answers from readable, verified passages and reports retrieved passages it
  could not use. Coverage of retrieved passages does not establish that the index or answer is complete.

Use `docmem ask --db ~/kb --llm gemma-gpu --interactive` to keep source reads in memory across
questions in the same process. `:refresh` forces the next question to reread its sources and `:quit` exits.
`ask` enables the private persistent source cache by default with an OpenAI/Anthropic API server, local Gemma, or another chat server;
it is reused across runs for the same database path. Confluence pages and SharePoint files are validated against the
current Confluence version or SharePoint eTag on each question. Content is stored separately from the
index under `DB/source-cache`, with a SQLite LRU index and private permissions. The default disk budget is
5,000,000,000 bytes; set `MAX_MRU_SIZE` in bytes or `DOCMEM_CACHE_DIR` to change it. `docmem cache --db DB`
shows usage. Least-recently-used entries are evicted, and entries larger than the budget are not cached.
Polarion LiveDocs, work items and images do not yet have a reliable complete dependency-version contract and
are read from their source rather than treated as current from this disk cache. Existing indexed byte-range
checks remain in use; an updated source with an old index is reported changed and needs reindexing.

Published Visio `File:` pages can be added as priority crawl heads using their local bridge URL in
`crawl-heads --file`. Their MediaWiki text contains the separately labelled AI-generated description,
page-by-page shapes, and connector descriptions, including inferred and unresolved endpoints. The crawler
indexes those sections and enriches them like other pages; generated descriptions and inferred connectors
are not verified diagram facts. `docmem media 'File:Drawing.vsdx'` returns JSON with the current original
and PNG URLs and the text revision URI. `docmem images` finds the pages of the original
([SharePoint](#pictures-in-sharepoint-documents)), not this PNG. The
bridge currently publishes a preview of one page, although it can expose extracted text from other pages.
For exhaustive agent access, `docmem documents --db ~/kb --visio` lists indexed Visio document revisions;
each entry includes the indexed description's revision URI and section, plus current bridge image and
original-file URLs when available. `media_status` compares the bridge's text revision with the indexed
revision; it does not verify the image bytes. A bridge error is reported per item.
`docmem documents --db ~/kb --uri 'REVISION_URI'` returns every indexed passage in source order, with
its read-back status and text only when verified. `docmem media 'File:Drawing.vsdx'` gives the current
image and original links. A list of indexed revisions is not a list of every drawing in SharePoint.

Confluence and MediaWiki scans extract exact mentions of observed engineering identifier prefixes
`AS`, `IT`, `ITM`, `SY`, `BH`, `CAB`, and `CAM` followed by digits. Whitespace between the prefix and
digits is normalized for matching; the original spelling and passage location remain on the graph edge.
For example, `docmem identifiers --db ~/kb AS5000013` lists indexed passage references as JSON. These
edges represent mentions, not verified system identity, BOM membership, or physical connectivity.
Documents indexed before this feature need identifier backfill or reindexing; an already running crawler
loads the new extractor only when restarted.

### Multi-hop

A question that needs facts from two or three articles often retrieves only one of them, because one question
embedding lands near one article. With `--hops N` the model may ask for more: if the excerpts lack a fact, it
replies `SEARCH: <query>` lines, `ask` retrieves `--hop-k` passages (default 3) for each query, adds the new ones
(no repeats) and asks again. After N rounds, or once the model answers, it answers from everything gathered, capped
at `--max-passages` (default 10). The number of answer calls is at most N+1. A question answered from the first
passages costs one call, as before. `ask` prints the searches it made. `eval --hops N` also reports the
searches and calls per question, and `llm_calls_per_question`. The default `--hops 0` is unchanged.

## The stream (protocol 1)

One JSON object per line; per document:

```json
{"type":"doc","uri":"file:///…/a.md","sha256":"…","size":696658,"mtime":…,"title":"Afghanistan"}
{"type":"section","uri":"…","path":["Afghanistan","Economy"],"level":2,"offset":81234,"length":5120,"line":290}
{"type":"passage","uri":"…","path":[…],"offset":81260,"length":912,"line":292,"end_line":294,"sha256":"…","text":"…"}
{"type":"image","uri":"…","path":[…],"line":301,"source":"file:///…/a.png","file":"a.png","caption":"…","hash":"sha256:…"}
{"type":"end","uri":"…","sections":384,"passages":849}
```

then `{"type":"scan_end","roots":[…],"uris":[…]}`.
- **Byte ranges:** offsets and lengths count bytes from the start of the document's text. That is the file itself for
  markdown, code and text. A PDF, Word, Visio, Excel or HTML file or a wiki page is read whole and converted first, and
  they count in the text that comes out; the document's `extractor` names the conversion.
- **Images:** a scanner that looks for them puts their number in the doc record (`"images":3`); without it the indexer
  leaves the document's stored images alone.
- **Text:** a passage carries its `text` for the indexer to embed; the indexer does not keep it.
- **Other scanners:** any program that writes this stream can feed the indexer: a web-docs crawler, a PDF scanner. For
  them `uri` may be `https://…`. The `file://` reader in `ask` is the only part that would need a sibling.

**Cutting:** documents split into heading-path sections. A section's blocks (paragraphs, lists, tables, code fences)
are merged up to `--target-words` (180). A block over `--max-words` (320) is split at sentence ends. A passage never
crosses a heading. Each passage is embedded as `"Doc › Chapter › Section\n\n" + text`.

## What is stored

Per file:
- a `DocFile` node: URI, SHA-256, size, title;
- a `DocSection` node per heading: path, byte range, line;
- a row of the `passages` table per passage: byte range, lines, SHA-256, its section's range, its vector, and a link to
  its source;
- a row of the `images` table per picture it shows: caption, heading path, address, hash, size, its vector, and a link to
  the picture file ([Images](#images-docmem-images)).

The link is a Lance `blob.v2` external reference (address, position, size), so any Lance reader can follow it: to
exactly the passage in a text file, and to the whole source where the text is converted first (Lance then has position 0
and size 0). A page of Wikipedia, another MediaWiki or Confluence is linked at its pinned version. The link holds no login:
docmem reads Confluence with your token, and another Lance reader needs one of its own. What the local bridge gives
(SharePoint, Polarion) has no link. `docmem relink --db DB` adds missing links to an older index without embedding. Edges run passage → section → file, and each heading path has a vector
too. **No passage text** is in any table. The test below greps the database for passage sentences and finds none.

## Updates

A passage's identity is (file, SHA-256 of its bytes, occurrence). On a re-run:
- An unchanged file (same hash) is skipped.
- An interrupted run loses nothing: run it again ([how, and what a review of the core found](docs/CORE_REVIEW.md)).
- In a changed file, only new passages, and those under a renamed heading, are embedded.
- Surviving passages get their new offsets and links and keep their vectors, with no embedding.
- Vanished passages are deleted.

## Measured (this sandbox: 4 slow CPU cores, no GPU)

These numbers were taken with docmem 0.1, which stored through cognee (Ladybug graph); the index size row is that
version's. On this repository's `docs/` (13 files, 133 passages) docmem 0.2 indexed in 19.5 s instead of 28.6 s and
answered the 24 retrievals of `examples/parity_questions.txt` in 1.1 s instead of 15.4 s, with identical results
(`tools/parity.py`, 2026-11-29).

Corporate-shaped corpus: `tools/corporate_corpus.py OUT` writes an invented program's document folder with the shapes
company corpora have: revisions in `Archive/` and `Drafts/`, the same file name in each variant folder, one document as
PDF and HTML, a value two documents state differently, a 20-column workbook, ReqIF requirements, and `truth.json`.
`tools/corporate_check.py OUT` runs scan, index, export and vault on it offline and reports each check as PASS, GAP
(a known unhandled shape) or FAIL; `tests/test_corporate_corpus.py` runs the same checks (gaps as strict xfails).

Test corpus: `tools/make_wiki_corpus.py` builds 6 markdown files of ~650 KB each (4.0 MB in all). Each holds 8 long
Wikipedia articles, with 2,359 headings in total. `examples/wiki_questions.jsonl` has 30 questions: 22 single-fact,
5 that need two sections, and 3 the corpus cannot answer.

| step | result |
|---|---|
| scan, 6 files | 4,898 passages + 2,359 sections in **1.2 s**; every offset re-read and hash-checked |
| index, local bge-small | **354 s**, 14 passages/s; nearly all of it CPU embedding |
| re-run, nothing changed | 1.2 s of work (plus ~11 s to import cognee) |
| edit near the top of a 700 KB file (shifts every offset) | 1 passage embedded, 848 kept with new offsets, 1 deleted: **4.4 s** |
| `--prune` after deleting a file | 1 file, 440 sections and 798 passages removed: 3.1 s |
| retrieval, 27 answerable questions | hit@1 **0.96**, hit@3 **1.00**, MRR 0.98; 34 ms median per question (warm) |
| index size | Ladybug graph 23 MB, Lance vectors 16 MB, for 4.0 MB of text |

- **Answer quality:** not measured yet. It needs your server: run `docmem eval … --judge`.
- **Mock server:** `tools/mock_openai.py` is a word-overlap stand-in for an OpenAI-compatible server. Against it the chat, rerank,
  judge and remote-embedding paths all ran; its scores mean nothing.
- **Index size:** the index is larger than the text it points to. Most of the graph is cognee's per-node metadata. The
  vectors are float32: 384 × 4 bytes × 7,263.

## Keyword index

`docmem index` also builds a BM25 keyword index beside the vectors, in `<db>/system/databases/docmem_keywords.lancedb`
(nanolance tables; `--no-keywords` skips it). The indexer reads each new passage's text once: its terms and counts go
into postings, and the text is dropped.

```sh
docmem kwsearch --db ~/kb "Riverside College Widnes Ofsted"   # top 10: score, passage id, heading path, uri, line
```

- **Tokens:** lowercase NFKC runs of letters and digits; internal `-`, `'` and `.` are kept (`REQ-1234`, `o'neill`,
  `3.5`); a trailing `'s` is dropped. No stemming, no stop words.
- **Tables:** `kw_passages` (num, passage_id, length, deleted) and `kw_postings` (term, segment, nums, tfs), one postings
  segment per flush. A BTree on `term` makes a search read only its terms' rows.
- **Deletes:** a deleted passage is marked in `kw_passages` and drops out of results at once; its postings are removed
  by compaction.
- **Size:** `python tools/kw_size.py --db ~/kb` compares the keyword tables with the text they cover, and estimates a
  delta and bit-packed layout.
- **Existing indexes:** an index built with `--no-keywords` has no keyword rows for its passages. Index into a new `--db`
  to add them.

## Concepts from an ontology

`docmem ontology load` stores a concept scheme in the index: IPTC Media Topics JSON (retired concepts skipped) or any
SKOS RDF/Turtle file (see `examples/engineering_ontology.ttl` for a starter engineering taxonomy). Each concept is
embedded from its label and definition, and has a `broader` edge to its parent.
`docmem classify` links each document and section (`--level both`, default) to its nearest concepts by cosine similarity
using the spherical Weiszfeld centroids (`DocFile_centroid` / `DocSection_centroid`, reused from `hierarchy.py` when
present). Re-running replaces the scheme's `about_concept` edges. Nothing calls an LLM and no source file is read.

Once a SKOS scheme is loaded, ontology classification and retrieval are **active by default** (pass `--no-ontology` to
opt out on any command):
- `index`, `upgrade-hierarchy`, and `compact` automatically refresh `about_concept` edges for loaded schemes.
- `ask` automatically enables `--pivot 2` (unless `--no-ontology` or `--pivot 0` is passed).
- `find` and `trace` (`surf.py`) automatically surface ontology-pivoted cross-doc hits, concept breadcrumbs, and
  concept-sibling hops.
- `refresh-topic` also matches SKOS concept labels and their narrower descendants.

```sh
docmem ontology load --db ~/kb --skos examples/engineering_ontology.ttl --scheme eng
docmem classify --db ~/kb --scheme eng --top 3
docmem concepts --db ~/kb --doc "Some Article"    # scores and ancestor chains
docmem concepts --db ~/kb --tree                  # top two levels, with document counts
docmem ask --db ~/kb --concepts 3 "question"      # add passages of documents sharing a level-2+ concept
docmem ask --db ~/kb --no-ontology "question"     # opt out of automatic ontology pivot
```

- `--query-prefix` on `ontology load` embeds the concepts with the bge query instruction. It replaces the stored
  concept vectors for that scheme, so re-load without it to switch back.
- `--concepts N` (on `ask` and `eval`) follows only concepts at level 2 or deeper; broad ones like "sport" are not
  followed.

**Pivot retrieval** (`--pivot N`, on `ask` and `eval`, no LLM; defaults to `2` when an ontology is loaded) retrieves
through a shared idea instead of outward from the top passages. The concepts the question names (a label occurs in it as
whole words, e.g. "viscosity") are taken first, then the `--pivot-concepts C` (default 2) concepts nearest the
question's vector. Passages of the documents or sections about those concepts are ranked by similarity, and the best
passage of each of up to N documents is added. `--pivot-scheme` limits it to one scheme; `eval` reports the chosen
concepts per question as `pivot_concepts`.

## Wikipedia samples by topic and their category concepts

`docmem scan-wiki --seed-pages FILE` samples the articles that seed pages link to, not random articles. FILE has one
exact index title per line, optionally `title|field` (`examples/engineering_seeds.txt`). Each seed's article links are
the candidates; a redirect is followed once; disambiguation, list / outline / glossary / index pages and pages under
300 words are left out. The sample is stratified by field (equal shares, rounded; a small field's leftover goes to the
others), each article is drawn once, and every doc record carries `"field"`. Without `--seed-pages` the sample is random,
as before. Pool sizes, per-field counts and downloaded MB go to stderr.

`docmem wiki-categories --db DB --cache DIR --out FILE.ttl --depth 2` turns the Wikipedia categories of the indexed
articles into a SKOS concept scheme: each category page is read from the dump, its parents up to `--depth` levels are
added, maintenance categories are dropped and cycles are broken (the closing edge is dropped and counted). Load it with
`docmem ontology load --skos FILE.ttl --scheme NAME`. `FILE.doc_categories.json` (next to the Turtle file) maps each
indexed title to its kept categories, for evaluation. Nothing calls an LLM; category texts are not written to disk.

`--images` also reports each article's pictures (next section).

### Value templates (`--extractor wikiplain/2`)

`wikiplain/1` drops every template, so values written as templates vanish ("throttle between  and  of the  thrust").
`docmem scan-wiki --extractor wikiplain/2` renders the value-bearing ones as their text, as written in the source
(`convert`/`cvt` as "65%" or "10500 lbf", ranges "1000 to 10000 lbf"; `val`, `nowrap`, `nobr`, `frac`, `sfrac`,
`circa`, `lang`, `transl`, `abbr`, `mvar`, `math`, `start date`, `end date`, `dts`, `birth date`, `death date` as
"1969-07-16"). The allow-list and each rule are in `docmem/extract/wikivalues.py`; any other template is stripped
as before, and links inside a rendered template keep their records. `wikiplain/1` stays the default, so existing
indexes are unchanged; a document's `extractor` says which one made its passages.
`--extractor wikiplain/3` also keeps tables: each data row is one line, its cells paired with the header row
("Mission: Apollo 8; LV: SA-503; CSM: CSM-103; ..."), a caption a line of its own, a nested table part of its
cell. Row and column spans are not followed. Without it, a wiki table's facts (a mission list, a spec sheet) are
in no passage at all.

## Images (`docmem images`)

```sh
docmem scan docs/ | docmem index --db ~/kb                                  # Markdown files: their images too
docmem scan --reader docx --reader pdf --reader visio docs/ | docmem index --db ~/kb  # Word, PDF and Visio files, likewise
docmem scan-wiki --titles FILE --cache DIR --images | docmem index --db ~/kb  # Wikipedia: with --images
docmem images --db ~/kb "how the lander is steered"                         # caption, place, address, author, licence
docmem images --db ~/kb "how the lander is steered" --save out/             # and the files, each checked by its hash
docmem images --db ~/kb --look                                              # look at the pictures too (see below)
```

A picture is found by what the document says about it: its heading path and its caption (else its alt text, else its
file name), and after `--look` also by what it shows. The index keeps a row per place that shows one, with a link to the file, and
never the file. Images appear only in `docmem images`; `find`, `ask` and the other searches rank passages as before.

An index that already holds the documents gets their images from the next scan, without embedding the text again. A
changed picture is noticed by the next scan of a local file, and by `--save`, which says `changed` and saves nothing. An
image on the web that a Markdown file shows has no known hash and is saved as `unverified`. Images in
HTML, Confluence and other wikis are not reported yet. On Wikipedia the right picture was in the first 5
for 14 of 20 questions ([docs/WIKI_BLOBS.md](docs/WIKI_BLOBS.md)).

### Pictures in Word and PDF files

The address names the picture within its document: `file:///…/pump.docx#word/media/image1.png`,
`file:///…/pump.pdf#page=3&image=17`, or an area of a page, `#page=3&rect=72,90,300,410` (points). It is checked by the
document's hash, so after any change of the document it reads `changed` until the next scan. The Lance link leads to
exactly the picture's bytes where the document holds them as they are (a JPEG in a PDF, an uncompressed file in a Word
document), else to the whole document.

- **Caption:** a paragraph in Word's caption style, or one that reads "Figure 3. …" ("Fig.", "Abb.", "איור" …), below
  the picture or above it. Without one the picture is found by its alt text, else by the text around it, which is not
  stored. File names and paths that Word fills in as alt text are dropped.
- **PDF:** each captioned figure, also one drawn with lines or part of a scanned page: it is cut from the page as a PNG,
  unless it is one stored image. Images without a caption are reported too; drawings without one are not.
- **Left out:** icons under 32 pixels, uncaptioned images shown more than three times (logos), a Word file's charts and
  SmartArt, headers and footers.

### Visio pages

Each page of a `.vsdx` or `.vsdm` file is one picture, `file:///…/plant.vsdx#page=2` (its place among the tabs), found by
the page's name and the texts in it. A background page is not listed, it is drawn with the pages that use it; an empty
page is left out. Scanning only reads the file. `--save` and `--look` draw the page with LibreOffice as a PNG cut to
what is on it: 0.2 to 0.6 seconds per file on this sandbox, then about 0.1 per further page. LibreOffice is searched on the
`PATH`, in the usual places and with `module load libreoffice`, or name it in `DOCMEM_LIBREOFFICE_BIN`. Without it the
search still works and says why no picture was saved. LibreOffice's drawing can differ from Visio's in fonts and effects.

### Descriptions of pictures by a model

```sh
docmem scan ~/docs --reader visio --reader docx --reader pdf --describe-images | docmem index --db ~/kb
```

A vision model describes each picture of a Word, PDF or Visio file, and `docmem images` then finds it by that too. The
description is kept in the picture's `alt`, after "AI description:"; the caption stays the author's. It can be wrong, so it
is not a source to quote: facts are not mined from it, and the connections of a Visio drawing come from the file.

- **What leaves the machine:** each picture, its caption and the text around it, and the file's name, to the server in
  `ANTHROPIC_BASE_URL` or `DOCMEM_API_BASE`. The model is `--vision-model`, `ANTHROPIC_MODEL` or `DOCMEM_VISION_MODEL`.
- **Cost:** one request per picture, once. Answers are kept in `~/.cache/docmem/descriptions` (`DOCMEM_DESCRIPTIONS_DIR`),
  readable by you only, until the document, its caption or the model changes. The first scan waits for them one by one.
- **Failures:** a picture that fails keeps its other words and is tried again by the next scan; after three in a row no more
  are tried; a refused login stops the scan.
- A later scan without `--describe-images` keeps the descriptions of files that did not change.

### Pictures in SharePoint documents

```sh
docmem images --db ~/kb --bridge     # once: the pictures of the SharePoint documents already indexed
```

The crawler, `docx-pdf` and `rebuild` record the pictures of the documents they index; `--bridge` adds those of documents
indexed before, without indexing their text again. It reads each file once through the local bridge and may run again: only
documents without pictures are read. Covered are Word files (from the PDF docmem keeps of each version, so `docx-pdf`
comes first), PDF files, Visio files on SharePoint if the bridge gives the file itself, and the original of each published
drawing (`File:` page). `--look` and `--save` read the files through the bridge too.

The bridge gives the current file, so a picture is recorded only while the bridge still has the indexed revision, with the
SHA-256 of the file it was found in. After the file changes its pictures read `changed` and are not saved, until the
document is crawled again. A Word file's PDF that has left the source cache reads `missing`; `docx-pdf` makes it again.
The path of a picture is the page's heading in the indexed text, or the file name and page. There is no Lance link.

On eight public PDFs (1,466 pages of papers, a chip datasheet and manual, a scanned NASA report) this found 602 pictures;
all 51 that were read back were right by their hash. The right one was in the first 5 for 13 of 20 questions.

### Finding pictures by what they show (`--look`)

`docmem images --db ~/kb --look` turns every picture in a local file into a vector with SigLIP 2 (Google, Apache 2.0).
Later searches then use both the words and the look: "two devices holding the same clock line low" finds the timing
diagram whose caption reads "Synchronization of Two I2C Clock Generators During Arbitration".

- **The first `--look` downloads the model, about 1.5 GB**, into the same folder as the other embedding models. Nothing
  else downloads it: where it is missing, a search says so and uses the words. It needs no GPU.
- **Run it again after indexing.** Only new and changed pictures are looked at; those of a Word or PDF file again whenever
  the file changes, because they are checked by its hash. An interrupted run goes on where it stopped.
- **Pictures on the web are not looked at**, since each would have to be downloaded. They are still found by their words.
- The vectors are in the table `looks_siglip2` (3 kB per place that shows a picture); the pictures stay outside.
- `--words-only` searches as if nothing had been looked at.

On the eight PDFs above, with 61 questions, 41 of them written from the picture alone:

| | words | words and look |
|---|---|---|
| right picture first | 12 | 22 |
| in the first 5 | 28 | 38 |

With only half of the pictures looked at, 29 to 34 were in the first 5. Detailed state diagrams and plain curves are still
often missed. Looking took 0.19 s per picture on 4 cores, cutting it from its PDF included; a search takes 2.4 s longer,
nearly all of it for loading the model.

## Confluence pages (`scan-confluence`)

The shared crawl frontier can be prepared with `docmem crawl-heads --db DB --file roots.txt` (one
Confluence or Polarion URL per line). Roots go before already pending sources, in the order given;
previously visited roots are scheduled again. `--retry-failed` returns failed sources to the queue,
and `--revisit-all` schedules all known sources again. `docmem crawl --db DB` processes the frontier;
preparing it does not start the worker. When the worker marks a page complete, its source, title, revision and discovered-link count
are appended as JSON lines to `DB/crawl.log`. The log contains no passage text.
The frontier is stored in `DB/crawl_queue.sqlite3`; the graph and vectors remain in nanolance.
Use `docmem crawl --db DB --enrich` with `DOCMEM_API_BASE`, `DOCMEM_MODEL` and authentication configured
to extract summaries, entities, topics and relations while each page is indexed.
Alternatively choose `--llm api`, `--llm gemma-cpu` or `--llm gemma-gpu`; this enables enrichment.
The Gemma options connect to already running local servers on ports 8001 and 8002 respectively. Override
their base URL or model name with `--llm-base` and `--llm-model`. The worker checks the local model is
available before touching the queue and never sends external auth credentials to it.

The local proof-of-concept environments on this host can be served from the repository root with
`python3 apps/docmem/tools/run_local_gemma.py cpu --context 4096` or `gpu --context 4096`.

For answering, start the GPU server once in a persistent terminal or tmux session:

```bash
tmux new-session -d -s docmem-gemma-gpu \
  'python3 apps/docmem/tools/run_local_gemma.py gpu --context 4096'
docmem ask --db ~/.local/share/docmem/kb --llm gemma-gpu "Your question"
```

Each `ask` connects to the already loaded model; it does not start or stop the server.
The server disables per-token logits because docmem does not request log probabilities; this avoids
materializing logits for every prompt token. Requests requiring log probabilities are unsupported.
`--llm gemma-cpu` selects the CPU server. The 4096-token context in this example includes
both source passages and the answer. The existing GPU guard stops the server if free VRAM
falls below 20 GiB or another GPU compute process appears. Local answer selection does not
change the index's embedding model or make remote document sources available offline.
The context size is explicit: choose a size that fits the documents and available memory. GPU mode
uses full offload and stops if fewer than 20 GiB remain free or another compute process appears.
The worker follows supported Confluence content links, child pages and bridge wiki links; it does not
assess topical relevance. Failed sources remain in the frontier until `--retry-failed` is requested.

The Wikipedia trick on your own Confluence: each page version is a document, the index keeps byte ranges and
vectors, and `ask` fetches the version again to read a passage. No page text is stored.

```sh
export DOCMEM_CONFLUENCE_URL=https://confluence.corp.example   # the base of /rest/api; Cloud: https://acme.atlassian.net/wiki
export DOCMEM_CONFLUENCE_TOKEN=...                              # Data Center personal access token (Bearer)
# Cloud instead: DOCMEM_CONFLUENCE_USER=you@corp.example and an API token in DOCMEM_CONFLUENCE_TOKEN (Basic)
docmem scan-confluence --space ENG --space OPS | docmem index --db ~/kb --prune
docmem ask --db ~/kb "what is our retry budget?"
```

- **API:** the v1 content API, which Data Center, Server and Cloud all serve; read-only GETs, standard library only
  (no new packages). The token is sent only to `DOCMEM_CONFLUENCE_URL` and never written to disk.
  `DOCMEM_CA_BUNDLE` applies here too.
- **Versions:** a page's URI is `<base>/spaces/<KEY>/pages/<id>?version=<n>`. `--prune` with whole spaces removes a
  page's older versions and pages deleted from the space. `--page <id>` scans one page (never pruned around).
- **Text:** the `confluence/1` extractor turns the page's storage format into markdown: headings, paragraphs,
  lists, table rows (cells joined by ` | `), the code and noformat macros as fenced blocks, other macros' bodies.
  Images, attachments, user mentions and macro parameters are dropped.
- **Tabs:** `scan-confluence --extractor confluence/2` also preserves `ui-tab` titles as section headings.
  Choose it when creating a new index so tab content can be retrieved with its label.
- **Links:** labels become categories; links to pages become link targets (`<space>:<title>`), so `ask --links`
  follows them as it follows Wikipedia links, and `ask --link-notes` names them.
- **Self-check:** before writing anything, the first page's first passage is read back the way `ask` will read it.
  A site that does not serve page versions as docmem expects stops the scan there, with the reason.
- **Egress policy:** list the Confluence host for `runtime` (`ask` reads it); its role is a free label.
- **Tested** against a stand-in for the API (`tests/test_confluence.py`), not yet against a real Confluence: the
  self-check is what tells you on the first run.

## Any MediaWiki (`scan-mediawiki`)

scan-wiki's trick through a wiki's Action API instead of the Wikipedia dump: for Wikipedia without
dumps.wikimedia.org, and for any other MediaWiki (Fandom, an internal wiki).

```sh
docmem scan-mediawiki --api https://en.wikipedia.org/w/api.php \
    --title "Apollo program" --category "Apollo program missions" --depth 1 | docmem index --db ~/kb
```

- **Selection:** `--title` and `--titles FILE`, `--category` (article pages; `--depth N` levels of subcategories) and
  `--links-of TITLE` (the article pages a page links to). Redirects are followed; a title is scanned once.
- **Revisions:** each page's latest revision is a document named `<script path>/index.php?oldid=<n>`; on English
  Wikipedia that is the URI scan-wiki writes, and both read back the same way. Other wikis are read back through
  the `api.php` beside that `index.php`. The wikitext is extracted locally (`--extractor wikiplain/2`, as scan-wiki),
  never rendered by the server, so the text read back is the text indexed.
- **Links and categories** become link targets and categories, as with scan-wiki: `ask --links` follows links
  between the scanned pages.
- **Private wikis:** `DOCMEM_MEDIAWIKI_API` and a bot password (Special:BotPasswords) in `DOCMEM_MEDIAWIKI_USER` /
  `DOCMEM_MEDIAWIKI_PASSWORD`; the credentials go only to that API.
- **Politeness:** one request at a time, up to 50 pages each, with `maxlag`; HTTP 429 and "server busy" answers
  wait and are retried. Wikimedia asks for a contact in the User-Agent: set `DOCMEM_USER_AGENT`.
- **Self-check:** the first page's first passage is read back before anything is written, as for Confluence.
- **When the Action API refuses you** (Wikipedia answers HTTP 429 to some cloud addresses): `--transport rest` reads pages
  through `rest.php/v1/page` and revisions through `index.php?oldid=N&action=raw`; `--transport web` reads the
  article page (`/wiki/<title>`, whose page config names the revision and resolves redirects) and the raw revision,
  for when `rest.php` is throttled too. Both take `--title`/`--titles`/`--links-of` (links parsed from the
  wikitext, so links made by templates are not followed) but not `--category`. `DOCMEM_MEDIAWIKI_DELAY`
  (seconds, default 0.5) spaces their requests.
- **--prune:** the root is the whole wiki, as with scan-wiki: pages of that wiki not in this scan leave the index.
- **Egress policy:** list the wiki's host for `runtime` (`ask` reads revisions from it).

## SysML v2 models (`scan-sysml`)

`docmem scan-sysml` reads a SysML v2 textual model (a `.sysml` file or a directory of them) and writes the same
protocol stream: one `doc` per file, a `section` per named element (the path is `["model", NAME, "package P", ...,
"<kind> <name>"]`), a `passage` per piece of text (header, doc comments, `require constraint`, string values) and a
`link` per reference (`specializes`, `typed_by`, `satisfy` / `satisfy_by`, `allocate`, `connect`, `bind`, `flow`,
`perform`, `exhibit`, `import`, `#` metadata). Links have kind `"model"` and a fragment naming the relation. Nothing
in the model is executed; it is tokenized and parsed.

```sh
docmem scan-sysml ~/models/apollo --model-name apollo11 > apollo.jsonl
docmem index --db ~/kb_model apollo.jsonl          # a model DB of its own
docmem ask --db ~/kb_model --no-answer -k 5 "lunar module descent engine requirements"
```

- **Separate database:** SysML output belongs in a model DB only. Never index it into a prose DB: the two kinds of
  section and link do not mean the same thing.
- **Resolution:** a name is resolved to its qualified name when its first part is declared exactly once in the
  innermost enclosing namespace that declares it (a package or an element). Otherwise the target is the name as
  written. Names imported from other packages are usually written as they are.
- **Text:** a passage's bytes are the text as it appears in the file. Pieces separated only by whitespace form one
  passage, so a header and its doc comment are one; a rationale or a constraint is its own passage.
- **Not modelled:** transitions, successions (`first`, `then`), expressions in calc bodies and similar statements are
  skipped; their leading words are reported on stderr with `file:line` examples.
- **`check_stream`:** the link kind `"model"` is not in `docmem.links.KINDS`, so `tools/check_stream.py` reports every
  link as `bad` until `"model"` is added there. The passage and link offsets themselves check out.
- **KerML:** `.kerml` files are read by the same scanner (`format: "kerml"` on their doc record). Every file of a
  tree is parsed before the command stops, so all parse failures are listed with `file:line`.

### Metamodel, libraries and name resolution

The model DB gets its semantics in three steps. Each writes to the model DB only.

```sh
# 1. the abstract syntax as a concept scheme (SKOS, 177 metaclasses from KerML.kerml, Metaobjects.kerml, SysML.sysml)
python tools/import_sysml_metamodel.py --source SysML-v2-Release --out sysml_metamodel.ttl
docmem ontology load --db $MODEL --skos sysml_metamodel.ttl --scheme sysmlmeta
# 2. the standard libraries as a model of their own, indexed beside the model
docmem scan-sysml SysML-v2-Release/sysml.library --model-name sysml-library > library.jsonl
docmem index --db $MODEL library.jsonl
# 3. resolve every reference (no LLM) and show an element
docmem model-resolve --db $MODEL
docmem model-show --db $MODEL "Apollo11::LunarModule"
```

- **Metamodel:** the release has no `.ecore` or `.uml`. Its abstract syntax is the reflective libraries: each
  `metaclass X specializes Y` in KerML and each `metadata def X specializes Y` in SysML. A supertype that is not a
  metaclass (KerML's `Objects::Object`) is counted and dropped from `broader`. A concept's definition is its doc
  comment, which the release gives to only a few metaclasses, so most use their qualified name.
- **Metaclass of an element:** an edge `element -metaclass-> concept` from the keyword of its declaration. The
  keyword table is `KIND_METACLASS` in `sysml_resolve.py`. Modifiers that change no metaclass are notes
  (`individual part def` is a `PartDefinition` with note `individual`). A keyword that is not in the table is
  unmapped and listed in the report, with no edge. A bare `in x : T` (no keyword) is a `Feature`.
- **Resolved edges** between sections: `r_typed_by`, `r_specializes`, `r_subsets`, `r_redefines`, `r_satisfy`
  (satisfier to requirement, from `satisfy X by Y`, or the owner when there is no `by`), `r_allocate` (`allocate A to
  B`: A to B) and `r_perform`. Each carries `as_written`, `file` and `line`. Re-running replaces them. A graph keeps one
  edge per (source, target, relationship name), so each written statement gets its own relationship name,
  `r_satisfy@FILE:LINE#N` (`relation_id`): two identical `satisfy` lines are two edges, and the export emits both.
- **Resolution rules** (`docmem/sysml_resolve.py`): a head name is looked up in the enclosing namespaces, innermost
  first; in each: owned members, then inherited members (supertypes and typings, breadth first, so the most specific
  wins), then imports. `import X::*` brings in the public members of X, `import X::**` also those of the namespaces X
  owns, `import X::Y` just Y. An import is private unless `public import` is written, and only public imports are
  re-exported. A segment after `::` is looked up among the members of the namespace before it.
- **Implicit supertypes:** a definition or usage with no declared supertype takes the library base of its keyword
  (`part` → `Parts::Part`, `connection` → `Connections::Connection`, and so on: `DEFAULT_SUPERTYPE`), and every type
  has `Base::Anything` as its least specific supertype (KerML). `model-show` lists only the declared types: implicit
  ones are not edges.
- **Unnamed redefinitions:** a usage with no name of its own that redefines a feature (`part :>> crew { ... }`,
  `attribute :>> powerLoad = 450 [W];`, `ref :>> y;`, `:>> x;`, KerML `feature redefines x`) is named after that feature,
  as in SysML v2. Its section label is its kind and that name (`part crew`, `ref redefinition y`), and its stream record
  carries `"unnamed_redefinition": true` (the DB keeps no such flag). It is the source of its `r_redefines` edge, and
  its body is a scope for its children (`...::crew::spaceSuits`).
- **Anonymous usages:** an unnamed usage with a body and no redefinition (`part : T { part x; }`) is a scope for the
  names in its body, through its own typings. It has no section, so a reference inside it resolves but writes no edge
  (status `anonymous`). Its body's qualified names carry a `<anon OFFSET>` segment. A bare `part : T;` has neither a
  section nor a scope, and its links belong to the enclosing element. Unnamed specializations (`part :> x`) are not
  renamed.
- **Aliases:** `alias X for Y;` is an element of kind `alias`; a lookup that finds it continues at Y. Short names
  (`<'FLR-R001'> Name`) are second keys of their element.
- **What is approximated:** redefinition is matched by name, not by feature identity, and a feature with the same name
  in two supertypes at the same depth is the first one written. Feature chains (`a.b.c`) look each segment up as a member
  of the namespace before it, not of the feature's type, so `that.edges` is unresolved. A name that matches two elements
  is ambiguous and stays unresolved, not guessed: `MagneticDipoleMomentUnit` in `SI.sysml` is one such case (two
  definitions public-imported into `ISQ`). Import visibility defaults to private, as in KerML; the resolver assumes it.
  Nested `import X::**` is followed through owned namespaces only. Qualified names are the scanner's, without the model
  name: two models that declare one top-level package name share it. `subject`, `actor` and `stakeholder` have no usage
  metaclass in the reflective model, so they are unmapped. `model-resolve` re-parses the source files because the graph
  keeps no link offsets and no visibility; every parsed element must match a stored section (or the command stops), so
  a stale index is caught rather than read.
- **Not resolved:** successions and `end x [1] feature y` with a multiplicity before the keyword (`y` is not declared),
  and KerML's implicit `that` and `self` where the scope does not reach `Base::Anything` (`subsets that`).
- **`model-show`** reads only the graph: the metaclass and its ancestors in the metamodel, the owner, the types up to
  the library roots, the owned features, and the inherited features (from every type, transitively, each name once,
  from the most specific type, with redefinitions applied).

### Export to nomograph-sysml and sysmldiag

The resolved model can be read by nomograph-sysml and by sysledge's sysmldiag, in nomograph's index format.

```sh
docmem model-export --db $MODEL --model apollo11 --out apollo_index.json      # add --include-library for all of it
nomograph-sysml stat --index apollo_index.json
PYTHONPATH=tools python3 -m sysmldiag --index apollo_index.json --out reports/diagrams --views all --format mermaid
docmem model-check --db $MODEL --model apollo11                               # nomograph's checks, stored as findings
docmem model-gaps  --db $MODEL --check UnverifiedRequirements --under TechnicalRequirementsPackage
```

- **Targets** are the resolved qualified names (`r_typed_by`, `r_specializes`, `r_subsets` as `Specialize`,
  `r_redefines`, `r_satisfy`, `r_perform`, `r_allocate`). Member comes from each element's owner, and an element's
  `doc` from its own doc comment, read back from the file.
- **Library elements** are exported where a model element refers to them, with their owners. `--include-library`
  exports all of them. A SysML keyword not in `KEYWORD_KIND` is exported as `generic_usage` and listed in the report.
- **Not exported:** imports, `bind`, `connect`, `exhibit` and transitions (the DB keeps none of them as resolved edges),
  and the `#refinement` statements that nomograph lists as elements. A relationship's span is its whole line, since the
  DB keeps lines but no columns.
- **Model checks** run nomograph's `check all --detail` on the export. Each finding is a `ModelFinding` node with an
  `about` edge to its element's section. A re-run replaces them. `model-gaps` lists them.

## Decision models (Microsoft Decision-1 / Kev)

`docmem/decide.py` is a small client for System One-style decision models: one request per state, with many
questions (yes/no probability, a choice distribution, or a score). Answers are cached in a JSONL file, keyed by a hash
of model, state and question; the state text is never written.

```sh
export DOCMEM_DECIDER_URL=https://your-resource.cognitiveservices.azure.com   # or http://localhost:8080 for Kev
export DOCMEM_DECIDER_KEY=...           # the api-key (Kev: optional, sent as "local")
export DOCMEM_DECIDER_MODEL=your-deployment                                   # or the Kev model
docmem decide-check                     # one request: prints the parsed answer and the raw JSON
```

- **Flavor:** `DOCMEM_DECIDER_FLAVOR=foundry|kev`; by default `foundry` when the URL names Azure, else `kev`.
- **Entra:** `DOCMEM_DECIDER_AUTH=entra` (foundry) sends a token from `azure-identity` (`pip install azure-identity`).
- **Flags:** `docmem decide-check --url --key --model --flavor --auth --type noul|choice|score`; a flag overrides its variable.
- **Foundry field names are not documented.** The parser tries `probability`, `noul`, `p`, `value` for a yes/no
  probability, `probabilities` or `distribution` for a choice, `score` or `mean` for a score, and says on stderr which
  fields the first answer had. Run `decide-check` once and pin the names in `decide.py` if they differ.
- **Python:** `Decider.from_env(cache=Path("kb/decider_cache.jsonl")).decide(state, {"safe": {"type": "noul", "instructions": "Is it safe?"}})`
  returns `{name: Decision}` with `p_yes`, `probabilities`, `score`, `choice`, `confidence` and `raw`.

## The store

Since 0.2 docmem writes its own store, `docmem/kb.py`, instead of going through cognee and its Ladybug graph. It keeps
the part of cognee's model docmem used, and nothing else:

- **Tables**, Lance format, written by nanolance under `<db>/store/`: `passages`, `images` (and `units`, with `--hierarchy`), a
  row each with typed columns, the vector and the blob link `content`; `graph_nodes` for every other node (id, type, name,
  properties as JSON); `graph_edges` (source, relationship, target, properties); and one vector table per other index
  field, `<Type>_<field>`, of ids and vectors only; `looks_siglip2`, what the pictures look like
  ([`--look`](#finding-pictures-by-what-they-show---look)). The system map is in the `map_*` tables
  ([docs/MAP.md](docs/MAP.md#where-it-is-stored)). The keyword index is under `<db>/system/databases/`.
- **DataPoint**: a node's id derives from its `identity_fields`; a field holding another node (or a list of them) is
  an edge named after the field; each `index_fields` field is embedded; a `Field(exclude=True)` field is embedded but
  never stored, so passage text is in no table (`tools/check_no_text.py`). `metadata["table"]` gives a type its own table,
  and its `link()` the source bytes a row stands for.
- **Search** is exact. The vectors stay in memory while their table does not change (up to 256 MB; a larger table is
  searched on disk).
- **Reading the source:** docmem opens local files itself, anew each time, because nanolance keeps a file open and would
  go on reading one that was replaced. A page of Wikipedia or another MediaWiki is read by nanolance through the link (which
  needs a nanolance built with libcurl), else by docmem's own download or the wiki's API. Some wikis answer the plain
  address with a check for robots or a login; docmem notices, since the text must match its hash, and uses the API.
- **Embeddings** as cognee made them: fastembed locally or an OpenAI-compatible server; an empty text gets a zero
  vector, and a text longer than the local model takes at once is embedded as two overlapping halves, averaged,
  rather than cut off.
- **No Cypher.** The graph patterns docmem matched (one or two hops by relationship name, node ids and node types) are
  `KB.edges()` calls.
- **Writes** hold a file lock in `<db>/store/`; reads take none. Single user.

An index built by an older docmem is refused with a message: index into a new `--db`.

`tools/bench_store.py` times the tables without an embedding model. For 20,000 passages (4 cores), before and after
passages got their own table: the nearest 10 passages to a question 16 → 6 ms, the nearest 100 18 → 9 ms; writing
them takes about the same time.

`tools/parity.py` runs two docmem installations over one corpus (index, re-index, retrieval, then an edit with
`--prune`) and reports where they differ. Against 0.1 on this repository's `docs/`: the same nodes, the same update
counts after the edit, and the same top-10 passages and distances for all 24 questions, before and after.

## Alignment with a model DB

`docmem align` links model elements (SysML sections) to prose documents, with no LLM, into a separate directory:

```sh
docmem align --kb KBDB --model MODELDB --model-name apollo11 --out ALIGNDIR
docmem ask --db KBDB --with-model ALIGNDIR --model-db MODELDB "question"   # prose questions, plus model items
docmem ask --db MODELDB --with-prose ALIGNDIR --prose-db KBDB "question"   # model questions, plus prose items
```

- **Direct:** each element is scored against each document (name, keyword, vector); the top documents above the threshold are kept.
- **Propagation** (`--no-propagate` turns it off): an element with no direct row inherits the documents of its model
  relations: a requirement takes its satisfier's (`satisfied by`), a usage or specialization takes its definition's
  (`typed by`, `specializes`), a requirement definition takes its usages' (`usage of`), and an element takes its owner's
  (`owned by`). Each link multiplies the score by 0.8, at most two links, three documents per element. A row records
  its `basis` (`direct` or `propagated`), the `origin` element and the `path` of relations it came along.
- **Query search:** with `--with-model` / `--with-prose`, the question is also searched in the other DB (model elements
  by their centroid, prose passages by their vectors); `--aligned N` items each. Items are marked `found_by`:
  `alignment` (stored rows), `query`, or `alignment+query`. `--no-query-align` keeps only the stored alignment.
- **Coverage:** `meta.json` and the `align` output count elements aligned directly and with propagation, per kind.

### From the model's own provenance (`align --from-provenance`)

A model that cites its sources (`@Provenance { source = "repo@commit:path#anchor"; }`) states its alignment itself, so
no scoring is needed:

```sh
docmem scan ~/repo --ext .h,.cpp,.yml,.cmake --name CMakeLists.txt --include-hidden | docmem index --db ~/kb
docmem align --from-provenance --kb ~/kb --model ~/model_db --model-name NAME --corpus ~/repo --repo repo@commit --out ALIGNDIR
```

- **Owner:** an annotation belongs to the innermost model element whose declaration holds it.
- **Anchor:** a markdown heading slug (`#scope--non-goals`) names that section's passages (`heading`); a code symbol
  names the passages where it is declared (`definition`) or, failing that, mentioned (`mention`); no anchor names the
  whole file (`file`); an anchor found nowhere gives the whole document at a lower score (`anchor-unmatched`).
- **Rows:** signal `provenance`, one row per element and document, as `align` writes them, so `ask --with-model` reads
  them unchanged. `meta.json` counts the annotations, the anchor forms and the sources whose file is not in the KB.
- **Code and text files** (`scan --ext`, `--name`) are cut with no heading detection, so a `#` comment in CMake or YAML
  is not a section; their passage path is the file name. `--include-hidden` reads hidden directories such as `.github`.

### SharePoint Word PDF enrichment

The crawler prepares an additional, revision-bound extraction for SharePoint `.docx` files. It exports the document through the local bridge and uses docmem to extract every PDF page's text and detected tables, render a PNG, and obtain a vision model description. The generated Markdown, PDF and images are stored together in the database's private, size-bounded source cache; passages, vectors and identifier links are indexed separately. Vision text is a model-generated interpretation, and detected tables can be inaccurate or incomplete.

Install docmem with its declared dependencies and set `DOCMEM_AUTH=token-cmd` (or configure `ANTHROPIC_AUTH_TOKEN` / `DOCMEM_API_KEY`) for vision descriptions. The PDF and Visio extraction code is included in docmem. Every described page invokes the configured vision model. The running crawler must be restarted to load code changes before it can process newly discovered Word documents.

To prepare and index all previously indexed SharePoint DOCX revisions, run:

```bash
.venv/bin/docmem docx-pdf --db ~/.local/share/docmem/kb
```

List the Word documents already indexed, along with any indexed extraction URIs, using
`docmem documents --db ~/.local/share/docmem/kb --docx`. This inventory contains
indexed revisions; it does not include pending or failed crawl queue entries.
To inspect the frontier instead, add `--status pending`, `--status failed`, or
`--status done`; failed entries include the recorded error. `--status all` returns
both the indexed inventory and the matching queue entries. Queue entries can be
different links to the same file.

The backfill prepares artifacts while crawling continues, then waits for the current crawl item before indexing so the two processes do not write the keyword index concurrently. Rerunning reuses complete artifacts that remain in the cache. `--uri` selects a single original bridge revision. Graph enrichment is enabled by default; use `--no-enrich` to skip it.

A derived URI begins with `docmem-docx://`. Read passages with `docmem documents --db DB --uri DERIVED_URI`; materialize its PDF, Markdown, and page images into an empty private directory with:

```bash
.venv/bin/docmem docx-pdf --db ~/.local/share/docmem/kb \
  --uri "$DERIVED_URI" --assets /path/to/private/output
```

Read-back checks the current SharePoint file identity and eTag. A changed file is reported as changed; an artifact evicted from the bounded MRU is reported missing and needs reprocessing. LLM-generated descriptions cannot be reconstructed byte-for-byte after eviction. The extracted Markdown includes links to images relative to the materialized output directory. The original bridge text remains separately indexed.

### Export a scope in one pass

```bash
docmem export --db "$DB" my-scope my-scope-export                 # sections, assets, links, coverage
docmem export --db "$DB" my-scope check --check-only --min-sections-ok 99
docmem export --db "$DB" CH-project out --match "CH-project"      # save the scope from matches first
docmem export --db "$DB" my-scope my-scope-export --resume        # continue an interrupted export
```

One process reads every indexed section once, with the same verified read-back as `docmem read`, and writes:

| File | Contents |
|---|---|
| `plan.json` | the scope's documents in export order (Visio, SharePoint DOCX, Excel, PDF, other SharePoint, Polarion, Confluence, others), pinned when the export starts; `--resume` uses it |
| `documents.jsonl` | one record per document: source type, `original_uri`, read status, section counts, `text_path`, Visio text and file paths, rendered Word/PDF assets |
| `sections.jsonl` | one record per indexed section, in source order, with its text and status (`ok`, `changed`, `missing`, `unavailable`, `no_passages`) |
| `links.json`, `links.tsv` | direct source links with their source section, and `#fragment` matched to a unique heading of the destination |
| `coverage.json`, `coverage.md` | documents, sections, links and assets counted by status and source type, and every document that is not fully ok |
| `assets/NNNNNN/` | `text.md`; for Visio `shapes.txt`, `connectors.txt`, `vision.txt`, `original.vsdx`, `preview.png`; `rendered/` for cached Word/PDF extractions with their images |

`--workers N` (default 4) reads N documents in parallel; each source is fetched once per document and every section is a slice of it, checked against its indexed hash. Output does not depend on the worker count. `--check-only` reads and verifies everything but writes no text or assets: use it to test that a corpus is fully readable. `--min-documents-ok` and `--min-sections-ok` exit 3 below a percentage. Confluence sources use `DOCMEM_CONFLUENCE_TOKEN`.

On a 200-document local corpus (1,200 sections, 1,000 links), `docmem export` took 0.8 s and the two scripts below took 149 s for the same sections and links; with remote sources, read-back time dominates both.

### Obsidian vault from an export

```bash
docmem export --db "$DB" my-scope my-scope-export
docmem vault my-scope-export ~/vaults/projects     # writes ~/vaults/projects/my-scope/
docmem vault --check ~/vaults/projects             # exit 1 on a broken link, heading or front matter
```

One note per document, named after its title (characters Obsidian cannot use in names become `-`; equal titles get ` (2)`). Each note has YAML front matter (`source` = the original URL, `indexed_uri`, `source_type`, `status`, `sections`, `doc_sha256`, tags `docmem/status/...` and `docmem/source/...`; `revision_status: superseded` or `draft` when the file sits in a folder such as `Archive/` or `Drafts/` or states its own status near the top ("Status: Superseded"), with a caution callout; `same_as` links to the same document in another format, such as the PDF and HTML of one file or a DOCX and its PDF extraction), an "Open original" link, every indexed section in source order, and a folded `Outgoing links` callout. Links become `[[Note#Heading|text]]` when the destination is in the export, written by its shortest unambiguous name (Obsidian's "shortest path" rule: `[[Line]]`, or `[[scope/Line]]` only when two notes share the name; a heading that occurs twice gets its parent: `#Electrical#Wiring`). Names are chosen so that no two notes in the vault share one, which makes the links resolve whichever folder is opened as the vault (opening the scope folder itself works too), `[text](url)` when the link has a `target_url`, and stay plain text otherwise. The index stores each link's anchor text, not its position, so a link is placed on the section's own markdown link with that text, else on the first free occurrence of the text; links that cannot be placed are still in the callout. A section whose text could not be read is a warning callout with its status. The scope also gets `<scope> index.md` (documents by source type, with status and original) and `<scope> coverage.md`. `docmem vault` runs the check after writing.

Assets the export saved are copied to `<scope>/_attachments/<Note>/`. A Visio note embeds its preview under the source callout and links the `.vsdx`. A rendered Word/PDF note links the PDF and embeds each figure where the extracted text references it (`![alt](document_figures/x.png)` becomes `![[scope/_attachments/Note/rendered/document_figures/x.png|alt]]`). A figure that was not exported stays as it was. The check also verifies every embed and every link to an attachment.

Index pages go under `<scope>/_index/`, one page per kind of term, grouped by first letter. Each entry lists every section it occurs in, in export order, with the number of mentions (`--max-refs N` caps the list, default 200):

| Page | Entries | Found by |
|---|---|---|
| Identifiers | controlled IDs (`REQ-12` and `REQ 12` are one entry) | the database's `id_prefixes` (saved in the export's `terms.json`) |
| Concepts | concepts `docmem improve` merged across documents | name and other names, whole words, any case |
| Ontology | SKOS concepts `docmem classify` linked documents and sections to | the stored classification, with its score (by meaning, not by the words) |
| Learned terms | the catalog's learned aliases | whole words, any case |
| Phrases | your own list: `docmem vault --terms FILE`, one per line, `Term = other name; other name` | whole words, any case |
| Topics | every page the sections link to | the export's links; links to the target's note and its original |

Terms are matched in the verified section text; link URLs and image paths are not searched. `<scope>/_index/<scope> indexes.md` lists the pages, and the scope's index note links to it. `--no-index` writes none.

**Wiki images, galleries, infoboxes and tables.** The indexed text of a wiki article (wikiplain) leaves these out. `docmem export` reads them from the same revision's wikitext (no extra request: the export already reads that revision) and writes `assets/NNNNNN/media.json`: each image, gallery item and `{{multiple image}}` with its caption and section, each table as a markdown table (rowspans carried down, colspans repeated, value templates such as `{{convert}}` rendered), and the infobox as a field/value table. `--media-width PX` also downloads a PX-wide thumbnail of every file through the wiki's `Special:FilePath` (an SVG comes as PNG, a video as a still); without it nothing is downloaded. A thumbnail is optional, so a download is tried twice; after five refusals in a row (HTTP 429) the rest of that document's thumbnails are skipped, and a thumbnail over 3 MB (an animated GIF is the whole animation) is not kept. Those images are embedded from the wiki instead. Any `Retry-After` docmem honours is capped at 60 s. `docmem vault` puts them back in their sections: a saved thumbnail is embedded from `_attachments/<Note>/media/`, otherwise the wiki's own 640 px thumbnail is embedded by URL (Obsidian loads it when online). Each image is followed by its caption and a link to its file page, which names the author and licence; check those before reusing an image. The infobox is a folded callout under the source line. An item in a section the text skips (See also, References) goes to the nearest section the note has.

### Export a saved scope one document at a time

```bash
docmem get-next-document --db "$DB" my-export my-scope
# Pass the returned next_cursor as the final argument on the following call.
tools/export-project.sh "$DB" my-scope my-scope.jsonl
```

Omit the cursor or pass an empty string or `0` to start. Each traversal pins the scope's ordered revision list in a private manifest under `DB/.sessions`. The order is Visio, SharePoint DOCX, Excel, PDF, other SharePoint, Polarion, Confluence, then other sources. Reusing a continuation cursor reads the same indexed revision without advancing another caller. Live read-back may report a change or an unavailable revision.

Exit 0 returns a document and its next cursor as JSON, including a read status for missing or unavailable content. The call after the last document exits 1 with `{"document":null,"next_cursor":null,"done":true}`. Command errors use exit 2 or higher. Pass `--metadata-only` to skip text read-back and attachment discovery.

`tools/export-project.sh PROJECT` uses the database in `DOCMEM_DB` and writes `PROJECT.jsonl` in the current directory. Use `tools/export-project.sh DB PROJECT [OUTPUT.jsonl]` to specify a database and output. The script uses a matching saved scope when available. Otherwise, it saves a new scope from indexed title and keyword matches for the supplied project or customer name. These matches are a candidate set. Pass a curated scope for exact membership.

The exporter requires `jq` and `curl`, supports `DOCMEM_BIN`, and creates an `OUTPUT.jsonl.assets` directory beside its JSONL. It saves verified passages as Markdown, downloads available Visio originals and previews from the bridge, and materializes available cached Word/PDF extractions. Visio passages also go into `shapes.txt`, `connectors.txt`, and `vision.txt` when verified text exists for those sections. Their paths are recorded in `visio_text_paths`. JSON records also include local paths and asset download status. Other source types export their verified text.

The scripts below predate `docmem export` and give the same sections and links in two passes. Export details directly by project or use a completed JSONL for exactly the revisions it contains:

```bash
tools/export-project-details.sh my-scope            # with DOCMEM_DB set
tools/export-project-details.sh "$DB" my-scope my-scope-details
tools/export-project-details.sh "$DB" my-scope.jsonl my-scope-details
docmem get-next-section --db "$DB" my-reader "$INDEXED_REVISION_URI"
docmem get-next-section --db "$DB" --all my-reader "$INDEXED_REVISION_URI"
```

Both project exporters use an existing `DOCMEM_CONFLUENCE_TOKEN` first. Otherwise, set `DOCMEM_CONFLUENCE_TOKEN_CMD` to an executable that prints a current token, and set `DOCMEM_CONFLUENCE_URL` to its Confluence site.

The second pass writes `links.json` with direct recorded source links, source section IDs, and destination fragments, plus a flat `links.tsv` for browsing or filtering. It resolves a fragment when it matches a unique indexed heading and records unresolved or ambiguous cases. Destinations outside the export remain visible. `sections.jsonl` records all indexed sections by document, in source order, with a read-back status for each, including headings without passages. Both commands use the index and existing source read-back, with no LLM call. Pass the returned cursor to `get-next-section` to continue or use `--all` to read a document in one call. The default reads the full indexed section. Use `--max-bytes 6000` for the default `docmem read` section limit.

### Structured Excel and ARXML

List indexed sources or inspect the crawl frontier:

```bash
docmem documents --db "$HOME/.local/share/docmem/kb" --xlsx --status all
docmem documents --db "$HOME/.local/share/docmem/kb" --arxml --status all
```

Scan local `.xlsx`, `.xlsm`, or `.arxml` files into the normal indexing protocol:

```bash
docmem scan-structured /path/to/matrix.xlsx /path/to/system.arxml | docmem index --db /path/to/index
```

For an indexed SharePoint `.xlsx` or `.arxml` bridge revision, after restarting the bridge with the updated `/docmem/structured` endpoint:

```bash
docmem scan-structured --db /path/to/index --bridge-revision "$REVISION_URI" | docmem index --db /path/to/index
```

Excel passages retain each worksheet, row number, cell column and value, plus formulas and local-file hyperlinks where available. A header-scoring heuristic proposes header names; they are explicitly marked as inferred, and rows above the candidate header remain present. Check the source for merged cells, multiple table regions, formula results and inferred labels. ARXML passages preserve XML element paths, occurrence numbers, attributes and text; this is generic XML extraction, not a validated AUTOSAR semantic model. Local scans verify the original file hash at read-back. SharePoint scans cache the structured source under its file identity and eTag and check the revision before reuse. The SharePoint workbook API reports an error for ranges above 10,000 cells; docmem will not silently index a partial sheet. The MCP text reader limits SharePoint ARXML files to 5 MB. SharePoint `.xlsm` and legacy `.xls` are not currently supported by the structured bridge route. Restart the crawler to load automatic structured indexing for newly visited SharePoint `.xlsx` and `.arxml` files. Coordinate writes with the active crawler: the current keyword index is not safe for concurrent indexers.

### Rebuild a source with the current extractors

To redownload and reprocess one document and force its index entries to be rebuilt, use its indexed source revision URI, one of its derived extraction URIs, or its SharePoint URL (including a short link):

```bash
docmem rebuild --db "$HOME/.local/share/docmem/kb" \
  --uri "$DOCUMENT_URI" --refresh
```

Graph topics, entities and summaries are regenerated by default using the configured docmem LLM; use `--no-enrich` to skip graph enrichment. DOCX refresh also regenerates its PDF, page images and vision descriptions. XLSX and ARXML refresh re-downloads the structured source through the bridge. The bridge resolves SharePoint short links to the upstream filename before choosing the extractor; the original sharing URL is retained when fetching. Rebuild prepares the source while the crawler runs, then takes priority for the index lock after the current crawl item completes. The bridge and crawler need the current code; the structured bridge endpoint is unavailable until the bridge is restarted. Local files are read again. The command refreshes one document and does not refresh the documents it links to.

Generated artifacts receive a content-specific URI, so older citations are not silently changed. Older indexed extractions can still appear in search results; inspect their revision and URI when comparing them. Cache eviction may remove either artifact. Agents must query docmem again to see the rebuilt content; existing conversation context is not rewritten. Large SharePoint sheets and ARXML files are still subject to the upstream limits described above.

### Traverse evidence units

Agents can read a document's verified passages as ordered units:

```bash
docmem units --db "$HOME/.local/share/docmem/kb" --uri "$DOCUMENT_URI"
docmem units --db "$HOME/.local/share/docmem/kb" --uri "$DOCUMENT_URI" --after "$UNIT_ID"
docmem units --db "$HOME/.local/share/docmem/kb" --uri "$DOCUMENT_URI" --sheet 'VAR1 (B1)'
```

Each unit includes its heading path, extracted-source byte offset, length, SHA-256 and stable unit ID. Structured spreadsheet rows and ARXML elements include parsed `data`. `--sheet` selects the exact named worksheet; it does not infer system variants or automatically include shared sheets. DOCX vision blocks and published Visio AI descriptions are marked `generated_vision`; verify their assertions against the page image or native topology. `--after` resumes only if that unit is still present; unavailable or changed passages are reported without their text. Unit boundaries follow existing indexed passages, so a previously split large table or row may still need adjacent passages.

### Agent-contributed relationships

Agents can propose directed or bidirectional **candidate** connections between existing graph nodes. First obtain endpoint IDs with `docmem relationships --db DB identifier AS1234`, or use the document `node_id` and a unit's `passage_id`. Obtain a verified `unit_id` and its revision URI with `docmem units`.

```bash
docmem relationships --db "$DB" propose \
  --subject "$SUBJECT_NODE_ID" --predicate connected_to --object "$OBJECT_NODE_ID" \
  --scope 'SYS-A B0' --agent "$AGENT_ID" --evidence-uri "$DOCUMENT_URI" --unit-id "$UNIT_ID"

docmem relationships --db "$DB" vote --assertion "$ASSERTION_ID" \
  --stance dispute --agent "$OTHER_AGENT_ID" --evidence-uri "$DOCUMENT_URI" --unit-id "$UNIT_ID" \
  --rationale 'Explain the interpretation without copying source passages'

docmem relationships --db "$DB" list --node "$SUBJECT_NODE_ID"
```

Add `--bidirectional` when proposing a symmetric relation. Every proposal includes an initial support event; events retain the contributor, stance, rationale, unit identity, source revision, byte span and hash. `--agent` is a caller-supplied label, not authenticated identity. Repeat submissions do not count as additional agents. The review output distinguishes distinct source identities from agents, separates generated-vision support, and shows disputes. Counts include only evidence that is still readable and verified; missing endpoints are marked orphaned. Source identity groups a SharePoint original and its derived extractions together. Counts are not probabilities and do not prove the claim; every relation remains a candidate. The list is ranked by verified source-extraction sources, all verified sources, then distinct supporting agents. Candidate links can be inspected and traversed explicitly. `docmem ask --agent-links` supplies related candidates as navigation hints to the chat model; they are not cited evidence and do not automatically retrieve their evidence sources. Use `relationships list` to inspect the actual supporting and disputing sources.

### Inspect native Visio topology

```bash
docmem topology --db "$HOME/.local/share/docmem/kb" --uri "$VISIO_REVISION_URI"
```

For an indexed published `File:…vsdx` revision, this returns all pages' native shape IDs, labels, grouping, connectors, explicit and inferred edges, unresolved endpoints, text bindings, and geometry. It checks that the published text revision is the indexed one, reports a locally computed SHA-256 for the downloaded original and links the one published preview page. The original hash is not compared against a publication digest; verify inferred endpoints against the drawing. Parsed topology is reused from the private bounded source cache by revision and original byte hash; the original is downloaded to calculate that hash on each call. This command exposes structured data to agents but does not yet index each shape or connector as a graph node.

### Refresh systems or topics

Preview all indexed documents matching any supplied keyword, title or graph topic:

```bash
docmem refresh-topic --db "$HOME/.local/share/docmem/kb" \
  --topic SYS-A --topic VAR1
```

Add `--uri` for an indexed source URI or SharePoint URL that the search did not find; repeat it for additional sources. By default this includes all indexed documents reachable through recorded outgoing links, which may include a large part of the dataset. Add `--no-follow-links` to restrict selection to directly matching documents. Add `--run` to create a persistent job and redownload, reprocess and reindex the selection, including supported derived documents. The command prints the job ID; resume an interrupted job and retry failed items with `docmem refresh-topic --db "$HOME/.local/share/docmem/kb" --resume JOB_ID`. Completed items are not repeated. Refreshes coordinate writes with the crawler; configure the same LLM and SharePoint environment used for `docmem rebuild`. The selection is based on what is already indexed and is not proof that all related documents were found.

SharePoint PDF exports are inspected for hyperlink annotations. The bridge indexes those links and the PDF extraction retains them with page context; supported Confluence, Polarion and SharePoint destinations are placed in the shared crawl queue after indexing. The graph records a `links_to` edge from the source passage or document to a target, and an `is_target` edge from a matching indexed destination. A PDF export may omit links present in the original Office document, and image-only links cannot be guaranteed; verify the original when completeness is required. Previously indexed documents need a refresh to acquire newly extracted links, and the crawler must be restarted to load new link-discovery code.

### Explore linked documents

```bash
docmem linked-documents --db "$HOME/.local/share/docmem/kb" \
  --uri 'http://127.0.0.1:8000/w/index.php?oldid=6561'
```

The JSON contains reachable indexed documents with their hop distances, directed `links` with the source passage and anchor, and `unresolved` targets for which no indexed destination is connected. `--direction incoming` finds documents linking to the root, and `--direction both` traverses in either direction. Traversal visits each source revision once and terminates on cycles; cycle edges are retained as evidence. DOCX and structured extractions are grouped with their source revision. This reads the existing graph without checking live sources; missing, older, unrefreshed or differently encoded links can make the results incomplete. Following all links may return much of the dataset.

### The system map (`docmem map`)

What the map and its cards are, how they are built and where they help: [docs/MAP.md](docs/MAP.md).

Search helps a reader who knows what to ask. The system map helps before that: which variants and components the
documents describe, which document is the authority for what, what is known about each component, where sources
disagree and what no source covers.

```bash
export DOCMEM_LLM_CMD="claude -p --model haiku"   # or DOCMEM_API_BASE + DOCMEM_MODEL
docmem map build --db "$HOME/.local/share/docmem/kb"            # new and changed documents only
docmem map show  --db "$HOME/.local/share/docmem/kb"            # the overview, one page
docmem map show  --db "$HOME/.local/share/docmem/kb" "inlet pump"   # one component: facts, variants, sources
docmem map find  --db "$HOME/.local/share/docmem/kb" "what limits the flow"   # single claims, nearest in meaning
docmem map add   --db "$HOME/.local/share/docmem/kb" "Relief opens at 8 bar" --about "inlet pump" --from H3
docmem query     --db "$HOME/.local/share/docmem/kb" --diff "Rig A" "Rig B"   # symbolic variant diff, --tree, --paths, --rollup, --conflicts, or Datalog
```

- **Build** reads each document once (one model call per 24,000 characters), then joins the names and looks for
  contradictions. A claim whose numbers are not in its document is dropped, and a claim cited to the wrong line is moved
  to the right one. `--limit N` and `--only TEXT` build it in steps.
- **It grows by documents and by readers.** A later build reads only what changed. `map add` takes a fact, a
  `--conflict`, a `--gap` or a correction (`--wrong ID`) from a reader, who must have read the source in the same
  session; numbers are checked, duplicates refused, and an addition whose document changed is marked stale.
- **Exact questions (`docmem query`):** the map as Datalog, with presets for what differs between variants (`--diff`), parts and
  connections (`--tree`, `--paths`), totals of mass, power and cost (`--rollup`) and quantities that cannot both hold
  (`--conflicts --verify`). Every answer has its sources ([docs/MAP.md](docs/MAP.md#symbolic-queries-docmem-query)).
- **The overview stays a page**: each section is capped, the detail is in the component cards.
- The map holds claims and line numbers in Lance tables under `<db>/store`, no passage text, and never changes how search ranks.

On a test with 35 technical files the map helped a small agent with open requests, and LLM enrichment (`--enrich`) added
nothing measurable ([results](docs/eval/2026-12-21-librarian/RESULTS.md)). Build the map first.

### Engineering catalog and demand-driven learned index

`docmem` maintains a local, zero-URI-read catalog over controlled part/spec identifiers (`id_prefixes` in `docmem.json`), demand-driven learned aliases, and engineering-native LLM entities (`DocEntity`, optionally embedded in `DocEntity_name` when `"embed_entities": true` in `docmem.json`).

```bash
# Fast zero-URI-read local lookup (controlled IDs, learned aliases, and entities)
docmem catalog lookup --db "$HOME/.local/share/docmem/kb" "MulticamSplitter"

# Pin a verified alias -> passage pointer, inspect search hit counts, flush, or prune
docmem catalog pin --db "$HOME/.local/share/docmem/kb" "MulticamSplitter" <passage_id>
docmem catalog stats --db "$HOME/.local/share/docmem/kb"
docmem catalog flush --db "$HOME/.local/share/docmem/kb"
docmem catalog prune --db "$HOME/.local/share/docmem/kb" --min-hits 2 --dry-run

# Private query: opt out of automatic demand-driven learning and hit counting
docmem ask --db "$HOME/.local/share/docmem/kb" --no-learn "sensitive query"

# Re-read existing documents and upgrade to engineering-native enrich/3
docmem upgrade-enrichment --db "$HOME/.local/share/docmem/kb" --dry-run
docmem upgrade-enrichment --db "$HOME/.local/share/docmem/kb" --limit 50
```

- **Configurable defaults in `docmem.json`:** new KBs write `"id_prefixes"` (`ITM`, `CAB`, `CAM`, `AS`, `IT`, `SY`, `BH`, `REQ`, `ICD`, `ECU`, `PCB`, `PN`, `BOM`) and `"embed_entities": true`. Edit `docmem.json` to add or remove controlled-part prefixes or disable entity embeddings (or pass `--no-embed-entities` on `index` / `upgrade-enrichment`).
- **What is learned:** only names, acronyms, IDs and phrases; a plain single word ("card") is not, unless pinned by hand. A learned alias inside a longer query adds at most two hits after the best search hits. A KB used with an older version may hold plain words that push better hits away: `docmem catalog prune --common` removes them.
- **Demand-driven learning:** `docmem ask` records verified (`status == "ok"`), cited hits to `<db>/learned_index.jsonl` by default (zero Lance commits on read; pass `--no-learn` to opt out). Pending aliases are batch-flushed into Lance by `catalog flush`, `compact`, or `improve`, and every active learned term is automatically scanned in newly indexed or re-examined passages. Search hit counts are tracked in `<db>/catalog_stats.json` so rarely used terms can be pruned with `docmem catalog prune`.
- **Batch embeddings:** set `DOCMEM_EMBED_BATCH_SIZE` (default `256`) to tune batch size for local `fastembed:*` or external `openai:*` embedding servers (such as `openai:gemma-embeddings`). `upgrade-hierarchy --batch N` batches `DocUnit` writes across documents.

### Compact and prune the Lance store

```bash
# Dry run: see reclaimable old versions and bytes per table
docmem compact --db "$HOME/.local/share/docmem/kb" --dry-run

# Flush pending learned aliases, compact fragments, materialize deletions, and prune old versions
# Add --delete-unverified only when no other writer (crawl / upgrade) is running
docmem compact --db "$HOME/.local/share/docmem/kb" --delete-unverified
```

`docmem compact` coordinates on `<db>/store/.write.lock`, compacts every Lance table in `<db>/store/`, prunes old versions (default `--older-than-days 0` keeps only the latest version), and tidies the keyword index unless `--no-keywords` is passed.

### Small-agent researcher facade (`find`, `read`, `outline`, `trace`, `note`)

For small or context-limited LLM agents (such as local Gemma 4 E2B/E4B) that need to navigate `docmem` while modeling in `rsysdsl`, `docmem` provides a compact handle-based facade (see [`MINI_SKILL.md`](MINI_SKILL.md)):

```bash
docmem find --db "$KB" --scope apollo_11_13 "descent propellant"  # zero URI reads; returns short handles H1, H2, ...
docmem outline --db "$KB" H1                                      # zero URI reads; document TOC with handles per section
docmem read --db "$KB" H1 H2                                      # verified read-back of one or more handles + linked footer
docmem trace --db "$KB" H1                                        # zero URI reads; outgoing/incoming links & entities
docmem note --db "$KB" "Cutoff <= 12 ms" --from H1                # pin verified facts + citations in session scratchpad
```

`read` shows the hit's whole section when it fits in `--max-bytes` (default 6000). A longer section is
shown as a window around the matched passage, and `[... section starts earlier ...]` /
`[... section continues ...]` lines say where it was cut, so a hit deep in a long table is never cut off.

### Project scopes (`docmem scope`) and verified fact generation (`docmem next-fact`)

On large multi-project KBs, isolate a modeling task to a named working set first (zero LLM, zero URI reads), then stream verified, `rsysdsl`-aligned modeling facts (`part`, `attribute`, `connection`, `requirement`, `state`) one batch at a time using local Gemma 4 or a corporate LLM server:

```bash
# 1. Define a clean project working set (excludes unrelated missions/builds)
docmem scope --db "$KB" save apollo_11_13 \
  --title "Apollo 11" --title "Apollo 13" --title "Saturn V" \
  --exclude-title "Apollo 12" --exclude-title "Apollo 15"

# 2. Pull verified facts with verbatim quote + numeric value checks (stateful cursor under <db>/.sessions/)
docmem next-fact --db "$KB" --scope apollo_11_13 --batch 3 --llm gemma-gpu

# 3. Export accumulated verified facts for `rsysdsl reconcile`
docmem next-fact --db "$KB" --scope apollo_11_13 --export-kg apollo_kg.json
```

Every emitted fact is checked without a model: the quote must be in a `[status: ok]` source passage, and the values and units of the fact must be in the sentence or table row of that quote (SI scaling included). What fails is rejected, counted by reason (`rejected_reasons`) and logged to `DOCMEM_TRACE`. The check cannot tell whether a value belongs to the named component when one sentence gives values of two.

The cursor is saved after each window of text. Text that cannot be read, or for which the model gives no usable answer, is tried again by later calls and listed as `incomplete`; `done` with an empty `incomplete` means that everything was mined. If the model cannot be reached, the facts found so far are kept. A damaged cursor file stops the command; `--reset` starts over and keeps the old file as `.bak`.

A cursor made by an older version may have gaps: it gave up on a section when the answer was no JSON, and did not say so. Mine such a scope again with `--reset`. The mined facts can be asked with `docmem query --scope <name>` ([docs/MAP.md](docs/MAP.md#symbolic-queries-docmem-query)).

Run the Apollo 11 & 13 scoped modeling benchmark (15 Wikipedia articles including distractor missions Apollo 1/8/10/12/15/17) with:

```bash
python3 tools/apollo_benchmark.py --work-dir /tmp/apollo_bench --build-only
python3 tools/apollo_benchmark.py --work-dir /tmp/apollo_bench --llm gemma-gpu --max-calls 15 --batch 3
```

Run the local Ollama Gemma 4 evaluation harness with:

```bash
.venv/bin/python tools/small_model_eval/run_docmem_eval.py --model gemma4:e2b
```

### Claude Haiku as librarian, outside Claude Code (`docmem librarian`)

```bash
export ANTHROPIC_API_KEY=...   # or sign in with: ant auth login
docmem librarian --db "$KB" --model claude-haiku-5-5 "Which RF links does unit B have, at which frequencies?"
```

A free-running agent with guard rails: the model decides what to look up and when it is done; the code starts it with the
[system map](docs/MAP.md), runs its lookups, keeps the whole conversation, and sends an answer back once if it has a number
that was never read. It found 94-98% of the expected facts for about one cent and one minute per question, against 61-62% for one-shot `docmem ask`
([results, and the rules for your own harness](docs/eval/2026-12-22-haiku-harness/RESULTS.md)). `--effort high` takes about
twice the money and time (97-100%), `--json` returns the lookups and token counts too. Without a `claude-` model it uses `DOCMEM_API_BASE`/`DOCMEM_MODEL` or `DOCMEM_LLM_CMD`.

**For Haiku use the Anthropic API**, and unset `DOCMEM_API_BASE`: when it is set, it wins, also for a `claude-` model. How the harness
works, and how to merge one of your own into it: [docs/HARNESS.md](docs/HARNESS.md).

### A small local model as librarian (`docmem gather`)

```bash
docmem gather --db "$KB" "Which RF links does unit B have, at which frequencies?"
```

Code searches, opens the documents the map names as authorities, compares tables and prints the facts with file and line.
The model only picks numbers from lists, so it cannot change a value. Local Gemma 4 E2B finds about 70% of the expected
facts this way, against about 22% as a free agent ([results](docs/eval/2026-12-22-gather/RESULTS.md)). A stronger model
does better as a free agent: `docmem librarian`, or [`MINI_SKILL.md`](MINI_SKILL.md) in Claude Code. Build the [system map](docs/MAP.md) first: `gather` works without
it, but then has only search. For a llama.cpp server set `DOCMEM_API_BASE=http://127.0.0.1:8001/v1` and `DOCMEM_MODEL`.

### Batteries-included local Gemma 4 E2B default (`docmem models`)

When no external LLM (`DOCMEM_API_BASE` / `--api-base`) is configured, `docmem ask`, `docmem next-fact`, and `docmem improve` automatically default to local **`gemma4:e2b`** (Apache 2.0):

- Reuses an already-running loopback Gemma 4 server (`127.0.0.1:8002`, `8001`, or Ollama `11434`) when present.
- Otherwise runs in-process via `llama-cpp-python` (`uv pip install "docmem[local-llm]"`), auto-downloading the Apache 2.0 `gemma-4-E2B-it-Q4_K_M.gguf` weights on first run (checked against the [egress policy](docs/egress.md) and `DOCMEM_OFFLINE`), preferring GPU (CUDA / Metal) when available and running on CPU otherwise.
- If `DOCMEM_API_BASE` **is** configured and fails, `docmem` fails fast (no silent downgrade); pass `--llm local` to explicitly force local Gemma 4.

```bash
docmem models status   # inspect GPU/CPU detection, loopback server, and cached weights
docmem models pull     # pre-download Apache 2.0 Gemma 4 E2B weights before going offline
```

### Adjustable debug tracing (`DOCMEM_TRACE`)

Trace every `docmem` command, internal search/read-back step, and (at level 3) full redacted stdout/stderr to a private JSONL log (`0600`, zero overhead when off):

```bash
export DOCMEM_TRACE=3                          # 0=off, 1=commands+errors, 2=+internal ops, 3=+full stdout/stderr
export DOCMEM_TRACE_LOG=/tmp/docmem_trace.jsonl # optional (default: <db>/docmem_trace.jsonl)
export DOCMEM_TRACE_STDERR=1                   # optional: mirror compact trace lines to stderr

# Or per command (global flags go before the subcommand):
docmem -vvv --trace-log /tmp/trace.jsonl find --db "$KB" "ITM-5001"
```
