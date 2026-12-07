from copy import deepcopy

from hw3.contracts import encode, validate


def pack_result(result, max_bytes=2400, max_results=3, excerpt_chars=480):
    validate('search_adventure', 'output', result)
    if type(max_bytes) is not int or max_bytes < 1024:
        raise ValueError('Packing byte budget must be >=1024')
    if type(max_results) is not int or not 1 <= max_results <= 5:
        raise ValueError('Packing result limit must be 1..5')
    if type(excerpt_chars) is not int or not 1 <= excerpt_chars <= 2400:
        raise ValueError('Packing excerpt limit must be 1..2400')
    if result['status'] == 'error':
        return deepcopy(result)
    packed = {'view_version': 'compact_v1', 'status': 'ok', 'results': [],
              'omitted_chunk_ids': [hit['chunk_id'] for hit in result['results']]}
    for hit in result['results'][:max_results]:
        candidate = deepcopy(packed)
        candidate['results'].append({
            'chunk_id': hit['chunk_id'], 'document_id': hit['document_id'],
            'version': hit['version'], 'excerpt': hit['excerpt'][:excerpt_chars],
            'excerpt_truncated': hit['excerpt_truncated'] or len(hit['excerpt']) > excerpt_chars})
        candidate['omitted_chunk_ids'].remove(hit['chunk_id'])
        if len(encode(candidate)) <= max_bytes:
            packed = candidate
    if len(encode(packed)) > max_bytes:
        raise ValueError('Packing metadata exceeds byte budget')
    return packed
