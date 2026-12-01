import copy
import math
import unittest
from pathlib import Path

from ranker.evaluation import evaluate, metrics, ndcg
from ranker.util import ValidationError
from ranker.validation import load_config, read_json

ROOT = Path(__file__).resolve().parents[1]


class EvaluationTests(unittest.TestCase):
    def test_ndcg_known_cases(self):
        self.assertAlmostEqual(ndcg([3, 2, 0], [3, 2, 0], 3), 1)
        self.assertAlmostEqual(ndcg([0, 3], [3, 0], 2), 1 / math.log2(3))
        self.assertEqual(ndcg([], [], 5), 0)

    def test_precision_recall_mrr_and_unknown_eligibility(self):
        case = {'qrels': {'a': 3, 'b': 1, 'c': 3}, 'eligible_ids': ['a', 'b'],
                'request': {'candidates': []}}
        value = metrics(['c', 'a'], case, 3)
        self.assertAlmostEqual(value['precision_at_k'], 1 / 3)
        self.assertEqual(value['recall_at_k'], .5)
        self.assertEqual(value['mrr_at_k'], .5)
        self.assertEqual(value['constraint_violation_rate'], .5)
        self.assertIsNone(value['domain_diversity'])

    def test_duplicates_cannot_inflate_ndcg_or_recall(self):
        case = {'qrels': {'a': 3, 'alias': 3}, 'eligible_ids': ['a', 'alias'],
                'duplicate_groups': [['a', 'alias']], 'request': {'candidates': []}}
        value = metrics(['a', 'alias'], case, 2)
        self.assertEqual(value['ndcg_at_k'], 1)
        self.assertEqual(value['recall_at_k'], 1)
        self.assertEqual(value['precision_at_k'], .5)
        self.assertEqual(value['duplicate_rate'], .5)

    def test_harness_runs_all_ablations_and_checks_stability(self):
        data = read_json(ROOT / 'evaluation/synthetic-dataset.json')
        data['cases'] = data['cases'][:1]
        report = evaluate(data, load_config(), k=3, repeats=2)
        self.assertEqual(len(report['summary']), 7)
        self.assertEqual(report['summary']['adaptive']['repeat_output_agreement'], 1)
        self.assertEqual(report['summary']['adaptive']['constraint_violation_rate'], 0)
        self.assertGreater(report['summary']['raw_order']['constraint_violation_rate'], 0)
        self.assertTrue(report['per_case'][4]['used_agent_proposal'])

    def test_incomplete_or_inconsistent_labels_fail(self):
        data = read_json(ROOT / 'evaluation/synthetic-dataset.json')
        data['cases'] = data['cases'][:1]
        del data['cases'][0]['qrels']['a']
        with self.assertRaises(ValidationError):
            evaluate(data, load_config())

    def test_duplicate_qrels_must_be_consistent(self):
        data = read_json(ROOT / 'evaluation/synthetic-dataset.json')
        data['cases'] = data['cases'][:1]
        data['cases'][0]['qrels']['a-mirror'] = 0
        with self.assertRaises(ValidationError):
            evaluate(data, load_config())


if __name__ == '__main__':
    unittest.main()
