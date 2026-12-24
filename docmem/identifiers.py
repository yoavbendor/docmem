"""Exact mentions of observed product, system, part and cable identifiers."""

from collections.abc import Iterable
from functools import lru_cache
import re

# Default controlled-part and engineering prefixes. New KBs write this list into docmem.json under
# "id_prefixes" so users can add or remove prefixes per project. A mention alone does not establish
# a BOM relationship or identify which number names the whole system.
DEFAULT_PREFIXES = (
    'ITM', 'CAB', 'CAM', 'AS', 'IT', 'SY', 'BH',
    'REQ', 'ICD', 'ECU', 'PCB', 'PN', 'BOM',
)


def compile_pattern(prefixes: Iterable[str] | None = None) -> re.Pattern[str]:
    return _pattern(None if prefixes is None else tuple(prefixes))


@lru_cache(maxsize=16)
def _pattern(prefixes: tuple[str, ...] | None) -> re.Pattern[str]:
    clean = [str(p).strip() for p in (DEFAULT_PREFIXES if prefixes is None else prefixes) if str(p).strip()]
    if not clean:
        return re.compile(r'(?!x)x')  # matches nothing when user clears id_prefixes
    ordered = sorted(set(clean), key=len, reverse=True)
    body = '|'.join(re.escape(p) for p in ordered)
    return re.compile(rf'(?<![A-Za-z0-9])(?:{body})[ \t\-]*[0-9]+(?![A-Za-z0-9])')


IDENTIFIER = compile_pattern(DEFAULT_PREFIXES)


def _active_prefixes(prefixes: Iterable[str] | None) -> Iterable[str]:
    if prefixes is not None:
        return prefixes
    from . import store

    return store.id_prefixes()


def mentions(text: str, prefixes: Iterable[str] | None = None) -> list[dict]:
    pat = compile_pattern(_active_prefixes(prefixes))
    result = []
    at = seen = 0  # bytes and characters up to the last match
    for match in pat.finditer(text):
        anchor = match.group()
        at += len(text[seen:match.start()].encode('utf-8'))
        seen = match.start()
        result.append({'offset': at, 'length': len(anchor.encode('utf-8')),
                       'anchor': anchor, 'target': re.sub(r'[ \t\-]+', '', anchor),
                       'kind': 'id', 'fragment': ''})
    return result


async def references(graph, identifier: str) -> list[dict]:
    """Return indexed passages that mention an exact identifier."""
    from . import store

    rows = mentions(identifier)
    if len(rows) != 1 or rows[0]['anchor'] != identifier:
        raise ValueError('expected one complete, supported identifier')
    target = store.target('id', rows[0]['target'])
    edges = graph.edges(rels=['links_to'], dst=[str(target.id)])
    nodes = {n['id']: store.node_props(n) for n in await graph.get_nodes([e[0] for e in edges])}
    return [{'uri': nodes[src]['name'], 'path': nodes[src].get('path') or nodes[src].get('title', ''),
             'line': nodes[src].get('line'),
             'anchor': props.get('anchor', '')} for src, _, _, props in edges if src in nodes]


async def backfill(graph, records: list[dict]) -> int:
    """Add mentions for one already indexed, unchanged document without re-embedding."""
    from . import store

    doc = records[0]
    links = [r for r in records if r['type'] == 'link' and r['kind'] == 'id']
    with graph.writing():
        files = await store.nodes_of(graph, 'DocFile', [doc['uri']])
        if len(files) != 1 or files[0].get('sha256') != doc['sha256']:
            raise ValueError('indexed document is missing or changed; scan and index it first')
        passages = await store.nodes_of(graph, 'DocPassage', [doc['uri']])
        indexed = {(p['offset'], p['length'], p['sha256']): p['id'] for p in passages}
        scanned = [r for r in records if r['type'] == 'passage']
        if any((p['offset'], p['length'], p['sha256']) not in indexed for p in scanned):
            raise ValueError('indexed passages differ from the scan; index the document first')
        targets, edges = {}, []
        for link in links:
            target = store.target('id', link['target'])
            targets[str(target.id)] = target
            passage = next((p for p in scanned if p['offset'] <= link['offset'] < p['offset'] + p['length']), None)
            src = indexed[(passage['offset'], passage['length'], passage['sha256'])] if passage else files[0]['id']
            edges.append((src, str(target.id), 'links_to',
                          {'anchor': link['anchor'], 'edge_text': f"{link['anchor']} -> {link['target']}"}))
        if targets:
            await graph.add_data_points(list(targets.values()), graph_only=True, custom_edges=edges)
    return len(edges)


def main(argv=None):
    import argparse
    import asyncio
    import json
    from pathlib import Path
    from . import store

    parser = argparse.ArgumentParser(prog='docmem identifiers', description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('identifier')
    args = parser.parse_args(argv)
    store.configure(args.db)
    print(json.dumps(asyncio.run(references(store.kb_(), args.identifier)), ensure_ascii=False, indent=2))
