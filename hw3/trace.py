"""Shared sanitized trace projection; never exports authorization material."""
import hashlib
import json

def sanitize(trace):
    result = json.loads(json.dumps(trace))
    for response in result['responses']:
        for key in ('seen','citations'):
            for evidence in response.get(key, []):
                if evidence.get('kind') == 'private_notebook':
                    evidence['spans_sha256'] = hashlib.sha256(json.dumps(evidence.pop('spans', []),ensure_ascii=False).encode()).hexdigest()
                    evidence['redaction'] = 'synthetic notebook body omitted; original fixture is versioned separately'
        memory = response.get('memory_before', {})
        if 'summary' in memory:
            memory['summary'].pop('entities', None)
    for event in result['events']:
        if event.get('query') is not None:
            event['query_sha256'] = hashlib.sha256(str(event.pop('query')).encode()).hexdigest()
    result['sanitized'] = True
    result['rescore_note'] = 'Scored before redaction; raw private notebook spans and model queries are not persisted.'
    return result

