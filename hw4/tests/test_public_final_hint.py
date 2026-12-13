from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from hw3.model_call import ModelCall
from hw3.runtime_agent import units
from hw4.api import Settings
from hw4.http_contracts import AskRequest, Grant
from hw4.service import CampaignRuntime, HttpRuntime, PublicFinalFormatRuntime, PublicLookupRuntime, Sessions
from hw4.answer_cache import PublicAnswerCache
from evals.hw4.step9.pair import compare_group


class PublicFinalHintTests(IsolatedAsyncioTestCase):
    async def test_post_read_guidance_preserves_native_tools_budget_and_followup(self):
        runtime = object.__new__(PublicFinalFormatRuntime)
        runtime.ledger = SimpleNamespace(seen={'public:1': {}})
        original = 'Where does the ferry stop?'
        messages = [{'role':'user', 'content':original},
                    {'role':'tool', 'tool_name':'search_adventure', 'content':'public result'},
                    {'role':'user', 'content':'Inspect the public evidence. ' * 18 + original}]
        call = ModelCall(messages, [{'type':'function','function':{'name':'search_adventure'}}], 1536, 4096, 12)
        with patch.object(HttpRuntime, 'model_call', AsyncMock(return_value={'message':{}})) as forward:
            await runtime.model_call(call)
            actual = forward.await_args.args[0]
            self.assertIn('only one JSON object', actual.messages[-1]['content'])
            self.assertTrue(actual.messages[-1]['content'].endswith(original))
            self.assertLessEqual(units(actual.messages), units(call.messages))
            self.assertTrue(call.messages[-1]['content'].startswith('Inspect'))
            self.assertEqual(replace(actual, messages=call.messages), call)
            for untouched in (replace(call, messages=messages[:1]), replace(call, tools=[], response_schema={}),
                              replace(call, messages=[*messages[:-1], {'role':'user','content':'tiny'}])):
                await runtime.model_call(untouched)
                self.assertIs(forward.await_args.args[0], untouched)
            runtime.ledger.seen.clear()
            await runtime.model_call(call)
            self.assertIs(forward.await_args.args[0], call)

    def test_default_campaign_and_cache_boundaries(self):
        cfg = Settings({'synthetic-bench-key-01': Grant('bench')})
        self.assertFalse(cfg.public_final_format_hint)
        self.assertIs(Sessions(None,None,None,'.').public_runtime, PublicLookupRuntime)
        self.assertIs(CampaignRuntime.model_call, HttpRuntime.model_call)
        policy = PublicAnswerCache.from_runtime(cfg, SimpleNamespace(identity='local'), index_revision='fixed')
        ask = AskRequest(question='Who is Nell Vey?', mode='public_lookup')
        original = policy.key_for(ask, cfg.api_keys)
        self.assertIsNotNone(original)
        self.assertNotEqual(original, replace(policy, public_final_format_hint=True).key_for(ask, cfg.api_keys))

    def test_paired_arithmetic_retains_failures_and_empty_hit_cohorts(self):
        row = {'route':'json','status':'answer','source_count':1,'ttft_ms':None,'error':None,
               'client_attempts':1,'observed_attempts':{'model':1,'model_retry':0},'stage_observations':[]}
        error = {**row, 'status':'error', 'error':'http_error', 'source_count':None}
        result = compare_group([{**row,'e2e_ms':20},{**error,'e2e_ms':80}],
                               [{**row,'e2e_ms':10},{**error,'e2e_ms':60}])
        self.assertEqual(30, result['delta_percent']['mean_ms'])
        self.assertEqual(80, result['off']['p99_ms'])
        self.assertEqual({'http_error':1}, result['on']['errors'])
        for left in ([], [{**row,'e2e_ms':0}]):
            self.assertIsNone(compare_group(left,[{**row,'e2e_ms':4}])['delta_percent']['mean_ms'])
