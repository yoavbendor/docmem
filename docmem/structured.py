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
CSV = 'csv-rows/1'
HINTS = ('vendor', 'sensor', 'model', 'semantic', 'name', 'switch', 'port', 'link',
         'format', 'destination', 'socket', 'ip', 'vlan', 'source', 'location', 'id', 'type',
         'pbc', 'vid', 'ethernet', 'can', 'avkit')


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
                 - 1.5 * sum(bool(re.fullmatch(r'[\d.\s,]+', t)) for t in texts))
        if score > best_score:
            best, best_score = i, score
    return best


def _markdown_cell(value, formula=None, hyperlink=None):
    text = '' if value is None else str(value)
    if formula:
        text += ('<br>' if text else '') + 'Formula: ' + str(formula)
    if hyperlink:
        text += ('<br>' if text else '') + 'Link: ' + str(hyperlink)
    return text.replace('|', r'\|').replace('\r\n', '<br>').replace('\n', '<br>').replace('\r', '<br>')


def _excel_sheet_markdown(name, rows, start_row=1, start_col=1, formulas=None, hyperlinks=None,
                          visibility=None, min_width=0):
    from openpyxl.utils import get_column_letter

    formulas = formulas or []
    hyperlinks = hyperlinks or []
    width = max(
        [min_width]
        + [len(row) for row in rows]
        + [len(row) for row in formulas]
        + [len(row) for row in hyperlinks]
    )
    hdr = header_index(rows)
    names = rows[hdr] if hdr is not None else ()
    parts = ['## Worksheet ' + name.replace('\n', ' ') + '\n']
    if visibility is not None:
        parts.append('Worksheet visibility: ' + str(visibility) + '\n')
    if hdr is not None:
        parts.append(f'Inferred header row: {start_row + hdr} (verify against the workbook).\n')

    columns = ['Row']
    for i in range(width):
        header = names[i] if i < len(names) else None
        letter = get_column_letter(start_col + i)
        columns.append(f'{letter} — {header}' if header is not None and str(header).strip() else letter)
    parts.append('| ' + ' | '.join(_markdown_cell(value) for value in columns) + ' |\n')
    parts.append('| ' + ' | '.join(['---'] * len(columns)) + ' |\n')

    for i, row in enumerate(rows):
        if i == hdr:  # the header is the table's header line, not a body row
            continue
        formula_row = formulas[i] if i < len(formulas) else []
        hyperlink_row = hyperlinks[i] if i < len(hyperlinks) else []
        rendered = [str(start_row + i)]
        populated = False
        for j in range(width):
            value = row[j] if j < len(row) else None
            formula = formula_row[j] if j < len(formula_row) else None
            hyperlink = hyperlink_row[j] if j < len(hyperlink_row) else None
            if value is not None or formula or hyperlink:
                populated = True
            rendered.append(_markdown_cell(value, formula, hyperlink))
        if populated:
            parts.append('| ' + ' | '.join(rendered) + ' |\n')
    return ''.join(parts)


def excel_markdown(raw):
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(raw), data_only=False)
    parts = []
    try:
        for sheet in book.worksheets:
            source_rows = list(sheet.iter_rows())
            rows = [[None if cell.data_type == 'f' else cell.value for cell in row]
                    for row in source_rows]
            formulas = [[cell.value if cell.data_type == 'f' else None for cell in row]
                        for row in source_rows]
            hyperlinks = [[(cell.hyperlink.target or cell.hyperlink.location or '') if cell.hyperlink else None
                           for cell in row] for row in source_rows]
            parts.append(_excel_sheet_markdown(sheet.title, rows, formulas=formulas, hyperlinks=hyperlinks))
    finally:
        book.close()
    return '\n'.join(parts)


def bridge_excel_markdown(raw):
    from openpyxl.utils.cell import range_boundaries

    parts = []
    for sheet in json.loads(raw)['sheets']:
        rows = sheet.get('values', [])
        formulas = [
            [value if isinstance(value, str) and value.startswith('=') else None for value in row]
            for row in sheet.get('formulas', [])
        ]
        address = sheet.get('address', '').rsplit('!', 1)[-1].replace('$', '')
        try:
            start_col, start_row, end_col, _ = range_boundaries(address)
        except (TypeError, ValueError):
            raise ValueError('SharePoint did not provide a valid worksheet range') from None
        parts.append(_excel_sheet_markdown(
            sheet['name'], rows, start_row=start_row, start_col=start_col, formulas=formulas,
            visibility=sheet.get('visibility'), min_width=end_col - start_col + 1,
        ))
    return '\n'.join(parts)


def csv_markdown(raw, label=None):
    """One JSON line per CSV row, each cell named by the first row's header (a CSV has no other header). The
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
        if cells:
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
    if extractor == CSV:
        return csv_markdown(raw, label)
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
    label = scan.file_label(store.uri_path(uri), store.uri_path(uri).name) if extractor == CSV else None
    return render(raw, extractor, label).encode('utf-8'), 'ok'


def records(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    extractor = extractor_for(path)
    md = render(raw, extractor, scan.file_label(path, path.name) if extractor == CSV else None)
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
