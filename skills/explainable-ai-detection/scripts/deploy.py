"""Check, install or run a single local CPU extraction for review."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / 'assets'
MANIFEST = json.loads((ASSETS / 'manifest.json').read_text(encoding='utf-8'))
RECORD = Path.home() / '.detectorscope-cpu.json'
REQUIREMENTS = SKILL / 'requirements.txt'
INSTALL_DEFAULTS = ['torch==2.8.0', 'transformers==4.57.6', 'huggingface-hub==0.36.2']
GIB = 1024**3


def installation(explicit):
  saved = {}
  if RECORD.is_file():
    try:
      saved = json.loads(RECORD.read_text(encoding='utf-8'))
      previous = Path(saved['root'])
    except (KeyError, ValueError, TypeError):
      if not explicit:
        sys.exit(f'Invalid installation record {RECORD}. Specify the existing directory with --root.')
      return explicit.expanduser().resolve(), None
    if not explicit:
      if not previous.is_absolute() or not recognized(previous):
        sys.exit(f'Saved installation unavailable: {previous}. Reconnect it or specify --root. No download started.')
      return previous, saved.get('verified')
  if explicit:
    root = explicit.expanduser().resolve()
    return root, saved.get('verified') if saved.get('root') == str(root) else None
  desktop = Path.home() / 'Desktop/DetectorScope-CPU'
  default = Path.home() / 'DetectorScope-CPU'
  return (desktop if recognized(desktop) else default).resolve(), None


def recognized(root):
  return (root / '.detectorscope').is_file() or (root / 'model-manifest.json').is_file()


def fingerprint(root):
  # Rehash the model if the manifest or any file's identity or metadata changed.
  digest = hashlib.sha256(json.dumps(MANIFEST, sort_keys=True).encode())
  for item in MANIFEST['files']:
    stat = (root / 'model' / item['path']).stat()
    digest.update(str((stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)).encode())
  return digest.hexdigest()


def remember(root, verified):
  with tempfile.NamedTemporaryFile(dir=RECORD.parent, mode='w', encoding='utf-8', delete=False) as f:
    json.dump({'root': str(root), 'verified': verified}, f)
  Path(f.name).replace(RECORD)


def memory_gib():
  if sys.platform == 'win32':
    import ctypes
    size = ctypes.c_ulonglong()
    if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(size)):
      return size.value / 1024**2
    return None
  if sys.platform == 'darwin':
    return int(subprocess.check_output(['sysctl', '-n', 'hw.memsize'])) / GIB
  return os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / GIB


def check_dependencies():
  from importlib.metadata import PackageNotFoundError, version
  if sys.prefix == sys.base_prefix or not (3, 10) <= sys.version_info[:2] <= (3, 12):
    sys.exit('Expected an isolated Python 3.10 to 3.12 environment.')
  print('venv Python:', platform.python_version())
  try:
    from packaging.requirements import Requirement
  except ImportError:
    print('Missing dependency: packaging')
    sys.exit(2)
  for line in REQUIREMENTS.read_text(encoding='utf-8').splitlines():
    if not line.strip() or line.lstrip().startswith('#'):
      continue
    spec = Requirement(line)
    # The pinned source archive has no version specifier in its URL requirement.
    if spec.name == 'detectorscope':
      spec = Requirement('detectorscope==0.0.1')
    try:
      if version(spec.name) in spec.specifier:
        continue
    except PackageNotFoundError:
      pass
    print('Missing or incompatible dependency:', spec)
    sys.exit(2)


def check(root, python):
  if not python.is_file() and not (3, 10) <= sys.version_info[:2] <= (3, 12):
    probe = 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 12))'
    for name in ('python3.11', 'python3.10', 'python3.12'):
      candidate = shutil.which(name)
      if candidate and subprocess.call([candidate, '-I', '-c', probe]) == 0:
        sys.exit(subprocess.call([candidate, '-I', '-u', *sys.argv]))
    sys.exit('Run with 64-bit Python 3.10, 3.11 or 3.12.')
  host = (platform.system(), platform.machine().lower())
  print(*host, 'Launcher Python', platform.python_version(), 'CPU cores:', os.cpu_count())
  if sys.maxsize <= 2**32 or host not in {
      ('Darwin', 'arm64'), ('Windows', 'amd64'), ('Linux', 'x86_64')}:
    sys.exit('Use Apple Silicon, Linux x86-64 or Windows x64 with native Python.')
  for file in ('assets/zh.json.gz', 'assets/report.html', 'assets/report.js', 'scripts/detect.py',
               'scripts/review.py', 'requirements.txt'):
    if not (SKILL / file).is_file():
      sys.exit(f'Missing {file}. Install the complete skill folder before downloading the model.')
  mem = memory_gib()
  print('RAM:', f'{mem:.1f} GiB' if mem else 'unknown', 'Target:', root)
  if mem and mem < 14:
    sys.exit('Insufficient RAM for the full model. Use a machine with 24 GiB or more.')
  if not mem or mem < 22:
    print('Limited or unknown RAM: close heavy applications before starting.')
  previous = root / 'model-manifest.json'
  if previous.is_file():
    try:
      existing = json.loads(previous.read_text(encoding='utf-8'))
    except ValueError:
      sys.exit(f'Invalid model manifest: {previous}. Check the installation before continuing.')
    if existing != MANIFEST:
      sys.exit('Existing model manifest differs from this skill. Check the version before continuing.')
  if root.exists() and (not root.is_dir() or (
      any(root.iterdir()) and not recognized(root))):
    sys.exit('Unrecognized target. Select an empty directory with --root.')
  deps_ready = False
  if python.is_file():
    config = root / '.venv/pyvenv.cfg'
    if not config.is_file() or 'include-system-site-packages = false' not in config.read_text().lower():
      sys.exit('The existing venv is not isolated. Check the installation directory.')
    status = subprocess.call([str(python), '-I', str(Path(__file__).resolve()), '_deps'])
    if status not in (0, 2):
      sys.exit('Could not check the existing venv. Check the Python installation.')
    deps_ready = status == 0
  missing = []
  for item in MANIFEST['files']:
    path = root / 'model' / item['path']
    if not path.is_file():
      missing.append(item)
    elif path.stat().st_size != item['size']:
      sys.exit(f'Incorrect model file size: {path}. Check the installation before repair.')
  if deps_ready and not missing:
    print('READY: reuse the local venv and model offline.')
    return False, False
  parent = next(p for p in [root, *root.parents] if p.exists())
  free = shutil.disk_usage(parent).free
  size = sum(f['size'] for f in missing)
  print(f'Free: {free / GIB:.1f} GiB. Missing model files: {len(missing)} ({size / 1e9:.2f} GB).')
  if free < size + (1 if python.exists() else 5) * GIB:
    sys.exit('Free more disk space or choose another --root.')
  if not os.access(parent, os.W_OK):
    sys.exit(f'Choose a writable installation folder instead of {parent}.')
  print('INCOMPLETE:' if recognized(root) else 'NEW:',
        'setup required. Model terms: https://ai.google.dev/gemma/terms')
  return not deps_ready, bool(missing)


def environment(root):
  env = os.environ.copy()
  for key in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'CONDA_PREFIX',
              'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER', 'HF_HUB_OFFLINE'):
    env.pop(key, None)
  env.update(PYTHONNOUSERSITE='1', CUDA_VISIBLE_DEVICES='', HF_HOME=str(root / 'cache/huggingface'),
             HF_HUB_DISABLE_TELEMETRY='1', HF_HUB_DISABLE_XET='1',
             TORCH_HOME=str(root / 'cache/torch'), XDG_CACHE_HOME=str(root / 'cache/xdg'),
             TMPDIR=str(root / 'tmp'), TEMP=str(root / 'tmp'), TMP=str(root / 'tmp'),
             OMP_NUM_THREADS='4', MKL_NUM_THREADS='4', TOKENIZERS_PARALLELISM='false')
  return env


def install(root, python, env):
  if not python.exists():
    venv.create(root / '.venv', with_pip=True)
  run = [str(python), '-I']
  pip = run + ['-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir',
               'install', '--no-input']
  if sys.platform != 'darwin':
    subprocess.run(pip + ['--index-url', 'https://download.pytorch.org/whl/cpu', INSTALL_DEFAULTS[0]],
                   check=True, env=env)
  subprocess.run(pip + INSTALL_DEFAULTS + ['-r', str(REQUIREMENTS)], check=True, env=env)
  subprocess.run(run + ['-m', 'pip', 'check'], check=True, env=env)


def download(root):
  from huggingface_hub import hf_hub_download
  model = root / 'model'
  for item in MANIFEST['files']:
    path = model / item['path']
    if not path.is_file():
      print('Downloading', item['path'], flush=True)
      hf_hub_download(MANIFEST['repo'], item['path'], revision=MANIFEST['revision'],
                      local_dir=model, token=False)


def verify(root):
  for item in MANIFEST['files']:
    path = root / 'model' / item['path']
    if 'lfs' in item:
      digest, expected = hashlib.sha256(), item['lfs']['oid']
    else:
      digest = hashlib.sha1(f"blob {item['size']}\0".encode())
      expected = item['oid']
    with path.open('rb') as f:
      for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
        digest.update(block)
    if digest.hexdigest() != expected or path.stat().st_size != item['size']:
      sys.exit(f'Model verification failed. Move {path} aside and run setup again.')
  print('Verified', len(MANIFEST['files']), 'files at', MANIFEST['revision'])


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('action', metavar='{check,setup,analyze}',
                      choices=['check', 'setup', 'analyze', '_deps', '_download'])
  parser.add_argument('--root', type=Path, help='Override the remembered installation directory')
  parser.add_argument('--input', type=Path, help='UTF-8 passage for analysis')
  parser.add_argument('--job', type=Path, help='New private review directory')
  parser.add_argument('--lang', choices=['en', 'zh'], default='en', help='Initial report language')
  args = parser.parse_args()
  if args.action == '_deps':
    check_dependencies()
    return
  root, saved = installation(args.root)
  python = root / '.venv' / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
  if args.action == '_download':
    download(root)
    return
  if args.action == 'analyze':
    if not args.input or not args.input.is_file() or not args.job or args.job.exists():
      parser.error('Provide --input FILE and --job NEW_DIRECTORY. Resume existing jobs with review.py.')
  need_deps, need_model = check(root, python)
  if args.action == 'check':
    return
  env = environment(root)
  if need_deps or need_model:
    if args.action != 'setup':
      sys.exit('Analysis is offline. Confirm the installation path before running setup.')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    (root / '.detectorscope').touch()
    for folder in ('tmp', 'cache'):
      (root / folder).mkdir(exist_ok=True)
    if need_deps:
      install(root, python, env)
    if need_model:
      subprocess.run([str(python), '-I', str(Path(__file__).resolve()), '_download', '--root', str(root)],
                     check=True, env=env)
  current = fingerprint(root)
  if current != saved:
    verify(root)
    remember(root, current)
  if args.action == 'analyze':
    command = [str(python), '-I', str(SKILL / 'scripts/detect.py'), str(root / 'model'),
               str(args.input.resolve()), str(args.job.resolve()), args.lang]
    sys.exit(subprocess.call(command, env=env))
  print('CPU installation ready:', root)


if __name__ == '__main__':
  main()
