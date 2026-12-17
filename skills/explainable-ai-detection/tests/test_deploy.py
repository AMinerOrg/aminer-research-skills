"""Exercise deployment across independent launches without a network or a model."""

import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/deploy.py'


class DeploymentTest(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.home = Path(tmp.name).resolve()
    self.root = self.home / 'custom path'
    self.record = self.home / '.detectorscope-cpu.json'
    self.model = self.root / 'model/weights'
    self.model.parent.mkdir(parents=True)
    self.model.write_bytes(b'abc')
    (self.root / '.detectorscope').touch()
    python = self.root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    python.parent.mkdir(parents=True)
    python.touch()
    (self.root / '.venv/pyvenv.cfg').write_text('include-system-site-packages = false')
    self.analyze = ['analyze', '--input', str(SCRIPT), '--job', str(self.home / 'job')]

  def launch(self, *args, deps=0):
    # Reload the launcher each time. Only files under the temporary home persist.
    spec = importlib.util.spec_from_file_location('deploy', SCRIPT)
    launcher = importlib.util.module_from_spec(spec)
    with patch.object(Path, 'home', return_value=self.home):
      spec.loader.exec_module(launcher)
      launcher.MANIFEST = {'revision': 'test', 'files': [
          {'path': 'weights', 'size': 3, 'lfs': {'oid': hashlib.sha256(b'abc').hexdigest()}}]}
      with (patch.object(sys, 'argv', [str(SCRIPT), *args]),
            patch.object(launcher, 'memory_gib', return_value=24),
            patch.object(launcher.shutil, 'disk_usage', return_value=SimpleNamespace(free=25 * 1024**3)),
            patch.object(launcher.subprocess, 'call', side_effect=[deps, 0]) as calls,
            patch.object(launcher.subprocess, 'run', side_effect=AssertionError('unexpected install or download')),
            patch.object(launcher.venv, 'create', side_effect=AssertionError('unexpected venv creation'))):
        try:
          launcher.main()
        except SystemExit as error:
          if error.code != 0:
            raise
        return [c.args[0] for c in calls.call_args_list]

  def test_reuse_custom_root_and_revalidate_changed_model(self):
    self.launch('check', '--root', str(self.root))
    self.assertFalse(self.record.exists())
    self.launch('setup', '--root', str(self.root))
    self.assertEqual(json.loads(self.record.read_text())['root'], str(self.root))
    self.assertEqual(len(self.launch('setup')), 1)
    probe, detect = self.launch(*self.analyze)
    self.assertEqual(probe[-1], '_deps')
    self.assertEqual(detect[3], str(self.model.parent))
    self.model.write_bytes(b'xyz')
    os.utime(self.model, (100, 100))
    with self.assertRaisesRegex(SystemExit, 'verification failed'):
      self.launch(*self.analyze)

  def test_no_silent_reinstall_or_fallback(self):
    self.launch('setup', '--root', str(self.root))
    with self.assertRaisesRegex(SystemExit, 'offline'):
      self.launch(*self.analyze, deps=2)
    self.model.unlink()
    with self.assertRaisesRegex(SystemExit, 'offline'):
      self.launch(*self.analyze)
    self.root.rename(self.home / 'moved')
    with self.assertRaisesRegex(SystemExit, 'unavailable'):
      self.launch('setup')
    self.assertFalse((self.home / 'DetectorScope-CPU').exists())

  def test_invalid_record_does_not_trigger_a_new_installation(self):
    self.record.write_text('{')
    with self.assertRaisesRegex(SystemExit, 'Invalid installation record'):
      self.launch('setup')
    self.launch('setup', '--root', str(self.root))
    self.assertEqual(json.loads(self.record.read_text())['root'], str(self.root))

  def test_legacy_desktop_and_explicit_override(self):
    desktop = self.home / 'Desktop/DetectorScope-CPU'
    desktop.parent.mkdir()
    self.root.rename(desktop)
    self.launch('setup')
    self.assertEqual(json.loads(self.record.read_text())['root'], str(desktop))
    desktop.rename(self.root)
    self.launch('setup', '--root', str(self.root))
    self.assertEqual(self.launch(*self.analyze)[-1][3], str(self.model.parent))
