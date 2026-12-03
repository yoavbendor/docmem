"""Plan and resume a source refresh selected by indexed system or topic terms."""

import argparse
import asyncio
import json
import sqlite3
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

from . import rebuild, store
from .keywords import KeywordIndex


async def select(graph, keyword_index, topics, follow_links=False, explicit_uris=(), use_ontology=True):
    """Select all indexed keyword, title, topic, and (if loaded) SKOS ontology matches, optionally following recorded links."""
    nodes, edges = await graph.get_graph_data()
    data = {str(i): store.node_props({'id': i, **props}) for i, props in nodes}
    terms = [x.casefold() for x in topics]
    matched = {n['id'] for n in data.values() if n.get('type') == 'DocFile'
               and any(t in n.get('title', '').casefold() for t in terms)}
    matched.update(n['id'] for n in data.values() if n.get('type') == 'DocFile'
                   and rebuild.original_uri(n.get('name', '')) in explicit_uris)
    topic_ids = {n['id'] for n in data.values() if n.get('type') == 'DocTopic'
                 and any(t in n.get('name', '').casefold() for t in terms)}
    matched.update(src for src, dst, rel, _ in edges if rel == 'topics' and dst in topic_ids)
    if use_ontology and terms:
        from . import ontology

        concept_roots = [
            n['id'] for n in data.values()
            if n.get('type') == 'DocConcept'
            and ontology._is_skos_concept(n)
            and any(t in n.get('name', '').casefold() for t in terms)
        ]
        if concept_roots:
            concept_ids = ontology.narrower_descendants(graph, concept_roots)
            sec_to_doc = {str(src): str(dst) for src, dst, rel, _ in edges if rel == 'doc'}
            for src, dst, rel, _ in edges:
                if rel == ontology.ABOUT and str(dst) in concept_ids:
                    src_id = str(src)
                    if src_id in sec_to_doc:
                        matched.add(sec_to_doc[src_id])
                    elif data.get(src_id, {}).get('type') == 'DocFile':
                        matched.add(src_id)
    passage_ids = {pid for term in topics for pid, _ in keyword_index.search(term, k=None)}
    uris = {data[pid].get('name') for pid in passage_ids if pid in data}
    matched.update(n['id'] for n in data.values() if n.get('type') == 'DocFile' and n.get('name') in uris)
    if follow_links:
        section_file = {src: dst for src, dst, rel, _ in edges if rel == 'doc'}
        passage_file = {src: section_file[dst] for src, dst, rel, _ in edges
                        if rel == 'section' and dst in section_file}
        target_files = {}
        for src, dst, rel, _ in edges:
            if rel == 'is_target':
                target_files.setdefault(dst, set()).add(src)
        links = {}
        for src, dst, rel, _ in edges:
            if rel == 'links_to':
                owner = passage_file.get(src, src)
                links.setdefault(owner, set()).update(target_files.get(dst, ()))
        todo = list(matched)
        while todo:
            for other in links.get(todo.pop(), set()) - matched:
                matched.add(other)
                todo.append(other)
    selected = {}
    for node_id in matched:
        node = data.get(node_id, {})
        if node.get('type') != 'DocFile':
            continue
        uri = rebuild.original_uri(node['name'])
        selected.setdefault(uri, {'uri': uri, 'title': node.get('title', '')})
    return sorted(selected.values(), key=lambda x: (x['title'], x['uri']))


def job_db(path):
    conn = sqlite3.connect(path / 'refresh_jobs.sqlite3')
    conn.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, topics TEXT NOT NULL, follow_links INTEGER NOT NULL, enrich INTEGER NOT NULL, vision_model TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS items (job TEXT NOT NULL, uri TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, error TEXT NOT NULL, PRIMARY KEY(job, uri))')
    return conn


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem refresh-topic', description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--topic', action='append', default=[], help='system or topic search terms; repeat for multiple systems')
    parser.add_argument('--uri', action='append', default=[], help='also refresh an indexed source URI or SharePoint URL; repeatable')
    parser.add_argument('--follow-links', action=argparse.BooleanOptionalAction, default=None,
                        help='include indexed documents reachable through outgoing links (default: enabled)')
    parser.add_argument('--run', action='store_true', help='create and run a persistent refresh job')
    parser.add_argument('--resume', metavar='JOB', help='resume a previous job, retrying failed items')
    parser.add_argument('--sharepoint-first', action='store_true',
                        help='process pending SharePoint documents first when resuming')
    parser.add_argument('--no-enrich', dest='enrich', action='store_false', default=True)
    parser.add_argument('--no-ontology', action='store_true',
                        help='do not match SKOS ontology concepts and narrower descendants')
    parser.add_argument('--vision-model', default='global.anthropic.claude-haiku-5-5')
    args = parser.parse_args(argv)
    if args.resume and (args.topic or args.uri or args.run or args.follow_links is not None):
        parser.error('--resume cannot be combined with --topic, --uri, --run or link selection options')
    if not args.resume and not (args.topic or args.uri):
        parser.error('provide --topic, --uri or --resume')
    if args.sharepoint_first and not args.resume:
        parser.error('--sharepoint-first requires --resume')
    store.configure(args.db)
    graph = store.kb_()
    if not args.resume:
        if args.follow_links is None:
            args.follow_links = True
        selected = asyncio.run(select(graph, KeywordIndex(args.db), args.topic, args.follow_links, args.uri,
                                      use_ontology=not args.no_ontology))
        for uri in args.uri:
            if not any(item['uri'] == uri for item in selected):
                selected.append({'uri': uri, 'title': uri})
        print(json.dumps({'topics': args.topic, 'follow_links': args.follow_links,
                          'count': len(selected), 'documents': selected}, ensure_ascii=False, indent=2), flush=True)
        if not args.run:
            return
        if not selected:
            raise SystemExit('docmem: no matching indexed documents')
        job = uuid.uuid4().hex
        with job_db(args.db) as db:
            db.execute('INSERT INTO jobs VALUES (?, ?, ?, ?, ?)',
                       (job, json.dumps(args.topic), int(args.follow_links), int(args.enrich), args.vision_model))
            db.executemany('INSERT INTO items VALUES (?, ?, ?, ?, ?)',
                           [(job, x['uri'], x['title'], 'pending', '') for x in selected])
    else:
        job = args.resume
    with job_db(args.db) as db:
        config = db.execute('SELECT enrich, vision_model FROM jobs WHERE id = ?', (job,)).fetchone()
        if not config:
            raise SystemExit('docmem: refresh job not found')
        args.enrich, args.vision_model = bool(config[0]), config[1]
        order = ("CASE WHEN status = 'pending' AND "
                 "(title LIKE 'SharePoint/%' OR uri LIKE 'https://%.sharepoint.com/%') "
                 "THEN 0 WHEN status = 'pending' THEN 1 ELSE 2 END, title, uri"
                 if args.sharepoint_first else 'title, uri')
        items = db.execute(f"SELECT uri, title FROM items WHERE job = ? AND status != 'done' ORDER BY {order}", (job,)).fetchall()
    print(f'Refresh job {job}: {len(items)} items remaining', file=sys.stderr, flush=True)
    failed = 0
    for uri, title in items:
        print(f'Refreshing {title}: {uri}', file=sys.stderr, flush=True)
        try:
            rebuild.rebuild(SimpleNamespace(uri=uri, db=args.db, enrich=args.enrich, vision_model=args.vision_model))
        except (Exception, SystemExit) as exc:
            failed += 1
            status, error = 'failed', str(exc) or type(exc).__name__
            print(f'Failed: {error}', file=sys.stderr, flush=True)
        else:
            status, error = 'done', ''
        with job_db(args.db) as db:
            db.execute('UPDATE items SET status = ?, error = ? WHERE job = ? AND uri = ?', (status, error, job, uri))
    print(f'Refresh job {job}: {len(items) - failed} completed, {failed} failed', file=sys.stderr, flush=True)
    if failed:
        raise SystemExit(1)
