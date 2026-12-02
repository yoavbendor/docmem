"""Agent-contributed relationships, with revision-bound evidence and feedback."""

import argparse
import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import sources, store, units
from .kb import DataPoint


class RelationAssertion(DataPoint):
    name: str
    key: str
    subject_id: str
    object_id: str
    predicate: str
    scope: str
    bidirectional: bool
    metadata: dict = {'identity_fields': ['key'], 'index_fields': []}


class RelationEvidence(DataPoint):
    name: str
    key: str
    assertion_id: str
    agent: str
    stance: str
    rationale: str
    unit_id: str
    uri: str
    offset: int
    length: int
    sha256: str
    doc_sha256: str
    extractor: str
    title: str
    path: str
    origin: str
    source_identity: str
    created_at: str
    metadata: dict = {'identity_fields': ['key'], 'index_fields': []}


def required(value, name):
    value = value.strip()
    if not value:
        raise ValueError(f'{name} must not be empty')
    return value


def source_identity(uri, title):
    from . import confluence, mediawiki
    from .docx_pdf import uri_parts

    if uri.startswith(('docmem-docx://', 'docmem-structured://')):
        _, _, info = uri_parts(uri.replace('docmem-structured://', 'docmem-docx://', 1))
        return store.key('sharepoint-file', info['drive_id'], info['item_id'])
    if (match := mediawiki.INDEX_URI.match(uri)) and title.startswith('SharePoint/'):
        info = sources._bridge_version(match.group('index'), int(match.group('revid')))
        if info is None:
            raise ValueError('SharePoint evidence lacks a reliable source identity')
        return store.key('sharepoint-file', info['drive_id'], info['item_id'])
    if match := confluence.URI.match(uri):
        return store.key('confluence-page', match.group('base'), match.group('id'))
    if match := mediawiki.INDEX_URI.match(uri):
        return store.key('wiki-page', match.group('index'), title)
    return store.key('source', uri)


async def verify_unit(graph, uri, unit_id):
    document = await units.document_units(graph, uri)
    unit = next((u for u in document['units'] if u.get('unit_id') == unit_id), None)
    if unit is None or unit['status'] != 'ok':
        raise ValueError('evidence unit is missing, unavailable, or changed')
    files = await store.nodes_of(graph, 'DocFile', [uri])
    passages = await store.nodes_of(graph, 'DocPassage', [uri])
    passage = next((p for p in passages if p['offset'] <= unit['offset'] and
                    unit['offset'] + unit['length'] <= p['offset'] + p['length']), None)
    if len(files) != 1 or passage is None:
        raise ValueError('evidence is not covered by an indexed passage')
    if uri.startswith('file://') and hashlib.sha256(store.uri_path(uri).read_bytes()).hexdigest() != files[0]['sha256']:
        raise ValueError('evidence source has changed since indexing')
    text, status = sources.read_span(uri, unit['offset'], unit['length'], unit['sha256'],
                                     extractor=passage.get('extractor') or None,
                                     doc_sha256=passage.get('doc_sha256') or None,
                                     title=files[0]['title'])
    if status != 'ok' or text != unit['text']:
        raise ValueError('evidence span does not match its indexed source')
    identity = source_identity(uri, files[0]['title'])
    return {'unit_id': unit_id, 'uri': uri, 'offset': unit['offset'], 'length': unit['length'],
            'sha256': unit['sha256'], 'doc_sha256': passage.get('doc_sha256') or files[0]['sha256'],
            'extractor': passage.get('extractor', ''), 'title': files[0]['title'],
            'path': unit['path'], 'origin': unit['origin'], 'source_identity': identity}


def assertion_key(subject_id, predicate, object_id, scope, bidirectional):
    if bidirectional:
        subject_id, object_id = sorted((subject_id, object_id))
    return store.key('agent-assertion', subject_id, predicate, object_id, scope, str(bidirectional))


def event(assertion_id, agent, stance, evidence, rationale):
    agent = required(agent, 'agent')
    if stance not in ('support', 'dispute'):
        raise ValueError('stance must be support or dispute')
    key = store.key('agent-evidence', assertion_id, agent, stance, evidence['unit_id'], rationale)
    return RelationEvidence(name=assertion_id, key=key, assertion_id=assertion_id,
                            agent=agent, stance=stance, rationale=rationale,
                            created_at=datetime.now(timezone.utc).isoformat(), **evidence)


async def check_evidence_at_write(graph, evidence):
    files = await store.nodes_of(graph, 'DocFile', [evidence['uri']])
    changed_local = evidence['uri'].startswith('file://') and evidence_status(evidence) != 'ok'
    if len(files) != 1 or files[0]['sha256'] != evidence['doc_sha256'] or changed_local:
        raise ValueError('evidence changed or became unavailable before the write')


async def propose(graph, subject, predicate, obj, scope, bidirectional, agent, uri, unit_id, rationale=''):
    subject = required(subject, 'subject node ID')
    obj = required(obj, 'object node ID')
    predicate = required(predicate, 'predicate')
    agent = required(agent, 'agent')
    evidence = await verify_unit(graph, uri, unit_id)
    if bidirectional:
        subject, obj = sorted((subject, obj))
    key = assertion_key(subject, predicate, obj, scope, bidirectional)
    claim = RelationAssertion(name=key, key=key, subject_id=subject, object_id=obj,
                              predicate=predicate, scope=scope, bidirectional=bidirectional)
    vote = event(str(claim.id), agent, 'support', evidence, rationale)
    with graph.writing():
        await check_evidence_at_write(graph, evidence)
        nodes = await graph.get_nodes([subject, obj])
        if {str(node['id']) for node in nodes} != {subject, obj}:
            raise ValueError('both relationship endpoints must be existing graph node IDs')
        arcs = [(subject, str(claim.id), 'agent_assertion_subject', {}),
                (str(claim.id), obj, 'agent_assertion_object', {}),
                (str(vote.id), str(claim.id), 'evidence_for_assertion', {}),
                (subject, obj, 'agent_assertion:' + str(claim.id),
                 {'assertion_id': str(claim.id), 'predicate': predicate, 'scope': scope,
                  'bidirectional': bidirectional, 'status': 'candidate'})]
        if bidirectional:
            arcs += [(obj, str(claim.id), 'agent_assertion_subject', {}),
                     (str(claim.id), subject, 'agent_assertion_object', {}),
                     (obj, subject, 'agent_assertion:' + str(claim.id),
                      {'assertion_id': str(claim.id), 'predicate': predicate, 'scope': scope,
                       'bidirectional': True, 'status': 'candidate'})]
        existing = await graph.get_nodes([str(vote.id)])
        await graph.add_data_points([claim] + ([] if existing else [vote]), graph_only=True, custom_edges=arcs)
    return str(claim.id)


async def vote(graph, assertion_id, agent, stance, uri, unit_id, rationale=''):
    evidence = await verify_unit(graph, uri, unit_id)
    item = event(assertion_id, agent, stance, evidence, rationale)
    with graph.writing():
        await check_evidence_at_write(graph, evidence)
        nodes = await graph.get_nodes([assertion_id])
        if len(nodes) != 1 or nodes[0].get('type') != 'RelationAssertion':
            raise ValueError('relationship assertion not found')
        if not await graph.get_nodes([str(item.id)]):
            await graph.add_data_points([item], graph_only=True,
                                        custom_edges=[(str(item.id), assertion_id, 'evidence_for_assertion', {})])
    return str(item.id)


def evidence_status(row):
    try:
        if row['uri'].startswith('file://') and row.get('doc_sha256'):
            if hashlib.sha256(store.uri_path(row['uri']).read_bytes()).hexdigest() != row['doc_sha256']:
                return 'changed'
        _, status = sources.read_span(row['uri'], row['offset'], row['length'], row['sha256'],
                                      extractor=row.get('extractor') or None,
                                      doc_sha256=row.get('doc_sha256') or None, title=row['title'])
        return status
    except FileNotFoundError:
        return 'missing'
    except (sources.SourceUnavailable, OSError, ValueError):
        return 'unavailable'


async def list_assertions(graph, node_id=None, node_ids=None):
    nodes, _ = await graph.get_filtered_graph_data([{'type': ['RelationAssertion']}], include_edges=False)
    claims = [store.node_props({'id': n[0], **n[1]}) if isinstance(n, (tuple, list)) else store.node_props(n)
              for n in nodes]
    wanted = set(node_ids or ()) | ({node_id} if node_id else set())
    if node_id or node_ids is not None:
        claims = [c for c in claims if wanted.intersection((c['subject_id'], c['object_id']))]
    if not claims:
        return []
    claim_ids = [c['id'] for c in claims]
    edges = graph.edges(rels=['evidence_for_assertion'], dst=claim_ids)
    evidence = {str(n['id']): store.node_props(n) for n in await graph.get_nodes([s for s, _, _, _ in edges])}
    endpoint_nodes = {str(n['id']): store.node_props(n) for n in await graph.get_nodes(
        [value for claim in claims for value in (claim['subject_id'], claim['object_id'])])}
    statuses = {}
    for c in claims:
        events = [evidence[s] for s, d, _, _ in edges if d == c['id'] and s in evidence]
        for e in events:
            key = (e['uri'], e['offset'], e['length'], e['sha256'], e.get('doc_sha256'), e.get('extractor'))
            if key not in statuses:
                statuses[key] = evidence_status(e)
            e['evidence_status'] = statuses[key]
        c['evidence'] = sorted(events, key=lambda x: (x['agent'], x['stance'], x['unit_id']))
        for stance in ('support', 'dispute'):
            active = [e for e in events if e['stance'] == stance and e['evidence_status'] == 'ok']
            c[stance + '_agents'] = len({e['agent'] for e in active})
            c[stance + '_sources'] = len({e['source_identity'] for e in active})
            native = [e for e in active if e.get('origin') != 'generated_vision']
            c[stance + '_source_extractions'] = len({e['source_identity'] for e in native})
            c[stance + '_vision_agents'] = len({e['agent'] for e in active if e.get('origin') == 'generated_vision'})
        c['status'] = 'candidate' if {c['subject_id'], c['object_id']} <= endpoint_nodes.keys() else 'orphaned'
        c['subject'] = endpoint_nodes.get(c['subject_id'])
        c['object'] = endpoint_nodes.get(c['object_id'])
        c['disputed'] = c['dispute_agents'] > 0
    return sorted(claims, key=lambda c: (c['status'] != 'candidate', -c['support_source_extractions'], -c['support_sources'],
                                         -c['support_agents'], c['id']))


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem relationships', description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    sub = parser.add_subparsers(dest='command', required=True)
    propose_parser = sub.add_parser('propose', help='propose a source-backed connection')
    propose_parser.add_argument('--subject', required=True, help='existing graph node ID')
    propose_parser.add_argument('--predicate', required=True)
    propose_parser.add_argument('--object', required=True, help='existing graph node ID')
    propose_parser.add_argument('--scope', default='', help='explicit system/variant scope')
    propose_parser.add_argument('--bidirectional', action='store_true')
    vote_parser = sub.add_parser('vote', help='support or dispute an existing connection')
    vote_parser.add_argument('--assertion', required=True)
    vote_parser.add_argument('--stance', choices=('support', 'dispute'), required=True)
    for p in (propose_parser, vote_parser):
        p.add_argument('--agent', required=True, help='stable contributor identity')
        p.add_argument('--evidence-uri', required=True, help='indexed source or extraction revision')
        p.add_argument('--unit-id', required=True, help='verified unit ID from docmem units')
        p.add_argument('--rationale', default='')
    list_parser = sub.add_parser('list', help='inspect assertions and current evidence status')
    list_parser.add_argument('--node', help='only connections touching this graph node ID')
    lookup_parser = sub.add_parser('identifier', help='find the graph node ID for an exact engineering identifier')
    lookup_parser.add_argument('identifier')
    args = parser.parse_args(argv)
    store.configure(args.db)
    sources.enable_disk_cache(args.db)
    sources.begin_query()
    graph = store.kb_()
    if args.command == 'propose':
        value = {'assertion_id': asyncio.run(propose(graph, args.subject, args.predicate, args.object,
                    args.scope, args.bidirectional, args.agent, args.evidence_uri, args.unit_id, args.rationale))}
    elif args.command == 'vote':
        value = {'evidence_id': asyncio.run(vote(graph, args.assertion, args.agent, args.stance,
                                                args.evidence_uri, args.unit_id, args.rationale))}
    elif args.command == 'identifier':
        from .identifiers import mentions
        hits = mentions(args.identifier)
        if len(hits) != 1 or hits[0]['anchor'] != args.identifier:
            parser.error('expected one complete, supported engineering identifier')
        node = store.target('id', hits[0]['target'])
        found = asyncio.run(graph.get_nodes([str(node.id)]))
        if not found:
            parser.error('identifier is not present in the index')
        value = {'identifier': hits[0]['target'], 'node_id': str(node.id)}
    else:
        value = asyncio.run(list_assertions(graph, args.node))
    print(json.dumps(value, ensure_ascii=False, indent=2))
