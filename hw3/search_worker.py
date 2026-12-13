import sys

from hw3.contracts import (ContractError, MAX_INPUT_BYTES, decode, encode, failure, validate)

SETUP = ('Run from the repository root: uv sync --project hw2 --locked; '
         'uv run --project hw2 --locked python -m evals.hw2.ci prepare')


def project(report):
    hits = []
    for row in report['results'][:5]:
        text = row['text']
        hits.append({'chunk_id': row['chunk_id'], 'document_id': row['document_id'],
                     'title': row['title'], 'version': row['version'],
                     'excerpt': text[:2400], 'excerpt_truncated': len(text) > 2400,
                     'locator': {'source_type': row['source_type'], 'source_path': row['locator'],
                                 'pages': row['pages'],
                                 'sections': [{'section': s['section'], 'anchor': s.get('anchor')}
                                              for s in row['sections']]}})
    return validate('search_adventure', 'output', {
        'contract_version': '1.0.0', 'status': 'ok', 'index_id': report['index_id'], 'results': hits})


def serve(reader, writer, factory, *, project_report=project, encode_result=encode):
    search = None
    try:
        while True:
            raw = reader.readline(MAX_INPUT_BYTES + 2)
            if not raw:
                break
            if len(raw.rstrip(b'\r\n')) > MAX_INPUT_BYTES or not raw.endswith(b'\n'):
                result = failure('INPUT_TOO_LARGE', 'Request exceeds the 16384-byte line limit.')
                writer.write(encode_result(result) + b'\n'); writer.flush()
                break
            try:
                request = validate('search_adventure', 'input', decode(raw))
            except (ValueError, TypeError, UnicodeError, RecursionError):
                result = failure('INVALID_INPUT', 'Request does not match search_adventure input v1.0.0.')
            else:
                try:
                    if search is None:
                        search = factory()
                    report = search.query(request['query'], filters=request['filters'],
                                          mode='hybrid_rerank', top_k=5, candidates=20)
                    result = project_report(report)
                except (FileNotFoundError, ImportError):
                    result = failure('SETUP_REQUIRED', SETUP)
                except ContractError:
                    result = failure('INVALID_OUTPUT', 'Retrieval output does not match contract v1.0.0.')
                except ValueError as error:
                    message = str(error)
                    if 'Conflicting document editions' in message:
                        result = failure('SCOPE_CONFLICT', 'Select an exact version or repair corpus metadata.')
                    elif 'exceeds 512' in message:
                        result = failure('QUERY_TOO_LONG', 'Query or query/passage pair exceeds the HW2 tokenizer limit.')
                    elif 'checksum' in message or 'revision differs' in message:
                        result = failure('SETUP_REQUIRED', SETUP)
                    else:
                        result = failure('RETRIEVAL_ERROR', 'Local retrieval failed; inspect the HW2 setup.')
                except (KeyError, TypeError):
                    result = failure('INVALID_OUTPUT', 'Malformed retrieval output.')
                except Exception:
                    result = failure('RETRIEVAL_ERROR', 'Local retrieval failed; the index may be busy or unavailable.')
            writer.write(encode_result(validate('search_adventure', 'output', result)) + b'\n')
            writer.flush()
    finally:
        if search is not None:
            search.close()


def factory():
    from hw2.retrieval import Search
    return Search()


if __name__ == '__main__':
    serve(sys.stdin.buffer, sys.stdout.buffer, factory)
