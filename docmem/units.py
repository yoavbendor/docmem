"""Read ordered, source-verified document units for agents."""

import argparse
import asyncio
import hashlib
import json
import re
from pathlib import Path

from . import ask, docx_pdf, sources, store


def vision_ranges(raw):
    """Locate generated vision blocks within page-aligned PDF/DOCX or Confluence extraction markdown."""
    text = raw.decode('utf-8')
    marks = list(re.finditer(r'^## [^\n]+$|^### Visual content — .*\(vision\)\s*$', text, re.MULTILINE))
    spans = []
    for i, match in enumerate(marks):
        if not match.group().startswith('### Visual content'):
            continue
        end = next((m.start() for m in marks[i + 1:] if m.group().startswith('## ')), len(text))
        spans.append((len(text[:match.start()].encode('utf-8')), len(text[:end].encode('utf-8'))))
    return spans


def split_units(hit, generated_ranges=()):
    if hit['status'] != 'ok':
        return [{'kind': 'unavailable', 'status': hit['status'], 'path': hit['path'],
                 'offset': hit['offset'], 'length': hit['length'],
                 **({'error': hit['error']} if hit.get('error') else {})}]
    text = hit['text']
    units = []
    for match in re.finditer(r'\S(?:.*?\S)?(?=\n\s*\n|\s*\Z)', text, re.DOTALL):
        block = match.group()
        offset = hit['offset'] + len(text[:match.start()].encode('utf-8'))
        raw = block.encode('utf-8')
        digest = hashlib.sha256(raw).hexdigest()
        generated = any(start <= offset < end for start, end in generated_ranges) or 'AI-generated description' in hit['path']
        kind = 'figure_description' if generated else 'paragraph'
        try:
            value = json.loads(block)
        except (json.JSONDecodeError, ValueError):
            value = None
        if isinstance(value, dict) and {'worksheet', 'row', 'cells'} <= value.keys():
            kind = 'table_row'
        elif isinstance(value, dict) and {'path', 'attributes'} <= value.keys():
            kind = 'xml_element'
        elif not generated and re.search(r'^\|?\s*:?-{3,}', block, re.MULTILINE):
            kind = 'table'
        elif re.search(r'!\[[^\]]*\]\(|!\[\[', block):
            kind = 'image' if not generated else 'figure_description'
        unit = {'kind': kind, 'status': 'ok', 'path': hit['path'], 'offset': offset,
                'length': len(raw), 'sha256': digest, 'text': block,
                'origin': 'generated_vision' if generated else 'source_extraction'}
        if hit.get('id'):
            unit['passage_id'] = hit['id']
        if kind in ('table_row', 'xml_element'):
            unit['data'] = value
        unit['unit_id'] = store.key('unit', hit['uri'], offset, digest, kind)
        units.append(unit)
    return units


async def document_units(graph, uri):
    files = await store.nodes_of(graph, 'DocFile', [uri])
    if len(files) != 1:
        raise ValueError(f'indexed document not found: {uri}')
    nodes = await store.nodes_of(graph, 'DocPassage', [uri])
    hits = [{**n, 'uri': n['name']} for n in sorted(nodes, key=lambda n: n['offset'])]
    ranges = ()
    if uri.startswith('docmem-docx://'):
        try:
            raw, status = docx_pdf.read_markdown(uri, files[0].get('sha256'))
            if status == 'ok':
                ranges = vision_ranges(raw)
        except (sources.SourceUnavailable, OSError):
            pass  # The same failure will be reported with the affected passage.
    read = ask.read_hits(hits, 'passage', 0)
    return {'title': files[0]['title'], 'uri': uri,
            'units': [unit for hit in read for unit in split_units(hit, ranges)]}


def select_sheet(items, name):
    """Select one explicitly named worksheet; never infer variant membership."""
    heading = 'Worksheet ' + name
    return [item for item in items if item.get('data', {}).get('worksheet') == name
            or heading in item.get('path', '').split(' › ')]


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem units', description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--uri', required=True, help='indexed document revision URI')
    parser.add_argument('--sheet', help='select one worksheet by its exact source name')
    parser.add_argument('--after', help='resume after this unit ID; error if no longer present')
    args = parser.parse_args(argv)
    store.configure(args.db)
    sources.enable_disk_cache(args.db)
    sources.begin_query()
    result = asyncio.run(document_units(store.kb_(), args.uri))
    if args.sheet is not None:
        result['units'] = select_sheet(result['units'], args.sheet)
        if not result['units']:
            parser.error('worksheet not found in the current verified document')
    if args.after:
        index = next((i for i, unit in enumerate(result['units']) if unit.get('unit_id') == args.after), None)
        if index is None:
            parser.error('unit ID is not present in the current verified source')
        result['units'] = result['units'][index + 1:]
    print(json.dumps(result, ensure_ascii=False, indent=2))
