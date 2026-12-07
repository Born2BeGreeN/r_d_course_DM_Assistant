from copy import deepcopy
import unittest

from hw3.contracts import encode, failure
from hw3.packing import pack_result


def fixture(text='An exact source passage.'):
    return {'contract_version': '1.0.0', 'status': 'ok', 'index_id': 'a'*64, 'results': [
        {'chunk_id': f'chunk_{i}', 'document_id': 'fixture', 'title': 'Fixture', 'version': '1',
         'excerpt': text, 'excerpt_truncated': False,
         'locator': {'source_type': 'html', 'source_path': 'fixture.html', 'pages': [],
                     'sections': [{'section': 'Ledger', 'anchor': 'ledger'}]}} for i in range(5)]}


class PackingTests(unittest.TestCase):
    def test_literal_prefixes_order_and_full_result_preserved(self):
        full = fixture('a' * 1000); original = deepcopy(full)
        packed = pack_result(full)
        self.assertEqual(full, original)
        self.assertEqual([h['chunk_id'] for h in packed['results']], ['chunk_0', 'chunk_1', 'chunk_2'])
        self.assertEqual(packed['omitted_chunk_ids'], ['chunk_3', 'chunk_4'])
        self.assertTrue(all(h['excerpt'] == 'a'*480 and h['excerpt_truncated'] for h in packed['results']))
        self.assertLessEqual(len(encode(packed)), 2400)
        self.assertEqual(full['results'][0]['locator']['source_path'], 'fixture.html')

    def test_utf8_limit_and_complete_omission_accounting(self):
        full = fixture('😀'*600)
        packed = pack_result(full)
        self.assertLessEqual(len(encode(packed)), 2400)
        shown = [h['chunk_id'] for h in packed['results']]
        self.assertEqual(set(shown + packed['omitted_chunk_ids']), {f'chunk_{i}' for i in range(5)})
        self.assertLess(len(shown), 3)

    def test_error_is_preserved_and_empty_result_valid(self):
        error = failure('SETUP_REQUIRED', 'Run setup')
        self.assertEqual(pack_result(error), error)
        full = fixture(); full['results'] = []
        self.assertEqual(pack_result(full)['results'], [])

    def test_existing_truncation_flag_is_retained(self):
        full = fixture(); full['results'][0]['excerpt_truncated'] = True
        self.assertTrue(pack_result(full)['results'][0]['excerpt_truncated'])


if __name__ == '__main__':
    unittest.main()
