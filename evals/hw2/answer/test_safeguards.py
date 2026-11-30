"""Offline safeguards; these fixtures are not retrieval/answer quality evidence."""
import unittest
from unittest.mock import Mock, patch
from hw2.answer import (Claim, RAGResponse, Verdict, Verification, accepted, answer,
                        pack, validate_claims)


def row(key='a', text='Nell carries a red satchel.', start=0, end=30):
    return dict(chunk_id=key, document_id='doc', adventure_group='group', version='1',
                raw_sha256='raw', title='Note', text=text, start=start, end=end,
                locator='notes.html', sections=[dict(section='Room', anchor='room')], pages=[])


class Safeguards(unittest.TestCase):
    def response(self, key='a', span='red satchel'):
        return RAGResponse(decision='answered', claims=[Claim(chunk_id=key, supporting_span=span)])

    def test_unknown_and_unpacked_id(self):
        with self.assertRaises(ValueError):
            validate_claims(self.response('other'), [row()], {})

    def test_scope(self):
        with self.assertRaises(ValueError):
            validate_claims(self.response(), [row()], {'document_id': 'sibling'})
        with self.assertRaises(ValueError):
            pack('question', [row()], {'document_id': 'sibling'})

    def test_absent_span(self):
        with self.assertRaises(ValueError):
            validate_claims(self.response(span='blue satchel'), [row()], {})

    def test_unsupported_paraphrase_rejected(self):
        with self.assertRaises(ValueError):
            Claim.model_validate(dict(text='Nell was born in 1900.', chunk_id='a', supporting_span='red satchel'))

    def test_semantics_required_despite_matching_span(self):
        validate_claims(self.response(), [row()], {})
        verdict = Verification(verdicts=[Verdict(supported=False, relevant=True, atomic=True, names_preserved=True, reason='Wrong subject')])
        self.assertFalse(accepted(verdict, 1))
        self.assertFalse(accepted(Verification(verdicts=[]), 1))

    def test_empty_no_model_calls(self):
        provider = Mock()
        report = answer('question', [], {}, provider)
        self.assertEqual(report['decision'], 'insufficient_evidence')
        provider.generate.assert_not_called()

    def test_semantic_failure_is_not_emitted(self):
        verdict = Verification(verdicts=[Verdict(supported=False, relevant=True,
            atomic=True, names_preserved=True, reason='Unsupported relationship')])
        with patch('hw2.answer.generate', side_effect=[self.response(), verdict]):
            result = answer('question', [row()], {}, Mock())
        self.assertEqual(result['decision'], 'insufficient_evidence')
        self.assertEqual(result['claims'], [])

    def test_conflicting_editions(self):
        other = dict(row('b'), version='2', raw_sha256='different')
        with self.assertRaises(ValueError):
            pack('question', [row(), other], {})

    def test_whole_chunks_budget_and_multifact(self):
        rows, log = pack('question', [row(), row('b', 'The gate is locked.', 30, 50), row('huge', 'x'*3000, 50, 3050)], {})
        self.assertEqual([r['chunk_id'] for r in rows], ['a', 'b'])
        self.assertEqual(log['skips'][0]['reason'], 'evidence_cap')
        self.assertLessEqual(log['input_upper_bound'] + log['output_reserved'], 8192)

    def test_contained_overlap_and_unique_overlap(self):
        rows, log = pack('question', [row(), row('contained', 'red satchel', 10, 21), row('unique', 'satchel and a key', 20, 40)], {})
        self.assertEqual([r['chunk_id'] for r in rows], ['a', 'unique'])
        self.assertEqual(log['skips'][0]['reason'], 'redundant_contained_span')

    def test_question_overflow(self):
        with self.assertRaises(ValueError):
            pack('x'*9000, [row()], {})

    def test_no_free_form_uncited_answer(self):
        with self.assertRaises(ValueError):
            RAGResponse.model_validate(dict(decision='answered', claims=[], answer='An extra fact'))
        with self.assertRaises(ValueError):
            validate_claims(RAGResponse(decision='answered', claims=[]), [row()], {})

if __name__ == '__main__':
    unittest.main()
