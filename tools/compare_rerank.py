"""Compare local and API reranking on supplied question/candidate JSON, without answer generation."""

import argparse
import json
import os
from pathlib import Path

from docmem.ask import cohere_rerank
from docmem.local_rerank import rerank


def compare(question, documents, model, api_base, k):
    if not documents or not 1 <= k <= len(documents):
        raise ValueError('k must be between 1 and the number of candidate documents')
    hits = [{'id': str(i), 'path': '', 'text': text, 'status': 'ok'} for i, text in enumerate(documents)]
    local = rerank(question, hits, len(hits), model)
    cohere = cohere_rerank(question, hits, len(hits), api_base, None)
    a, b = [h['id'] for h in local], [h['id'] for h in cohere]
    positions = {value: i for i, value in enumerate(b)}
    pairs = [(positions[a[i]] < positions[a[j]]) for i in range(len(a)) for j in range(i + 1, len(a))]
    return {'candidates': len(a), 'top_k': k, 'top_k_overlap': len(set(a[:k]) & set(b[:k])) / k,
            'top_1_agrees': a[0] == b[0], 'pairwise_agreement': sum(pairs) / len(pairs) if pairs else 1.0,
            'local_order': [int(i) for i in a], 'api_order': [int(i) for i in b]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='JSON array of {question, documents: [text, ...]}')
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--k', type=int, required=True)
    parser.add_argument('--api-base', default=os.environ.get('DOCMEM_API_BASE'))
    a = parser.parse_args()
    for item in json.loads(a.input.read_text()):
        print(json.dumps({'question': item['question'], **compare(item['question'], item['documents'],
                                                                  a.model, a.api_base, a.k)}))


if __name__ == '__main__':
    main()
