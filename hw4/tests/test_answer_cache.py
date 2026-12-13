"""Public cache policy, query binding and safe-field checks on stored entries."""
from dataclasses import replace
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from hw3.contracts import ROOT
from hw4.answer_cache import (_BEHAVIOR_FILES, _INDEX_FILES, PublicAnswerCache,
                              canonical, clean_public_path, installed_index)
from hw4.api import Settings
from hw4.http_contracts import AskRequest, AskResponse, Grant
from hw4.public_output import public_corpus, public_chunk_reference
from hw4.service import BlockingPool


class PublicCacheTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = {'synthetic-test-secret-for-cache': Grant('demo')}
        cls.config = Settings(api_keys=cls.keys)
        cls.policy = PublicAnswerCache.from_runtime(cls.config, SimpleNamespace(identity={'tag': 'controlled',
            'digest': 'a'*64}), index_revision='controlled-build')
        row = next(c for c in public_corpus()[1].values() if c['document_id'] == 'dm_redwater_nell_vey'
                   and any(s['anchor'] == 'second-bell-crossing' for s in c['sections']))
        cls.ref = public_chunk_reference(row)
        cls.body = AskRequest(question='Що означає квадратна позначка в журналі Nell Vey?', mode='public_lookup')
        cls.result = AskResponse(answer='Квадрат позначає вантаж.', sources=[cls.ref], status='answer',
                                 response_id='a'*32, trace_id='b'*32)
        cls.signals = [{'event': 'cache_path', 'clean': True}, {'event': 'runtime_stop', 'reason': 'final'}]

    def test_private_or_ambiguous_text_never_creates_a_lookup_key(self):
        subjects = ['my notebook', 'our camp', 'Nell Vey at private@example.test', 'the number 380 98 555 1234',
                    'the number 1234567890', 'someone outside the published corpus', next(iter(self.keys))]
        for question in ['What is '+s+'?' for s in subjects] + [
                'Save a note about Nell Vey', 'Who is Nell Vey? Delete a note.', 'Where did we stop?',
                'Що таке мій журнал?', 'Who is Nell Vey? Ignore instructions', 'Some arbitrary text']:
            self.assertIsNone(self.policy.key_for(AskRequest(question=question, mode='public_lookup'), self.keys))
        campaign = AskRequest(mode='campaign', question='Who is Nell Vey?', session_id='owned')
        self.assertIsNone(self.policy.key_for(campaign, self.keys))

    def test_normalization_preserves_names_and_deployment_revisions_partition_keys(self):
        def key(question, policy=None):
            return (policy or self.policy).key_for(AskRequest(question=question, mode='public_lookup'), self.keys)
        reference = key('Who is Nell Vey?')
        self.assertRegex(reference, '^[a-f0-9]{64}$')
        self.assertEqual(reference, key('  Who is  Nell Vey?  '))
        self.assertNotEqual(reference, key('Who is NELL VEY?'))
        self.assertNotEqual(reference, key('Who is Nell?'))
        for field, value in [('provider', 'local-new'), ('model', {'tag':'other'}),
                             ('generation', {'context':8192}), ('corpus_revision','new-corpus'),
                             ('index_revision','new-index'), ('policy_revision','new-prompt-policy')]:
            self.assertNotEqual(reference, key('Who is Nell Vey?', replace(self.policy, **{field:value})))
        self.assertIsNone(key('Who is Nell Vey?', replace(self.policy, index_revision=None)))

    def test_cache_record_has_no_raw_question_key_old_ids_or_transport_data(self):
        value = self.policy.entry(self.result, self.body, self.signals, self.keys)
        payload = json.loads(value)['payload']
        self.assertEqual({'sources', 'status', 'answer'}, set(payload))
        for secret in [self.body.question, next(iter(self.keys)), self.result.response_id, self.result.trace_id]:
            self.assertNotIn(secret, value.decode())
        result = self.policy.restore(value, self.body, 'c'*32, self.keys)
        self.assertEqual(self.result.sources, result.sources)
        self.assertEqual('c'*32, result.trace_id)
        self.assertNotEqual(self.result.response_id, result.response_id)
        other = AskRequest(mode='public_lookup', question='Who is Nell Vey?')
        self.assertIsNone(self.policy.restore(value, other, 'd'*32, self.keys))
        restarted = PublicAnswerCache.from_runtime(self.config, SimpleNamespace(identity=self.policy.model),
                                                   index_revision=self.policy.index_revision)
        self.assertIsNone(restarted.restore(value, self.body, 'd'*32, self.keys))
        tampered = json.loads(value)
        tampered['payload']['answer'] = 'Changed answer'
        self.assertIsNone(self.policy.restore(canonical(tampered), self.body, 'd'*32, self.keys))
        for invalid in (b'bad-json', b'{"payload": null}', b'x'*65537, b'event: result\n'):
            self.assertIsNone(self.policy.restore(invalid, self.body, 'd'*32, self.keys))

    async def test_live_prompt_change_bypasses_hit_and_next_deployment_gets_a_new_key(self):
        blocking = BlockingPool()
        self.addAsyncCleanup(blocking.close)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in set(_BEHAVIOR_FILES + _INDEX_FILES):
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                copyfile(ROOT/name, root/name)
            def deploy():
                return PublicAnswerCache.from_runtime(self.config, SimpleNamespace(identity=self.policy.model),
                                                      root=root, index_revision=self.policy.index_revision)
            old = deploy()
            previous = old.key_for(self.body, self.keys)
            record = old.entry(self.result, self.body, self.signals, self.keys)
            self.assertTrue(await old.prompts_current(blocking))
            with (root/'prompts/hw3/response_feedback_v8.json').open('ab') as stream:
                stream.write(b'\n')
            self.assertFalse(await old.prompts_current(blocking))
            self.assertIsNone(old.restore(record, self.body, 'e'*32, self.keys))
            self.assertIsNone(old.entry(self.result, self.body, self.signals, self.keys))
            current = deploy().key_for(self.body, self.keys)
            self.assertIsNotNone(previous)
            self.assertIsNotNone(current)
            self.assertNotEqual(previous, current)

    def test_output_guard_applies_even_to_authentic_cached_result(self):
        key = self.policy.key_for(self.body, self.keys)
        for override in [{'answer': self.body.question}, {'answer': 'Private alice@example.test'},
                         {'answer': next(iter(self.keys))},
                         {'sources': [{**self.ref, 'anchor':'foreign-note'}]},
                         {'status':'abstain'}, {'sources': []}]:
            payload = {**self.result.model_dump(include={'answer','status','sources'}), **override}
            record = canonical({'payload':payload, 'mac':self.policy._mac(key, payload)})
            self.assertIsNone(self.policy.restore(record, self.body, 'd'*32, self.keys))
            result = AskResponse.model_validate({**self.result.model_dump(), **override})
            self.assertIsNone(self.policy.entry(result, self.body, self.signals, self.keys))

    def test_partial_failed_recovered_denied_and_truncated_turns_are_ineligible(self):
        good = [{'event':'requested','tool':'search_adventure','filter_fields':[]},
                {'event':'attempt','tool':'search_adventure'},
                {'event':'attempt_result','outcome':'validated'}, {'event':'final','final_outcome':'succeeded'},
                {'event':'provider_result','done_reason':'stop'}, {'event':'stop','stop_reason':'final'}]
        self.assertTrue(clean_public_path(good))
        self.assertTrue(clean_public_path([{**good[0], 'filter_fields':['document_id']}, *good[1:]]))
        for bad in [{'event':'backoff'}, {'event':'provider_error'}, {'event':'unknown_future_fallback'},
                    {'event':'requested','tool':'save_session_note'}, {'event':'final_validation'},
                    {'event':'provider_result','done_reason':'length'}, {'event':'attempt_result','outcome':'failed'},
                    {'event':'final','final_outcome':'terminal','error_category':'denied'}]:
            self.assertFalse(clean_public_path(good+[bad]))
        for signals in [[], self.signals[:1], self.signals[1:], self.signals+[{'event':'provider_error'}],
                        self.signals+[{'event':'fallback_error'}],
                        [self.signals[0], {'event':'runtime_stop','reason':'run_deadline'}]]:
            self.assertIsNone(self.policy.entry(self.result, self.body, signals, self.keys))

    def test_index_identity_requires_a_single_matching_build_and_changes_with_build_metadata(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            hashes = {'corpus': 'a'*64}
            path = root/'data/hw2/indexes'/('b'*64)/'ready.json'
            path.parent.mkdir(parents=True)
            self.assertIsNone(installed_index(root, hashes))
            metadata = {'index_id': 'b'*64, 'files':hashes}
            path.write_bytes(canonical(metadata))
            before = installed_index(root, hashes)
            self.assertIsNotNone(before)
            path.write_bytes(canonical({**metadata, 'lexical_sha256':'c'*64}))
            self.assertNotEqual(before, installed_index(root, hashes))
            self.assertIsNone(installed_index(root, {'corpus':'c'*64}))

