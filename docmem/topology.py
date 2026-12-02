"""Expose structured native topology and geometry for an indexed Visio publication."""

import argparse
import asyncio
import hashlib
import json
import tempfile
from dataclasses import asdict
from pathlib import Path

from . import media, mediawiki, sources, store
from .vsdx_extract import extract_vsdx, page_overlay_geometry


def extract_topology(data):
    with tempfile.TemporaryDirectory(prefix='docmem-visio-topology-') as temp:
        path = Path(temp) / 'drawing.vsdx'
        path.write_bytes(data)
        doc = extract_vsdx(path)
        return {'diagram': doc.to_dict(), 'geometry': [
            asdict(page_overlay_geometry(path, page_num=page.page_num)) for page in doc.pages]}


async def topology(graph, uri, site):
    files = await store.nodes_of(graph, 'DocFile', [uri])
    if len(files) != 1:
        raise ValueError('indexed Visio revision not found')
    title = files[0]['title']
    if not title.startswith('File:') or not title.lower().endswith('.vsdx'):
        raise ValueError('document is not a published Visio file')
    info = media.resolve(site, title)
    if info['revision_uri'] != uri:
        raise sources.SourceUnavailable('published Visio text revision differs from the indexed revision')
    data = sources.fetch(info['original']['url'])
    if data is None:
        raise sources.SourceUnavailable('published original Visio file is missing')
    digest = hashlib.sha256(data).hexdigest()
    key = 'visio-topology:' + uri
    cached = sources._disk_cache.get(key, digest) if sources._disk_cache else None
    payload = json.loads(cached) if cached is not None else extract_topology(data)
    after = media.resolve(site, title)
    if after['revision_uri'] != uri or after['original']['url'] != info['original']['url']:
        raise sources.SourceUnavailable('Visio publication changed during extraction')
    if sources._disk_cache and cached is None:
        encoded = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        if not sources._disk_cache.put(key, digest, encoded):
            raise sources.SourceUnavailable('Visio topology does not fit in the source cache')
    payload['diagram']['source'] = uri
    return {'title': title, 'revision_uri': uri, 'original_uri': info['original']['url'],
            'original_sha256': digest, 'preview_uri': info['preview']['url'],
            'preview_title': info.get('preview_title'), 'preview_page': info.get('preview_page'),
            'note': 'The text revision was checked. The original hash was computed locally, not compared with a publication digest. Preview covers only the published page. Verify inferred edges and text bindings against the drawing.',
            **payload}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem topology', description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--uri', required=True, help='indexed Visio File: revision URI')
    parser.add_argument('--api', default='http://127.0.0.1:8000/w/api.php')
    args = parser.parse_args(argv)
    store.configure(args.db)
    sources.enable_disk_cache(args.db)
    sources.begin_query()
    print(json.dumps(asyncio.run(topology(store.kb_(), args.uri, mediawiki.Site(args.api))),
                     ensure_ascii=False, indent=2))
