import unittest
from ranker.semantic import apply_semantic_order
from ranker.util import ValidationError


class SemanticOrderTests(unittest.TestCase):
    def request(self):
        return {'schema_version':'1.1.0','request_id':'semantic-test','query':'routing',
                'context':{'as_of':'2026-11-30T00:00:00Z'},'top_k':2,
                'candidates':[{'id':'a','title':'routing','snippet':'A first routing document.','source_type':'document','metadata':{'license':'MIT'}},
                              {'id':'b','title':'A different view','snippet':'A second document about an alternate approach.','source_type':'document','metadata':{'license':'MIT'}},
                              {'id':'c','title':'routing','snippet':'A restricted routing document.','source_type':'document','metadata':{'license':'GPL-3.0-only'}}],
                'constraints':[{'field':'license','operator':'eq','value':'MIT','on_unknown':'review'}]}

    def test_agent_semantic_order_is_preserved_even_when_lexical_overlap_differs(self):
        result=apply_semantic_order(self.request(),{'ranked_ids':['b','a','c']})
        self.assertEqual([item['id'] for item in result['ranked_results']],['b','a'])
        self.assertFalse(result['audit']['heuristic_reranking_applied'])

    def test_constraints_cannot_be_overridden_by_agent_order(self):
        result=apply_semantic_order(self.request(),{'ranked_ids':['c','b','a']})
        self.assertEqual(result['excluded_results'][0]['id'],'c')
        self.assertNotIn('c',[item['id'] for item in result['ranked_results']])

    def test_missing_agent_rank_is_not_replaced_with_heuristics(self):
        result=apply_semantic_order(self.request(),{'ranked_ids':['b']})
        self.assertEqual(len(result['ranked_results']),1)
        self.assertEqual(result['audit']['unranked_eligible_ids'],['a'])

    def test_unknown_id_is_rejected(self):
        with self.assertRaises(ValidationError):
            apply_semantic_order(self.request(),{'ranked_ids':['fabricated']})
