import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, '-m', 'ranker', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')

    def test_rank_cli_writes_schema_valid_output(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'output.json'
            result = self.run_cli('rank', '--input', 'examples/production-input.json', '--output', str(path))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['ranked_results'][0]['id'], 'a')

    def test_plan_and_context_cli(self):
        for command in ('plan', 'planning-context', 'validate'):
            result = self.run_cli(command, '--input', 'examples/production-input.json')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIsInstance(json.loads(result.stdout), dict)

    def test_error_exit_without_traceback_or_partial_output(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bad.json'
            path.write_text('{"not": "a request"}', encoding='utf-8')
            result = self.run_cli('rank', '--input', str(path))
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)
            self.assertEqual(json.loads(result.stderr)['error'], 'invalid_input_or_io')

    def test_output_cannot_overwrite_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'request.json'
            original = (ROOT / 'examples/minimal-input.json').read_text(encoding='utf-8')
            path.write_text(original, encoding='utf-8')
            result = self.run_cli('rank', '--input', str(path), '--output', str(path))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_skill_launcher_works_from_another_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/rank.py'), 'rank', '--input',
                                     str(ROOT / 'examples/minimal-input.json')], cwd=folder, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)['ranked_results'])


if __name__ == '__main__':
    unittest.main()
