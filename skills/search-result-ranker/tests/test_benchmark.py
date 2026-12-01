import unittest

from ranker.benchmark import aggregate, bm25_index, bm25_retrieve, contract_checks, paired_bootstrap, ranking_metrics
from ranker.util import ValidationError


class BenchmarkTests(unittest.TestCase):
    def case(self):
        return {'request': {'top_k': 5, 'candidates': [{'id': 'a'}, {'id': 'b'}]},
                'qrels': {'a': 1, 'outside_pool': 1}, 'eligible_ids': ['a', 'b', 'outside_pool']}

    def test_full_qrels_prevent_candidate_pool_ceiling_inflation(self):
        row = ranking_metrics(['a'], self.case())
        self.assertEqual(row['recall_at_5'], .5)
        self.assertAlmostEqual(row['ndcg_at_5'], 1 / (1 + 1 / __import__('math').log2(3)))

    def test_hallucinated_and_duplicate_ids_are_not_silently_removed(self):
        row = ranking_metrics(['a', 'a', 'invented'], self.case())
        self.assertEqual(row['precision_at_5'], .2)
        self.assertEqual(row['duplicate_rate'], 1 / 3)
        self.assertEqual(row['invalid_id_rate'], 1 / 3)
        self.assertEqual(row['constraint_violation_rate'], 1 / 3)

    def test_empty_cases_and_contracts(self):
        case = {'request': {'top_k': 5, 'candidates': []}, 'qrels': {}, 'eligible_ids': [],
                'expected': {'returned_count': 0}}
        self.assertFalse(ranking_metrics([], case)['informative_query'])
        self.assertTrue(all(contract_checks({'ranked_ids': [], 'review_ids': [], 'excluded_ids': []}, case).values()))

    def test_retrieval_is_deterministic_and_query_grounded(self):
        corpus = [{'_id': 'a', 'title': 'rare marker', 'text': 'biomedical evidence'},
                  {'_id': 'b', 'title': 'gardening', 'text': 'garden soil'}]
        index = bm25_index(corpus)
        self.assertEqual(bm25_retrieve('rare marker', corpus, index)[0][0]['_id'], 'a')
        self.assertEqual(bm25_retrieve('notincorpus', corpus, index), [])

    def test_paired_bootstrap_requires_matching_cases(self):
        a = [{'case_id': 'x', 'ndcg_at_5': 1}, {'case_id': 'y', 'ndcg_at_5': .5}]
        b = [{'case_id': 'x', 'ndcg_at_5': .5}, {'case_id': 'y', 'ndcg_at_5': .5}]
        result = paired_bootstrap(a, b)
        self.assertEqual(result['mean_delta_a_minus_b'], .25)
        self.assertEqual(result, paired_bootstrap(a, b))
        with self.assertRaises(ValidationError):
            paired_bootstrap(a, b[:1])

    def test_first_result_accepts_equivalent_duplicate_representative(self):
        case={'request':{'top_k':5,'candidates':[{'id':'a'},{'id':'alias'}]},
              'qrels':{'a':3,'alias':3},'eligible_ids':['a','alias'],
              'duplicate_groups':[['a','alias']],'expected':{'first_id':'a'}}
        self.assertTrue(contract_checks({'ranked_ids':['alias'],'review_ids':[],'excluded_ids':[]},case)['first_id'])


if __name__ == '__main__':
    unittest.main()
