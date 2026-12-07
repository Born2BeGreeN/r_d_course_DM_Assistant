from copy import deepcopy
import json
import unittest

from hw3.response_contract import FinalError, parse_final, evidence_view


class ResponseContractTests(unittest.TestCase):
    def setUp(self):
        self.seen = {'source:abc': {'evidence_id': 'source:abc', 'scope': 'A', 'spans': ['real passage']}}
        self.aliases = {'E1': 'source:abc'}

    def test_alias_resolves_only_current_seen_evidence(self):
        raw = json.dumps({'status': 'answer', 'answer': 'supported', 'citations': ['E1']})
        self.assertEqual([self.seen['source:abc']], parse_final(raw, self.seen, self.aliases, [])['citations'])
        with self.assertRaisesRegex(FinalError, 'UNSEEN'):
            parse_final(raw, {}, self.aliases, [])

    def test_only_presentation_fence_is_unwrapped(self):
        raw = '{"status":"clarify","answer":"question","citations":[]}'
        self.assertEqual('clarify', parse_final('```json\n'+raw+'\n```', {}, {}, [])['status'])
        for invalid in ['prefix '+raw, raw+' extra', raw[:-1]+',"confirmed":true}']:
            with self.assertRaises(FinalError):
                parse_final(invalid, {}, {}, [])

    def test_invalid_citations_and_fabricated_receipt_rejected(self):
        for citation in [{'evidence_id': 'E1'}, 'E99', 42]:
            with self.assertRaises(FinalError):
                parse_final(json.dumps({'status':'answer','answer':'text','citations':[citation]}),self.seen,self.aliases,[])
        with self.assertRaisesRegex(FinalError, 'UNSUPPORTED_RECEIPT'):
            parse_final('{"status":"committed","answer":"done","citations":[]}', {}, {}, [])

    def test_projection_is_literal_bounded_and_original_unchanged(self):
        original={'status':'ok','results':[{'evidence_id':'long:id','spans':['a'*1000],'scope':'A'}]}
        before=deepcopy(original); aliases={}; seen={}
        view=evidence_view(original,aliases,seen)
        self.assertEqual(before,original)
        self.assertEqual(['a'*900],seen['long:id']['spans'])
        self.assertTrue(view['results'][0]['view_truncated'])
        self.assertEqual('long:id',aliases['E1'])

    def test_document_title_without_section_or_page_cannot_become_citation(self):
        data={'status':'ok','results':[{'kind':'published_hw2','evidence_id':'header','spans':['title'],
                                      'locator':{'sections':[],'pages':[]}}]}
        aliases={};seen={};view=evidence_view(data,aliases,seen)
        self.assertEqual([],view['results'])
        self.assertEqual(1,view['uncitable_results_omitted'])
        self.assertFalse(seen)
        self.assertFalse(aliases)

    def test_literal_quotation_must_be_in_current_cited_span(self):
        for text,allowed in [('"real passage"',True),('"invented passage"',False)]:
            raw=json.dumps({'status':'answer','answer':text,'citations':['E1']})
            if allowed:
                self.assertEqual(text,parse_final(raw,self.seen,self.aliases,[])['answer'])
            else:
                with self.assertRaisesRegex(FinalError,'UNSUPPORTED_QUOTE'):
                    parse_final(raw,self.seen,self.aliases,[])
