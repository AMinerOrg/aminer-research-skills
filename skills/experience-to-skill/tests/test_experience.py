import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / 'scripts' / 'experience.py'


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = self.root / 'store'
        self.episode = json.loads((SKILL / 'assets/episode-template.json').read_text(encoding='utf-8'))
        self.rule = json.loads((SKILL / 'assets/rule-template.json').read_text(encoding='utf-8'))
        self.call('init')

    def tearDown(self):
        self.temp.cleanup()

    def call(self, *args, ok=True):
        result = subprocess.run([sys.executable, str(SCRIPT), '--store', str(self.store), *map(str, args)], capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0 if ok else 2, result.stdout + result.stderr)
        return json.loads(result.stdout if ok else result.stderr)

    def file(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        return path

    def record(self, eid=None, success=False, version=None):
        item = copy.deepcopy(self.episode)
        if eid:
            item['id'] = eid
        if success:
            item['outcome'] = 'success'
            item['verification'] = {'passed': True, 'observations': ['Exactly one export exists; contents match input']}
        if version:
            item['scope']['version'] = version
        self.call('record', '--file', self.file(item['id'] + '.json', item))
        return item['id']

    def put(self, rule=None, *extra, ok=True):
        return self.call('put', '--file', self.file('rule.json', rule or self.rule), *extra, ok=ok)

    def query(self, *extra):
        return self.call('query', '--environment', self.rule['scope']['environment'], '--version', 'demo-v1', '--permission', 'export', '--text', '导出超时', *extra)['matches']

    def test_candidate_verification_scope_and_cross_session(self):
        self.record()
        self.put()
        self.assertEqual(self.query(), [])
        self.assertEqual(len(self.query('--include-candidates')), 1)
        self.call('status', self.rule['id'], '--status', 'verified', '--expected-revision', 1, '--reason', 'Check evidence', ok=False)
        good = self.record('validated-002', success=True)
        self.rule['evidence_refs']['supporting'].append(good)
        self.rule['status'] = 'verified'
        self.put(self.rule, '--expected-revision', 1, '--reason', 'Observed verified execution')
        self.assertEqual(self.query()[0]['revision'], 2)
        for args in (
            ['--environment', 'another-project/service', '--version', 'demo-v1', '--permission', 'export'],
            ['--environment', self.rule['scope']['environment'], '--permission', 'export'],
            ['--environment', self.rule['scope']['environment'], '--version', 'wrong', '--permission', 'export'],
            ['--environment', self.rule['scope']['environment'], '--version', 'demo-v1'],
        ):
            self.assertEqual(self.call('query', *args, '--text', 'export timeout')['matches'], [])
        self.assertEqual(self.call('audit')['rules'], 1)
        self.call('init')
        self.assertEqual(self.call('audit')['episodes'], 2)

    def test_conflict_quarantine_resolution_and_history(self):
        good = self.record('support-001', success=True)
        self.rule['evidence_refs']['supporting'] = [good]
        self.rule['status'] = 'verified'
        self.put()
        bad = self.record('contradiction-002', version='demo-v2')
        self.call('status', self.rule['id'], '--status', 'needs-review', '--contradiction', bad, '--expected-revision', 1, '--reason', 'Version changed')
        self.assertEqual(self.query(), [])
        self.assertEqual(self.query('--include-candidates'), [])
        self.call('status', self.rule['id'], '--status', 'verified', '--expected-revision', 2, '--reason', 'No resolution', ok=False)
        current = self.call('show', self.rule['id'])['rule']
        erased = copy.deepcopy(current)
        erased['evidence_refs']['contradicting'] = []
        self.put(erased, '--expected-revision', 2, '--reason', 'Try erase', ok=False)
        current['status'] = 'verified'
        current['resolution'] = [{'episode_id': bad, 'explanation': 'Verified only for demo-v1; v2 excluded', 'validation_refs': [good]}]
        self.put(current, '--expected-revision', 2, '--reason', 'Old validation is insufficient', ok=False)
        new = self.record('validation-003', success=True)
        current['evidence_refs']['supporting'].append(new)
        current['resolution'][0]['validation_refs'] = [new]
        self.put(current, '--expected-revision', 2, '--reason', 'Revalidated v1 boundary')
        self.assertEqual(len(self.call('show', self.rule['id'], '--history')), 3)
        self.assertEqual(len(self.query()), 1)

    def test_missing_evidence_bad_scope_and_stale_revision(self):
        self.put(ok=False)
        self.record()
        self.put()
        self.put(self.rule, '--expected-revision', 0, '--reason', 'Stale writer', ok=False)
        changed = copy.deepcopy(self.rule)
        changed['scope']['version'] = 'v3'
        self.put(changed, '--expected-revision', 1, '--reason', 'Move scope', ok=False)
        self.assertEqual(self.call('audit')['events'], 2)

    def test_duplicate_episode_invalid_success_and_corruption(self):
        path = self.file('episode.json', self.episode)
        self.call('record', '--file', path)
        self.call('record', '--file', path, ok=False)
        bad = copy.deepcopy(self.episode)
        bad['id'] = 'bad-success'
        bad['outcome'] = 'success'
        self.call('record', '--file', self.file('bad.json', bad), ok=False)
        with (self.store / 'events.jsonl').open('ab') as stream:
            stream.write(b'{"type":')
        self.assertIn('incomplete journal', self.call('audit', ok=False)['error'])
        self.call('record', '--file', path, ok=False)

    def test_concurrent_recording(self):
        files = []
        for index in range(6):
            value = copy.deepcopy(self.episode)
            value['id'] = f'concurrent-{index}'
            files.append(self.file(f'parallel-{index}.json', value))
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda path: self.call('record', '--file', path), files))
        self.assertEqual(self.call('audit')['episodes'], 6)

    def test_coverage_is_advice_and_invalid_fallback_is_rejected(self):
        self.record()
        unsafe = copy.deepcopy(self.rule)
        unsafe['coverage']['fallback'] = 'stop-task'
        self.put(unsafe, ok=False)
        self.put()
        output = self.call('query', '--environment', self.rule['scope']['environment'], '--version', 'demo-v1', '--permission', 'export', '--text', 'timeout', '--include-candidates')
        self.assertEqual(output['usage_policy']['uncovered_fallback'], 'general-solving')

    def test_new_verified_rule_requires_coverage(self):
        eid = self.record('new-validation', success=True)
        rule = copy.deepcopy(self.rule)
        rule['status'] = 'verified'
        rule['evidence_refs']['supporting'] = [eid]
        del rule['coverage']
        self.put(rule, ok=False)
        self.assertEqual(self.call('audit')['rules'], 0)

    def test_action_map_resolves_fresh_bindings_and_rejects_wrong_object(self):
        eid = self.record('map-evidence', success=True)
        self.rule['status'] = 'verified'
        self.rule['evidence_refs']['supporting'] = [eid]
        self.rule['action_map'] = [{'state':'ready','operation':'commit','args':{'receipt':'$state.bindings.receipt','label':'$task.label'},'expect':'complete'}]
        self.put()
        task={'environment':self.rule['scope']['environment'],'version':'demo-v1','permissions':['export'],'object_id':'object-new','label':'new-label'}
        state={'environment':task['environment'],'version':'demo-v1','object_id':'object-new','phase':'ready','bindings':{'receipt':'fresh-receipt'}}
        task_file=self.file('task.json',task)
        state_file=self.file('state.json',state)
        result=self.call('next',self.rule['id'],'--state-file',state_file,'--task-file',task_file)
        self.assertEqual(result['params'],{'receipt':'fresh-receipt','label':'new-label'})
        state['object_id']='different-object'
        self.call('next',self.rule['id'],'--state-file',self.file('state.json',state),'--task-file',task_file,ok=False)
        state['object_id']='object-new'
        state['phase']='unseen'
        result=self.call('next',self.rule['id'],'--state-file',self.file('state.json',state),'--task-file',task_file)
        self.assertFalse(result['applicable'])
        compact=self.call('query','--environment',task['environment'],'--version','demo-v1','--permission','export','--text','timeout','--compact')
        self.assertIn('action_map',compact['matches'][0]['rule'])
        self.assertNotIn('observations',compact['matches'][0]['rule'])


class ABTests(unittest.TestCase):
    def run_summary(self, rows, ok=True):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'results.jsonl'
            path.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
            result = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'ab_compare.py'), '--file', str(path)], capture_output=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0 if ok else 2, result.stdout + result.stderr)
            return json.loads(result.stdout if ok else result.stderr)

    def test_pairs_and_invalid_metrics(self):
        rows = [
            {'task_id': 'one', 'arm': 'without', 'success': False, 'tool_calls': 8},
            {'task_id': 'one', 'arm': 'with', 'success': True, 'tool_calls': 3},
            {'task_id': 'two', 'arm': 'without', 'success': True, 'tool_calls': 6},
            {'task_id': 'two', 'arm': 'with', 'success': True, 'tool_calls': 5},
        ]
        result = self.run_summary(rows)
        self.assertEqual(result['completed_difference_with_minus_without'], 1)
        self.assertEqual(result['arms']['without']['mean_tool_calls'], 7)
        self.assertEqual(result['paired_outcomes']['only_with_succeeded'], 1)
        self.run_summary(rows[:-1], ok=False)
        self.run_summary(rows + [rows[0]], ok=False)
        wrong = copy.deepcopy(rows)
        wrong[0]['tool_calls'] = True
        self.run_summary(wrong, ok=False)
        wrong = copy.deepcopy(rows)
        wrong[0]['elapsed_seconds'] = 1
        self.run_summary(wrong, ok=False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
