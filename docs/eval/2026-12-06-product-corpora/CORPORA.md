# Product and product-line corpora beyond U-boat and Apollo (2026-12-06)

Goal: find documentation corpora for product / product-line modeling (part hierarchy, parts shared across
variants, numbers with units, requirements) so the modeling loop is not tuned only to Type VII U-boats and
Apollo 11/13. Four sources were surveyed; OreSat and BIRDS were ingested into docmem.

## Survey

| Source | What exists | Format | License | Variants | Fit |
|---|---|---|---|---|---|
| **OreSat** (Portland State Aerospace Society) | oresat.org pages per satellite (OreSat0 1U, OreSat0.5 2U, OreSat1/"OreSat" 2U) with card-by-card lists, versions, frequencies, battery capacity; `oresat-configs` repo: `cards.csv` per mission (which cards fly, processor per card) + per-card YAML object dictionaries with units, base files shared by all missions plus per-mission overlays; ~100 hardware/software repos with READMEs | Google Sites HTML, CSV, YAML, RST, KiCad | repos GPL-3.0; website license not stated | 3 missions sharing one modular card bus | **Best.** Closest analogue to "two boats / two missions": shared parts with version and quantity differences (4 vs 6 solar cards, reaction wheels added in 0.5, STM32 to MCX-N processors in OreSat1). `cards.csv` is ready-made ground truth for variant composition. Weak on explicit requirements. |
| **BIRDS Open Source** (Kyutech) | Jekyll site: 124 markdown pages on the BIRDS bus (OBC, EPS/FAB, RAB, COM, antenna board, backplane board), team guides, PDR/CDR milestone pages, FAQs, glossary, webinars | Markdown + Jekyll front matter/Liquid; schematics elsewhere | Repo LICENSE is the just-the-docs theme's MIT; content license not stated | 1U/2U vs 3U+ bus configurations; BIRDS-1..5 named but not documented per mission | **Good second.** Real prose about a bus hierarchy and interfaces, ~160 numbers with units, process/requirement language in PDR/CDR pages. Variant evidence is thin. A lot of how-to (setting up IDEs) is noise for modeling. |
| **Sapling** (Stanford SSI) | `sapling` README with a 3-mission table (Sempervirens, Giganteum, Magnifica) and changes between them; `sapling-systems`: 8 tiny READMEs (3 KB total), 24 datasheet PDFs, DOCX licensing filings; `sapling-avionics`: KiCad; main docs live in a Notion wiki (saplingsat.org returned HTTP 522) | Markdown stubs, PDF, DOCX, KiCad, Notion | not checked (repo metadata not reachable from this session) | 3 missions | **Weak now.** Good variant story but the prose is in Notion and vendor datasheets; would need PDF ingestion and a Notion export. |
| **UVL models** | 484 feature/decision/OVM models (Linux, BusyBox, automotive, a radio-frequency warner, mobile phone) | UVL text | not stated in repo root; per-model papers cited | Real variability, but no prose | **Not a documentation corpus.** No prose, no units; big models are obfuscated (`N_100002__F_100013`). Useful later as a variability ground-truth format or for a separate "build a feature model" task, not for docmem retrieval. |

## Ingestion results (docmem main + this branch)

Built with `docmem scan` / `scan-structured` and `index --hierarchy --no-enrich`:
- OreSat: 6 oresat.org pages (converted with markitdown 0.x into markdown snapshots) + `oresat-configs` YAML/CSV/RST:
  35 docs, 137 passages, 2 min to index.
- BIRDS: 124 markdown pages, 737 passages, 6.5 min to index.
- `next-fact` with API Haiku 5.5 on an OreSat0.5 scope: all facts verified (`[ok]`); prose gives part/attribute facts
  ("OreSat0.5 is a 2U CubeSat", "510 km sun synchronous LEO"); YAML gives telemetry-dictionary facts with units
  (gyroscope pitch_rate, deg/s, scale 0.001).

### What broke, and fixes on branch `claude/product-corpora-ingestion`
1. **`docmem index` crashed on any markdown with web links** (`NameError: os` in `index.plan_links`, the Polarion
   URL check). Fixed: `import os`. The Wikipedia KBs never hit this path because `scan-mediawiki` links are wiki links.
2. **Same-named files across variants were indistinguishable**: `oresat0/beacon.yaml`, `oresat1/beacon.yaml` were all
   titled `beacon.yaml`; BIRDS had many `index` pages. Titles of code/text files and of title-less markdown are now
   `parent/name`, so `find` shows the variant and `scope --title oresat0_5/` works.
3. **YAML lost its hierarchy**: a passage of `subindexes` was just `[battery.yaml]`. YAML passages now carry the
   enclosing node names (`base/battery.yaml › objects › pack_1 › subindexes`); malformed YAML falls back to text.
4. **Jekyll front matter** became the first passage and title-less pages were named `index`; headings kept
   `[OBC]({{site.url}}/obc/)`. Front matter is now skipped, its `title:` names the page, and heading paths drop
   link/bold markup.
5. **CSV** had no header context. `scan-structured` now reads `.csv` (`csv-rows/1`: one JSON line per row, each cell
   named by its header, byte-verified read-back like XLSX).
6. `scan_file` called without `text=True` (refresh, rebuild) treated `.yaml` as markdown (`#` comments became
   headings); non-markdown suffixes are now always cut as text.

### Not fixed (proposals)
- **No HTML/website scanner.** oresat.org needed an offline markitdown conversion, and every Google Sites heading is
  H1 with navigation boilerplate. Proposal: `docmem scan-web URL...` that snapshots pages to a local cache with a
  `html-markdown/1` extractor and strips nav.
- **RST headings** (underline style) are not detected; RST files are one section.
- **PDF datasheets** (Sapling, any real product) only go through the SharePoint `docx-pdf` path. pymupdf is already a
  dependency, so a local `scan-structured` PDF extractor (page text + tables, page numbers in the path) is a modest add.
- **Variant tagging**: `next-fact` tags every OreSat fact `common`; scope tags come only from excluded titles. A
  product-line KB needs variant tags from the document (`oresat0/`, `oresat0_5/`, "OreSat0.5" in the text).
- **YAML telemetry dominates mining order**: object dictionaries yield many low-value `attribute` facts. Keep config
  YAML as ground truth or mine it only with `--section`.
- **UVL ingestion** is not worth building for retrieval; if wanted, a UVL to markdown renderer (feature tree as
  headings, constraints as passages) would be small.

## Recommendation for the eval set
1. **Add OreSat as the third eval domain** ("model the OreSat card bus and its three missions"): oresat.org satellite
   + subsystem pages and `oresat-configs`. Score part composition per mission against `cards.csv` (card list,
   counts, processor) and units against the YAML. This directly tests shared parts across variants.
2. **Add BIRDS as a fourth, prose-heavy domain** ("model the BIRDS bus boards and interfaces"), using only
   `about/`, `*-members/*-page.md`, hardware and PDR/CDR pages; skip software how-tos.
3. Defer Sapling until PDF + Notion export exist; use UVL only as a later variability-format experiment.

Rebuild commands (snapshot pages first; the site is not a wiki):
```bash
markitdown page.html > corp/oresat/web/page.md            # for each oresat.org page
git clone --depth 1 https://github.com/oresat/oresat-configs   # copy oresat_configs/ and docs/, drop *.py
docmem scan corp/oresat --ext .yaml,.rst > oresat.jsonl
docmem scan-structured corp/oresat/oresat_configs/*/cards.csv > oresat_csv.jsonl
docmem index --db kb/oresat --hierarchy --no-enrich < oresat.jsonl
docmem index --db kb/oresat --hierarchy --no-enrich < oresat_csv.jsonl
docmem scope --db kb/oresat save oresat0_5 --title OreSat0.5 --title oresat0_5/ --title base/ --title "CubeSat Subsystems"
```
