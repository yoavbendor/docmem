"""Deterministic, source-verifiable Excel rows and ARXML elements."""

import argparse
import asyncio
import csv
import hashlib
import io
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from . import PROTOCOL, identifiers, scan, store
from .links import markdown_links

EXCEL = 'excel-rows/1'
ARXML = 'arxml-elements/1'
BRIDGE_EXCEL = 'excel-bridge-rows/1'
CSV = 'csv-rows/2'
CSV_JSON = 'csv-rows/1'  # the older, verbose form; still read for KBs indexed with it
HINTS = ('vendor', 'sensor', 'model', 'semantic', 'name', 'switch', 'port', 'link',
         'format', 'destination', 'socket', 'ip', 'vlan', 'source', 'location', 'id', 'type',
         'pbc', 'vid', 'ethernet', 'can', 'avkit')


# a value with a unit ("500 kbps", "24 V", "4-20 mA"): a data cell, rarely a column name
QUANTITY_CELL = re.compile(r'[-+]?\d[\d.,]*(?:\s*[-–]\s*\d[\d.,]*)?\s*[A-Za-zµΩ°%/][\w/°%µΩ²³^.]{0,7}')


def header_index(rows):
    """Header scoring over all rows; return a candidate, never discard data."""
    best, best_score = None, float('-inf')
    for i, row in enumerate(rows):
        texts = [str(v).strip() for v in row if v is not None and str(v).strip()]
        if len(texts) < 2:
            continue
        blob = ' '.join(texts).lower()
        score = (2 * len(texts) + 4 * sum(h in blob for h in HINTS)
                 - 3 * sum(len(t) > 45 for t in texts)
                 - 5 * sum(bool(re.search(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.', t)) for t in texts)
                 - 1.5 * sum(bool(re.fullmatch(r'[\d.\s,]+', t)) for t in texts)
                 - 2 * sum(bool(QUANTITY_CELL.fullmatch(t)) for t in texts))
        if score > best_score:
            best, best_score = i, score
    return best


def excel_markdown(raw):
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    book = load_workbook(io.BytesIO(raw), data_only=False)
    parts = []
    try:
        for sheet in book.worksheets:
            source_rows = list(sheet.iter_rows())
            rows = [[cell.value for cell in row] for row in source_rows]
            hdr = header_index(rows)
            names = rows[hdr] if hdr is not None else ()
            parts.append('## Worksheet ' + sheet.title.replace('\n', ' ') + '\n')
            if hdr is not None:
                parts.append(f'Inferred header row: {hdr + 1} (verify against the workbook).\n')
            for number, row in enumerate(rows, 1):
                cells = []
                for i, value in enumerate(row):
                    link = source_rows[number - 1][i].hyperlink
                    if value is None and not link:
                        continue
                    cell = {'column': get_column_letter(i + 1), 'value': '' if value is None else str(value)}
                    if link:
                        cell['hyperlink'] = link.target or link.location or ''
                    if i < len(names) and names[i] is not None:
                        cell['inferred_header'] = str(names[i])
                    cells.append(cell)
                if cells:
                    parts.append(json.dumps({'worksheet': sheet.title, 'row': number, 'cells': cells},
                                            ensure_ascii=False) + '\n')
    finally:
        book.close()
    return '\n'.join(parts)


def bridge_excel_markdown(raw):
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.cell import range_boundaries

    parts = []
    for sheet in json.loads(raw)['sheets']:
        rows = sheet.get('values', [])
        formulas = sheet.get('formulas', [])
        address = sheet.get('address', '').rsplit('!', 1)[-1].replace('$', '')
        try:
            start_col, start_row, _, _ = range_boundaries(address)
        except (TypeError, ValueError):
            raise ValueError('SharePoint did not provide a valid worksheet range') from None
        hdr = header_index(rows)
        names = rows[hdr] if hdr is not None else ()
        parts.append('## Worksheet ' + sheet['name'].replace('\n', ' ') + '\n')
        parts.append('Worksheet visibility: ' + str(sheet.get('visibility')) + '\n')
        if hdr is not None:
            parts.append(f'Inferred header row: {start_row + hdr} (verify against the workbook).\n')
        for i, row in enumerate(rows):
            cells = []
            formula_row = formulas[i] if i < len(formulas) else []
            for j, value in enumerate(row):
                formula = formula_row[j] if j < len(formula_row) else None
                if value is None and not (isinstance(formula, str) and formula.startswith('=')):
                    continue
                cell = {'column': get_column_letter(start_col + j), 'value': '' if value is None else str(value)}
                if isinstance(formula, str) and formula.startswith('='):
                    cell['formula'] = formula
                if j < len(names) and names[j] is not None:
                    cell['inferred_header'] = str(names[j])
                cells.append(cell)
            if cells:
                parts.append(json.dumps({'worksheet': sheet['name'], 'row': start_row + i, 'cells': cells},
                                        ensure_ascii=False) + '\n')
    return '\n'.join(parts)


def csv_markdown(raw, label=None, as_json=False):
    """One line per CSV row, each cell named by the first row's header (a CSV has no other header):
    ``Row 3: name=pump_1; rating=24 V``. ``as_json`` gives csv-rows/1, one JSON object per row, which
    is about ten times as long as the row it holds. The
    heading names the file (``Rows of variant_a/parts.csv``): same-named CSVs of sibling variants must not share a
    section path."""
    text = raw.decode('utf-8-sig', 'replace')
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=',;\t|')
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    names = rows[0] if rows else []
    parts = [f'## Rows of {label}\n' if label else '## Rows\n', 'Header row: 1.\n']
    for number, row in enumerate(rows[1:], 2):
        cells = []
        for i, value in enumerate(row):
            if not value.strip():
                continue
            cell = {'column': i + 1, 'value': value}
            if i < len(names) and names[i].strip():
                cell['header'] = names[i]
            cells.append(cell)
        if cells and not as_json:
            parts.append(f'Row {number}: ' + '; '.join(
                f"{' '.join(c.get('header', 'column ' + str(c['column'])).split())}={' '.join(c['value'].split())}"
                for c in cells) + '\n')
        elif cells:
            parts.append(json.dumps({'row': number, 'cells': cells}, ensure_ascii=False) + '\n')
    return '\n'.join(parts)


def arxml_markdown(raw):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(raw, parser=parser)
    parts = ['## ARXML elements\n']
    def visit(element, path, occurrence=1, names=()):
        tag = element.tag if isinstance(element.tag, str) else ('#comment' if element.tag is ET.Comment else '#processing-instruction')
        current = path + '/' + tag + '[' + str(occurrence) + ']'
        item = {'path': current, 'attributes': dict(element.attrib)}
        short_name = next((c.text.strip() for c in element if isinstance(c.tag, str)
                           and c.tag.rsplit('}', 1)[-1] == 'SHORT-NAME' and c.text and c.text.strip()), None)
        named_context = names + ((short_name,) if short_name else ())
        if named_context:
            item['named_context'] = named_context
        if element.text and element.text.strip():
            item['text'] = element.text
        if element.tail and element.tail.strip():
            item['tail'] = element.tail
        parts.append(json.dumps(item, ensure_ascii=False) + '\n')
        counts = {}
        for child in element:
            key = str(child.tag)
            counts[key] = counts.get(key, 0) + 1
            visit(child, current, counts[key], named_context)
    visit(root, '')
    return '\n'.join(parts)


def render(raw, extractor, label=None):
    if extractor == EXCEL:
        return excel_markdown(raw)
    if extractor == BRIDGE_EXCEL:
        return bridge_excel_markdown(raw)
    if extractor == ARXML:
        return arxml_markdown(raw)
    if extractor in (CSV, CSV_JSON):
        return csv_markdown(raw, label, as_json=extractor == CSV_JSON)
    raise ValueError('unknown structured extractor')


def extractor_for(path):
    suffix = Path(path).suffix.lower()
    if suffix in ('.xlsx', '.xlsm'):
        return EXCEL
    if suffix == '.arxml':
        return ARXML
    if suffix == '.csv':
        return CSV
    raise ValueError(f'unsupported structured document: {path}')


@lru_cache(maxsize=None)
def read_local(uri, doc_sha256, extractor):
    try:
        raw = store.uri_path(uri).read_bytes()
    except FileNotFoundError:
        return None, 'missing'
    if doc_sha256 and hashlib.sha256(raw).hexdigest() != doc_sha256:
        return None, 'changed'
    label = scan.file_label(store.uri_path(uri), store.uri_path(uri).name) if extractor in (CSV, CSV_JSON) else None
    return render(raw, extractor, label).encode('utf-8'), 'ok'


def records(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    extractor = extractor_for(path)
    md = render(raw, extractor, scan.file_label(path, path.name) if extractor in (CSV, CSV_JSON) else None)
    b = md.encode('utf-8')
    doc = {'uri': path.as_uri(), 'title': scan.file_label(path, path.name), 'sha256': hashlib.sha256(raw).hexdigest(),
           'size': len(raw), 'mtime': path.stat().st_mtime, 'format': path.suffix.lower(),
           'extractor': extractor}
    links = markdown_links(b, doc['uri']) + identifiers.mentions(md)
    return list(scan.scan_bytes(b, doc, doc['title'], 180, 320, links=links))


@lru_cache(maxsize=None)
def read_bridge(uri, doc_sha256, extractor):
    from . import sources
    from .docx_pdf import uri_parts

    index, oldid, expected = uri_parts(uri.replace('docmem-structured://', 'docmem-docx://', 1))
    current = sources._bridge_version(index, oldid)
    if current is None:
        raise sources.SourceUnavailable('SharePoint revision metadata is unavailable')
    if any(current[k] != value for k, value in expected.items()):
        return None, 'changed'
    if sources._disk_cache is None:
        raise sources.SourceUnavailable('structured SharePoint reads require the source cache')
    key = 'structured:' + uri
    raw = sources._disk_cache.get(key, expected['version'])
    if raw is None:
        u = urllib.parse.urlsplit(index)
        url = urllib.parse.urlunsplit((u.scheme, u.netloc, '/docmem/structured',
                                       urllib.parse.urlencode({'oldid': oldid}), ''))
        raw = sources.fetch(url)
        if raw is None:
            return None, 'missing'
        if sources._bridge_version(index, oldid) != current:
            raise sources.SourceUnavailable('SharePoint file changed while being read')
        if not sources._disk_cache.put(key, expected['version'], raw):
            raise sources.SourceUnavailable('structured source does not fit in the cache')
    if doc_sha256 and hashlib.sha256(raw).hexdigest() != doc_sha256:
        return None, 'changed'
    return render(raw, extractor).encode('utf-8'), 'ok'


def bridge_records(index, revid, title, source_sha256=None, refresh=False):
    from . import sources
    from .docx_pdf import derived_uri
    from .documents import filename_from_source

    upstream = sources._bridge_version(index, revid)
    if upstream is None:
        raise sources.SourceUnavailable('SharePoint source has no reliable revision')
    filename = (upstream.get('name') or filename_from_source(title)).lower()
    extractor = BRIDGE_EXCEL if filename.endswith('.xlsx') else ARXML if filename.endswith('.arxml') else None
    if extractor is None:
        raise ValueError('SharePoint structured extraction requires an XLSX or ARXML source')
    if source_sha256:
        sources._mediawiki_markdown.cache_clear()
        _, status = sources._mediawiki_markdown(index, revid, title, source_sha256, 'wikiplain/2')
        if status != 'ok' or sources._bridge_version(index, revid) != upstream:
            raise sources.SourceUnavailable('indexed SharePoint source changed; revisit it first')
    generation = None
    if refresh:
        u = urllib.parse.urlsplit(index)
        url = urllib.parse.urlunsplit((u.scheme, u.netloc, '/docmem/structured',
                                       urllib.parse.urlencode({'oldid': revid}), ''))
        raw = sources.fetch(url)
        if raw is None:
            raise sources.SourceUnavailable('structured SharePoint source is missing')
        if sources._bridge_version(index, revid) != upstream:
            raise sources.SourceUnavailable('SharePoint file changed while being read')
        generation = hashlib.sha256(raw).hexdigest()
    uri = derived_uri(index, revid, upstream, generation).replace('docmem-docx://', 'docmem-structured://', 1)
    if refresh and sources._disk_cache.get('structured:' + uri, upstream['version']) is None:
        if not sources._disk_cache.put('structured:' + uri, upstream['version'], raw):
            raise sources.SourceUnavailable('structured source does not fit in the cache')
    md, status = read_bridge(uri, None, extractor)
    if status != 'ok':
        raise sources.SourceUnavailable(f'SharePoint structured source is {status}')
    raw = sources._disk_cache.get('structured:' + uri, upstream['version'])
    if raw is None:
        raise sources.SourceUnavailable('structured source disappeared from cache')
    doc = {'uri': uri, 'title': title + ' (structured)', 'sha256': hashlib.sha256(raw).hexdigest(),
           'size': len(raw), 'mtime': 0, 'format': 'structured', 'extractor': extractor,
           'url': sources._sharepoint_identity(title)}
    links = markdown_links(md, uri) + identifiers.mentions(md.decode('utf-8'))
    return list(scan.scan_bytes(md, doc, title, 180, 320, links=links))


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem scan-structured', description=__doc__)
    parser.add_argument('paths', nargs='*', type=Path, help='local .xlsx, .xlsm, .csv or .arxml files')
    parser.add_argument('--bridge-revision', help='indexed SharePoint revision URI')
    parser.add_argument('--db', type=Path, help='index containing the SharePoint revision and its cache')
    args = parser.parse_args(argv)
    if bool(args.paths) == bool(args.bridge_revision) or bool(args.bridge_revision) != bool(args.db):
        parser.error('provide local paths, or --bridge-revision with --db')
    if args.bridge_revision:
        from . import sources
        from .mediawiki import INDEX_URI

        store.configure(args.db)
        sources.enable_disk_cache(args.db)
        rows = asyncio.run(store.nodes_of(store.kb_(), 'DocFile', [args.bridge_revision]))
        match = INDEX_URI.match(args.bridge_revision)
        if len(rows) != 1 or match is None:
            parser.error('indexed bridge revision not found')
        recs = bridge_records(match.group('index'), int(match.group('revid')), rows[0]['title'], rows[0]['sha256'])
        all_records = [recs]
    else:
        all_records = (records(path) for path in args.paths)
    print(json.dumps({'type': 'scan_start', 'protocol': PROTOCOL}))
    uris = []
    for recs in all_records:
        for rec in recs:
            print(json.dumps(rec, ensure_ascii=False))
        uris.append(recs[0]['uri'])
    print(json.dumps({'type': 'scan_end', 'roots': [], 'uris': uris}))


if __name__ == '__main__':
    main()
