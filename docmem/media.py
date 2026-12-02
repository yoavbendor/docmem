"""Resolve a published Visio file page to its original file and rendered preview."""

import argparse
import json
import re
from urllib.parse import parse_qs, quote, urlsplit

from . import mediawiki


def resolve(site, title):
    if not title.startswith('File:'):
        raise ValueError('expected a MediaWiki File: title')
    pages = site.latest([title])
    if len(pages) != 1:
        raise ValueError(f'file page not found: {title}')
    page = pages[0]
    match = re.search(r'\[\[(File:[^|\]]+\.png)\|', page['wikitext'], re.I)
    if not match:
        raise ValueError('file page has no published PNG preview')
    preview = match.group(1)
    data = site.call({'action': 'query', 'prop': 'imageinfo', 'titles': page['title'] + '|' + preview,
                      'iiprop': 'url|size|mime'})
    info = {p['title']: p['imageinfo'][0] for p in data.get('query', {}).get('pages', [])
            if p.get('imageinfo')}
    if page['title'] not in info or preview not in info:
        raise ValueError('bridge did not provide both original and preview media')
    page_match = re.search(r' - page (\d+)\.png$', preview, re.I)
    return {'title': page['title'], 'revision_uri': site.revision_uri(page['revid']),
            'page_url': site.info()['server'] + '/w/index.php?title=' + quote(page['title'], safe=''),
            'original': info[page['title']], 'preview': info[preview],
            'preview_title': preview, 'preview_page': int(page_match.group(1)) if page_match else None,
            'note': 'The original and preview links refer to the current publication; verify revision before use.'}


def main(argv=None):
    ap = argparse.ArgumentParser(prog='docmem media', description=__doc__)
    ap.add_argument('title', help='File: title or local bridge file-page URL')
    ap.add_argument('--api', default='http://127.0.0.1:8000/w/api.php')
    a = ap.parse_args(argv)
    title = a.title
    if title.startswith(('http://', 'https://')):
        u = urlsplit(title)
        titles = parse_qs(u.query).get('title', [])
        if u.path != '/w/index.php' or len(titles) != 1:
            ap.error('expected a bridge file-page URL containing one title')
        title = titles[0]
    print(json.dumps(resolve(mediawiki.Site(a.api), title), ensure_ascii=False, indent=2))
