"""Exercise the review CLI without downloading a model."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/review.py'


class ReviewTest(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.job = Path(tmp.name)
    self.report = self.job / 'report.html'

  def start(self, ai, human, other=None):
    heads = {'0.65': {'ai': ai, 'human': human, 'logit': 0}}
    if other:
      heads['0.85'] = other
    features = {i: {'spans': [[0, 1], [2, 3]], 'description': 'letter', 'title': f'Title {i}'}
                for head in heads.values() for side in ('ai', 'human') for i in head[side]}
    state = {'lang': 'en', 'text': 'A B <script>', 'tokens': 4, 'heads': heads,
             'features': features, 'grades': {}}
    (self.job / 'state.json').write_text(json.dumps(state), encoding='utf-8')
    return self.review()

  def review(self, reply=None, invalid=False):
    cmd = [sys.executable, '-I', str(SCRIPT), str(self.job)]
    if reply is not None:
      cmd.extend(['--submit', '-'])
    data = reply if isinstance(reply, str) else json.dumps(reply)
    run = subprocess.run(cmd, input=data, capture_output=True, encoding='utf-8')
    if invalid:
      self.assertNotEqual(run.returncode, 0)
      self.assertFalse(self.report.exists())
      return
    self.assertEqual(run.returncode, 0, run.stderr)
    result = json.loads(run.stdout)
    if result['status'] == 'review':
      self.assertFalse(self.report.exists())
      self.assertNotRegex(run.stdout, 'logit|original|adjusted|importance')
      self.assertLessEqual(len(result['features']), 10)
    return result

  def decisions(self, batch, grade='A'):
    grades = {i: [grade, 2, 'B <button>'] for i in batch['features']}
    reply = {'batch': batch['batch'], 'grades': grades}
    if 'choose_tau' in batch:
      reply.update(tau='0.65', why='Supports both sides.')
    return reply

  def test_signed_removal_and_short_lists(self):
    first = self.start({'1': 1, '2': 0.8, '3': 0.5}, {'4': -2})
    pending = self.review(self.decisions(first, 'D'))
    reply = self.decisions(pending, 'B')
    reply['grades']['2'][0] = 'C'
    result = self.review(reply)
    self.assertEqual(result['status'], 'complete')
    # Removing +1 and -2 leaves log-odds of +1. The ambiguous +0.8 stays.
    self.assertEqual((result['original'], result['adjusted']), (50, 73.11))
    self.assertEqual((result['ai'], result['human'], result['hidden']), (1, 0, 1))
    html = self.report.read_text(encoding='utf-8')
    self.assertIn('<mark>B</mark>', html)
    self.assertNotIn('Title 2', html)
    self.assertNotRegex(html, r'<(script|button|input|form|textarea|select|a)\b')
    self.assertIn('&lt;script&gt;', html)
    self.assertEqual(self.review(), result)

  def test_resume_and_reject_skipped_replayed_or_changed_batches(self):
    first = self.start({'1': 1, '2': 0.5}, {'3': -1})
    reply = self.decisions(first)
    for change in ({'batch': 'stale'}, {'grades': {}}, {'tau': '0.90'}):
      self.review(reply | change, invalid=True)
    self.review(json.dumps(reply).replace('"1":', '"1": [], "1":'), invalid=True)
    self.assertEqual(first, self.review())
    second = self.review(reply)
    self.review(reply, invalid=True)
    self.review(self.decisions(second) | {'tau': '0.85'}, invalid=True)
    bad = self.decisions(second)
    bad['grades']['2'][1] = 3
    self.review(bad, invalid=True)
    self.assertEqual(second, self.review())

  def test_screening_does_not_displace_top_ten_or_adjust_the_tail(self):
    other = {'logit': 10, 'ai': {'12': 2}, 'human': {'13': -3}}
    first = self.start({str(i): 1/i for i in range(1, 14)}, {}, other)
    reply = self.decisions(first)
    reply['grades']['13'][0] = 'D'
    pending = self.review(reply)
    self.assertEqual(list(pending['features']), list(map(str, range(2, 11))))
    result = self.review(self.decisions(pending))
    self.assertEqual((result['ai'], result['removed'], result['adjusted']), (10, 0, 50))

  def test_shared_rejection_limit_rolls_back_both_sides(self):
    pending = self.start({str(i): 1 for i in range(500)}, {str(i): -0.5 for i in range(500, 1000)})
    for _ in range(6):
      pending = self.review(self.decisions(pending, 'D'))
    self.assertEqual((pending['status'], pending['reviewed'], pending['rejected']), ('fallback', 50, 50))
    self.assertEqual((pending['original'], pending['adjusted']), (50, 50))
    self.assertNotIn('<mark>', self.report.read_text(encoding='utf-8'))

  def test_unique_review_cap_includes_other_heads(self):
    other = {'ai': {'201': 1}, 'human': {'202': -1}, 'logit': 2}
    pending = self.start({str(i): 1 for i in range(100)}, {str(i): -1 for i in range(100, 200)}, other)
    while pending['status'] == 'review':
      reply = self.decisions(pending)
      for fid, grade in reply['grades'].items():
        if int(fid) < 49:
          grade[0] = 'D'
      pending = self.review(reply)
      self.assertLessEqual(pending['reviewed'], 70)
    self.assertEqual((pending['status'], pending['reviewed'], pending['rejected']), ('fallback', 70, 49))
