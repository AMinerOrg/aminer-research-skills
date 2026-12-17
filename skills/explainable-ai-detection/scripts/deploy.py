"""Check, install and start one private DetectorScope CPU service."""

import argparse
import hashlib
import http.client
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import venv
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / 'assets'
MANIFEST = json.loads((ASSETS / 'manifest.json').read_text(encoding='utf-8'))
PORT = 7861
URL = f'http://127.0.0.1:{PORT}'
GIB = 1024**3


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


def service(root, stop=False):
  conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=3)
  instance = hashlib.sha256(os.fsencode(root)).hexdigest()
  try:
    conn.request('POST' if stop else 'GET', '/stop' if stop else '/health',
                 headers={'X-DetectorScope-Instance': instance})
    response = conn.getresponse()
    return response.status == 200 and response.read(100) == b'DetectorScope ready'
  except (OSError, http.client.HTTPException):
    return False
  finally:
    conn.close()


def verify_editor():
  conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=5)
  try:
    conn.request('GET', '/')
    response = conn.getresponse()
    expected = (ASSETS / 'page.html').read_text(encoding='utf-8').encode()
    if response.status != 200 or response.read(len(expected) + 1) != expected:
      sys.exit('Live editor differs from this skill. Save results, then stop and start again.')
  except (OSError, http.client.HTTPException) as error:
    sys.exit(f'Cannot load the local editor: {error}. Check logs/bilingual.log.')
  finally:
    conn.close()


def check(root, python):
  if not (3, 10) <= sys.version_info[:2] <= (3, 12):
    probe = 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 12))'
    for name in ('python3.11', 'python3.10', 'python3.12'):
      candidate = shutil.which(name)
      if candidate and subprocess.call([candidate, '-I', '-c', probe]) == 0:
        sys.exit(subprocess.call([candidate, '-I', '-u', *sys.argv]))
    sys.exit('Run with 64-bit Python 3.10, 3.11 or 3.12.')
  host = (platform.system(), platform.machine().lower())
  print(*host, 'Python', platform.python_version(), 'CPU cores:', os.cpu_count())
  if sys.maxsize <= 2**32 or host not in {
      ('Darwin', 'arm64'), ('Windows', 'amd64'), ('Linux', 'x86_64')}:
    sys.exit('Use Apple Silicon, Linux x86-64 or Windows x64 with native Python.')
  for file in ('assets/zh.json.gz', 'assets/page.html', 'scripts/server.py', 'requirements.txt'):
    if not (SKILL / file).is_file():
      sys.exit(f'Missing {file}. Install the complete skill folder before downloading the model.')
  mem = memory_gib()
  print('RAM:', f'{mem:.1f} GiB' if mem else 'unknown', 'Target:', root)
  if mem and mem < 14:
    sys.exit('Insufficient RAM for the full model. Use a machine with 24 GiB or more.')
  if not mem or mem < 22:
    print('Limited or unknown RAM: close heavy applications before starting.')
  previous = root / 'model-manifest.json'
  existing = (python.is_file() and previous.is_file() and
              json.loads(previous.read_text(encoding='utf-8')) == MANIFEST)
  if root.exists() and (not root.is_dir() or (
      any(root.iterdir()) and not (root / '.detectorscope').is_file() and not existing)):
    sys.exit('Unrecognized target. Select an empty directory with --root.')
  if python.exists() and 'include-system-site-packages = false' not in (
      root / '.venv/pyvenv.cfg').read_text().lower():
    sys.exit('The existing venv is not isolated. Choose an empty --root.')
  missing = sum(f['size'] for f in MANIFEST['files']
                if not (root / 'model' / f['path']).is_file())
  parent = next(p for p in [root, *root.parents] if p.exists())
  free = shutil.disk_usage(parent).free
  print(f'Free: {free / GIB:.1f} GiB. Missing model files: {missing / 1e9:.2f} GB.')
  if free < missing + (1 if python.exists() else 5) * GIB:
    sys.exit('Free more disk space or choose another --root.')
  if not os.access(parent, os.W_OK):
    sys.exit(f'Choose a writable installation folder instead of {parent}.')
  with socket.socket() as sock:
    try:
      sock.bind(('127.0.0.1', PORT))
    except OSError:
      sys.exit(f'Port {PORT} is in use. No process has been stopped.')
  print('Ready for setup. Model terms: https://ai.google.dev/gemma/terms')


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
  deps = ['torch==2.8.0', 'transformers==4.57.6', 'huggingface-hub==0.36.2',
          'fastapi==0.162.5', 'uvicorn==0.54.0']
  pip = run + ['-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir']
  packages = json.loads(subprocess.check_output(pip + ['list', '--format=json'], env=env))
  installed = {p['name'].lower().replace('_', '-') + '==' + p['version'].split('+')[0]
               for p in packages}
  if not installed.issuperset(deps + ['detectorscope==0.0.1']):
    pip = pip + ['install', '--no-input']
    if sys.platform != 'darwin':
      subprocess.run(pip + ['--index-url', 'https://download.pytorch.org/whl/cpu', deps[0]],
                     check=True, env=env)
    subprocess.run(pip + deps + ['-r', str(SKILL / 'requirements.txt')], check=True, env=env)
  subprocess.run(run + ['-m', 'pip', 'check'], check=True, env=env)
  subprocess.run(run + [str(Path(__file__).resolve()), '_model', '--root', str(root)],
                 check=True, env=env)


def prepare_model(root):
  from huggingface_hub import hf_hub_download
  model = root / 'model'
  for item in MANIFEST['files']:
    path = model / item['path']
    if not path.is_file():
      print('Downloading', item['path'], flush=True)
      hf_hub_download(MANIFEST['repo'], item['path'], revision=MANIFEST['revision'],
                      local_dir=model, token=False)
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


def launch(root, python, env):
  log = root / 'logs/bilingual.log'
  with log.open('ab') as output:
    process = subprocess.Popen(
        [str(python), '-I', '-u', str(Path(__file__).with_name('server.py').resolve()),
         str(root), str(PORT)], cwd=root, env=env, stdin=subprocess.DEVNULL,
        stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
  for _ in range(300):
    if process.poll() is not None:
      sys.exit(f'Startup failed. See {log}.')
    if service(root):
      verify_editor()
      print('CPU inference ready:', URL)
      return
    time.sleep(1)
  sys.exit(f'Still starting. Check {log} before retrying.')


def main():
  desktop = Path.home() / 'Desktop/DetectorScope-CPU'
  default = desktop if (desktop / 'model-manifest.json').is_file() else Path.home() / 'DetectorScope-CPU'
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('action', metavar='{check,start,stop}', choices=['check', 'start', 'stop', '_model'])
  parser.add_argument('--root', type=Path, default=default, help='Isolated installation directory')
  args = parser.parse_args()
  root = args.root.expanduser().resolve()
  python = root / '.venv' / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
  if args.action == '_model':
    prepare_model(root)
    return
  if args.action == 'stop':
    if not service(root):
      print('No matching service running. Nothing stopped.')
      return
    if not service(root, stop=True):
      sys.exit('Could not request shutdown.')
    for _ in range(60):
      time.sleep(.5)
      if not service(root):
        print('Stopped:', URL)
        return
    sys.exit('Shutdown pending. Try again later.')
  if service(root):
    verify_editor()
    print('Already running:', URL, 'Target:', root)
    return
  check(root, python)
  if args.action == 'check':
    return
  root.mkdir(mode=0o700, parents=True, exist_ok=True)
  (root / '.detectorscope').touch()
  for folder in ('tmp', 'logs', 'cache'):
    (root / folder).mkdir(exist_ok=True)
  env = environment(root)
  install(root, python, env)
  launch(root, python, env)


if __name__ == '__main__':
  main()
