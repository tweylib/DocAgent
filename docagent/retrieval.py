"""Local accent-insensitive lexical RAG baseline; no embedding downloads.

The Chroma agent also accepts an injected vectorstore for semantic retrieval.
"""
import math
import re
import unicodedata


def tokens(text):
    text = ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if not unicodedata.combining(c))
    stop = {'les', 'des', 'une', 'dans', 'pour', 'avec', 'est', 'sur', 'que', 'qui', 'document'}
    return [t for t in re.findall(r'\w+', text) if len(t) > 2 and t not in stop]


def retrieve(query, references, k=5):
    passages = []
    for ref in references:
        data = ref.model_dump() if hasattr(ref, 'model_dump') else ref
        for start in range(0, len(data['text']), 700):
            passages.append({'source_id': data['id'], 'title': data['title'],
                'quote': data['text'][start:start + 900]})
    query_tokens = set(tokens(query))
    for passage in passages:
        words = tokens(passage['quote'])
        passage['score'] = sum(1 + math.log(1 + words.count(t)) for t in query_tokens if t in words)
    return sorted((p for p in passages if p['score'] > 0), key=lambda p: -p['score'])[:k]
