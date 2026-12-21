"""Offline smoke tests. Run with the installation's venv Python and set
DETECTORSCOPE_MODEL to its model directory. No setup or downloads are performed.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
MODEL = os.environ.get('DETECTORSCOPE_MODEL')
# Four tokens per sentence with the pinned tokenizer, plus one BOS per passage.
PASSAGE = ' The rain fell.' * 256


@unittest.skipUnless(MODEL, 'Set DETECTORSCOPE_MODEL to run CPU inference')
class DetectionTest(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.source = Path(tmp.name) / 'passage.txt'
    self.job = Path(tmp.name) / 'review'

  def detect(self, text):
    self.source.write_text(text, encoding='utf-8')
    return subprocess.run(
        [sys.executable, '-I', SCRIPTS / 'detect.py', MODEL, self.source, self.job, 'en'],
        capture_output=True, encoding='utf-8', env=dict(os.environ, CUDA_VISIBLE_DEVICES=''))

  def test_full_input_reaches_blind_review_with_source_highlights(self):
    result = self.detect(PASSAGE[:-1])
    self.assertEqual(result.returncode, 0, result.stderr)
    state = json.loads((self.job / 'state.json').read_text(encoding='utf-8'))
    self.assertEqual(state['tokens'], 1024)
    self.assertTrue(any(len(f['spans']) > 3 for f in state['features'].values()))
    self.assertTrue(any(f['title'] != f['description'] for f in state['features'].values()))
    batch = json.loads(subprocess.check_output([sys.executable, '-I', SCRIPTS / 'review.py', self.job]))
    self.assertEqual(batch['status'], 'review')
    self.assertEqual(set(batch['choose_tau']), {'0.60', '0.65', '0.70', '0.75', '0.85'})
    self.assertTrue(batch['features'])
    for feature in batch['features'].values():
      self.assertLessEqual(len(feature['peaks']), 3)
      self.assertTrue(feature['description'])
      self.assertRegex(feature['peaks'][0], r'【( The| rain| fell|\.)】')

  def test_one_extra_token_is_rejected_before_upstream_truncation(self):
    result = self.detect(PASSAGE)
    self.assertNotEqual(result.returncode, 0)
    self.assertIn('1025 tokens including <bos>', result.stderr)
    self.assertFalse(self.job.exists())
