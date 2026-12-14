"""Offline regressions for the versioned model and the human-calibration boundary."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from evals.hw2.calibrate_v3 import comparison
from evals.hw2.calibrate_v4 import validate_report
from evals.hw2.calibration import CAL
from evals.hw2.judge.binary_v4 import evaluate
from evals.hw2.scoring_tests.test_scorers import sample
from hw2.model_profile import MODEL, MODEL_DIGEST, OLLAMA_VERSION
from hw2.retrieval import digest
from src.providers import ModelResponse, TokenUsage


class Qwen3GateTests(TestCase):
    def setUp(self):
        self.provider = Mock()
        self.provider.config.model = MODEL
        self.provider.runtime.return_value = dict(ready=True, model=dict(name=MODEL, digest=MODEL_DIGEST),
                                                  version=dict(version=OLLAMA_VERSION))
        reply = json.dumps(dict(verdict='pass', reason='Synthetic grounded response'))
        self.provider.generate.return_value = ModelResponse(
            'ollama', MODEL, MODEL, reply, 'stop', TokenUsage(input_tokens=31, output_tokens=14),
            'test', 0.01, metadata={'think': False})

    def test_active_binary_role_requires_pinned_model_and_server(self):
        answer, ref = sample()
        for key, value in [('model', dict(name=MODEL, digest='0'*64)), ('version', dict(version='other'))]:
            with self.subTest(key=key):
                original = self.provider.runtime.return_value
                self.provider.runtime.return_value = {**original, key: value}
                try:
                    self.assertEqual('eval_error', evaluate(answer, ref, self.provider)['status'])
                    self.provider.generate.assert_not_called()
                finally:
                    self.provider.runtime.return_value = original
        self.assertEqual('pass', evaluate(answer, ref, self.provider)['verdict'])

    def test_calibration_recomputes_comparison_and_checks_provider_reply(self):
        answer, ref = sample()
        ref['case_id'] = 'fixture'
        artifact = 'fixture.json'
        manifest = [dict(case_id='fixture', answer_log=artifact)]
        labels = {'fixture': dict(overall='fail', answer_log_sha256='test-sha')}
        judged = evaluate(answer, ref, self.provider)
        self.assertNotIn('human', judged['calls'][0]['input'])
        items = [dict(case_id='fixture', answer_log=artifact, answer_sha256='test-sha', judge=judged, human='fail')]
        report = dict(judge_version='binary_v4', model=MODEL, model_digest=MODEL_DIGEST, ollama_version=OLLAMA_VERSION,
                      input_sha256={}, human_reviews_sha256=digest(CAL/'human_reviews.json'),
                      items=items, comparison=comparison(items))
        with patch('evals.hw2.calibrate_v4.inputs', return_value=(manifest,labels,{'fixture':ref},{})), \
                patch('evals.hw2.calibrate_v4.read', return_value=answer):
            validate_report(report)
            for changes in (dict(judge_version='binary_v3'), dict(comparison={'agreement':11/14})):
                with self.assertRaises(ValueError):
                    validate_report({**report, **changes})
            edited = deepcopy(report)
            edited['items'][0]['judge']['verdict'] = 'fail'
            edited['comparison'] = comparison(edited['items'])
            with self.assertRaises(ValueError):
                validate_report(edited)
            failed = deepcopy(report)
            failed['items'][0]['judge'].update(status='eval_error', verdict=None)
            failed['comparison'] = comparison(failed['items'])
            validate_report(failed)
            self.assertEqual((0, ['fixture']), (failed['comparison']['agreement'], failed['comparison']['eval_error_ids']))
