import json
import unittest
from pathlib import Path

from ranker.benchmark import ranking_metrics

ROOT=Path(__file__).resolve().parents[1]/'evaluation/benchmark-10'


class BenchmarkArtifactTests(unittest.TestCase):
    def setUp(self):
        self.dataset=json.loads((ROOT/'dataset.json').read_text(encoding='utf-8'))

    def test_ten_frozen_inputs_and_both_actual_outputs_exist(self):
        self.assertEqual(len(self.dataset['cases']),10)
        for case in self.dataset['cases']:
            self.assertEqual(json.loads((ROOT/'inputs'/f'{case["id"]}.json').read_text(encoding='utf-8')),case['request'])
            self.assertTrue((ROOT/'semantic-outputs'/f'{case["id"]}.json').exists())
            self.assertTrue((ROOT/'codex-plus-skill'/f'{case["id"]}.json').exists())
            self.assertTrue((ROOT/'bare-codex'/f'{case["id"]}.json').exists())

    def test_ten_functional_cases_have_explicit_author_label_provenance(self):
        self.assertEqual({case['group'] for case in self.dataset['cases']},{'functional'})
        self.assertTrue({'s16-false-value','s20-timezones','s21-domain'} <= {case['id'] for case in self.dataset['cases']})
        for case in self.dataset['cases']:
            self.assertIn('author_constructed',case['label_provenance'])
            self.assertNotIn('official_query_id',case)
            self.assertEqual(set(case['qrels']),{item['id'] for item in case['request']['candidates']})
            self.assertTrue(set(case['eligible_ids']) <= set(case['qrels']))

    def test_report_metrics_match_saved_predictions(self):
        report=json.loads((ROOT/'semantic-comparison.json').read_text(encoding='utf-8'))
        for case in self.dataset['cases']:
            for method,directory,key in [('codex_plus_skill','semantic-outputs','ranked_results'),('bare_codex','bare-codex','ranked_ids')]:
                response=json.loads((ROOT/directory/f'{case["id"]}.json').read_text(encoding='utf-8'))
                ids=[item['id'] for item in response[key]] if key=='ranked_results' else response[key]
                row=next(row for row in report['per_case'] if row['case_id']==case['id'] and row['method']==method)
                expected=ranking_metrics(ids,case)
                for metric,value in expected.items():
                    self.assertEqual(row[metric],value)

    def test_model_prompts_contain_requests_but_not_evaluation_labels(self):
        for case in self.dataset['cases']:
            for condition in ('bare-codex','codex-plus-skill'):
                prompt=json.loads((ROOT/condition/'prompt-records.json').read_text(encoding='utf-8'))[case['id']]
                submitted=json.loads(prompt.split('REQUEST:\n',1)[1])
                self.assertEqual(submitted,case['request'])
                self.assertNotIn('qrels',submitted)
                self.assertNotIn('eligible_ids',submitted)
                self.assertNotIn('expected',submitted)


if __name__=='__main__':
    unittest.main()
