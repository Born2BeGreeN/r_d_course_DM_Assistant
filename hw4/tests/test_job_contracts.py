import json
import unittest

from pydantic import ValidationError

from hw4.answer_cache import canonical
from hw4.job_contracts import JobRequest, JobStatus, PreparationBrief
from hw4.public_output import public_chunk_reference, public_corpus


class JobContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ids = ['dm_redwater_nell_vey', 'dm_witchlight_borrowed_echo_booth']
        cls.brief = PreparationBrief(source_ids=cls.ids)
        cls.trace = 'a' * 32
        chunks = public_corpus()[1].values()
        refs = [public_chunk_reference(row) for row in chunks]
        cls.allowed = frozenset(canonical(r) for r in refs if r is not None)
        cls.sources = [next(r for r in refs if r is not None and r['document_id'] == doc)
                       for doc in cls.ids]
        cls.data = {'status': 'answer', 'trace_id': cls.trace, 'response_id': 'b' * 32,
                    'answer': 'Дві деталі для сцени.', 'sources': cls.sources}

    def test_only_two_distinct_public_identifiers_can_be_stored(self):
        brief = JobRequest.model_validate({'brief': {'source_ids': self.ids}}).brief
        self.assertEqual({'source_ids': self.ids}, brief.model_dump())
        self.assertIn(self.ids[0], brief.question())
        self.assertIn(self.ids[1], brief.question())
        for value in ([self.ids[0]], self.ids*2, [self.ids[0]]*2, [self.ids[0], 'not_a_public_document'],
                      [self.ids[0], 'private@example.org'], [self.ids[0], 'save this note'],
                      [self.ids[0], '../private'], [self.ids[0], 'x'*129], [self.ids[0], None]):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                JobRequest.model_validate({'brief': {'source_ids': value}})
        for body in ({'brief': {'source_ids': self.ids}, 'owner': 'DM'},
                     {'brief': {'source_ids': self.ids, 'note': 'private'}},
                     {'brief': {'source_ids': self.ids, 'mode': 'campaign'}},
                     {'brief': 'Save the last session to my notebook'}):
            with self.subTest(body=body), self.assertRaises(ValidationError):
                JobRequest.model_validate(body)

    def test_stored_result_requires_current_public_references_from_both_sources(self):
        packed = json.dumps(self.data, ensure_ascii=False).encode()
        self.assertEqual(self.data, self.brief.validate_result(packed, self.allowed, (), self.trace).model_dump())
        for replacement in ({'status': 'abstain'}, {'sources': self.sources[:1]}, {'sources': []},
                            {'sources': [self.sources[0], self.sources[0]]}):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, '^insufficient_evidence$'):
                self.brief.validate_result({**self.data, **replacement}, self.allowed, (), self.trace)
        rejected = [
            {**self.data, 'trace_id': 'c'*32},
            {**self.data, 'memory_before': 'private'},
            {**self.data, 'sources': [self.sources[0], {**self.sources[1], 'anchor': 'forged'}]},
            {**self.data, 'answer': '<think>private</think>'},
            {**self.data, 'answer': 'Account owner private@example.test'},
            {**self.data, 'answer': 'Contact 380 98 555 1234'},
            {**self.data, 'answer': 'A secret: EXAMPLE-SECRET-DO-NOT-ECHO'},
            b'{"question":', b'x'*65537,
        ]
        for raw in rejected:
            with self.subTest(raw_type=type(raw)), self.assertRaisesRegex(ValueError, '^output_rejected$'):
                self.brief.validate_result(raw, self.allowed, ('EXAMPLE-SECRET-DO-NOT-ECHO',), self.trace)

    def test_status_only_publishes_a_result_after_success(self):
        args = dict(job_id='c'*32, trace_id=self.trace, expires_at=1000)
        for status in ('queued', 'running'):
            self.assertIsNone(JobStatus(**args, status=status).result)
            with self.assertRaises(ValidationError):
                JobStatus(**args, status=status, result=self.data)
        self.assertEqual('answer', JobStatus(**args, status='succeeded', result=self.data).result.status)
        self.assertEqual('worker_interrupted',
                         JobStatus(**args, status='interrupted', reason='worker_interrupted').reason)
        for extra in ({'status': 'interrupted'}, {'status':'failed','reason':'worker_interrupted'},
                      {'status':'succeeded'}, {'status':'failed','reason':'private stack trace'},
                      {'status':'succeeded','result':{**self.data, 'trace_id':'f'*32}}):
            with self.subTest(extra=extra), self.assertRaises(ValidationError):
                JobStatus(**args, **extra)
