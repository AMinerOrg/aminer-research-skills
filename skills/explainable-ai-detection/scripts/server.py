"""Serve the bilingual page with the installed, offline CPU detector."""

import gzip
import hashlib
import json
import os
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')

import torch
import uvicorn
from detectorscope import AuditableDetector
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
MANIFEST = json.loads((ASSETS / 'manifest.json').read_text(encoding='utf-8'))
ROOT = Path(sys.argv[1])
PORT = int(sys.argv[2])
INSTANCE = hashlib.sha256(os.fsencode(ROOT)).hexdigest()
TAUS = (0.7, 0.85, 0.9)
LOCK = threading.Lock()
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost'])


@app.get('/')
@app.post('/draft')
async def index(request: Request):
  page = (ASSETS / 'page.html').read_text(encoding='utf-8')
  if request.method == 'POST':
    # A downloaded example can prefill the editor, never trigger inference.
    if request.headers.get('content-type', '').split(';')[0] != 'application/x-www-form-urlencoded':
      raise HTTPException(415)
    body = await request.body()
    if len(body) > 1_300_000:
      raise HTTPException(413)
    values = parse_qs(body.decode('ascii', errors='replace'))
    draft = {k: values[k][0] for k in ('text', 'lang', 'tau') if k in values}
    page = page.replace('const draft = null;', 'const draft = ' +
                        json.dumps(draft).replace('<', r'\u003c') + ';')
  return HTMLResponse(page, headers={'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY'})


@app.get('/health')
@app.post('/stop')
async def control(request: Request):
  if request.headers.get('x-detectorscope-instance') != INSTANCE or 'origin' in request.headers:
    raise HTTPException(403)
  if request.method == 'POST':
    server.should_exit = True
  return PlainTextResponse('DetectorScope ready')


def describe(fid):
  record = detector.feature_table[fid]['description']
  return [record['terse'], record.get('keywords', ''), *translations[str(fid)]]


def score(text):
  encoding = detector.extractor.tokenizer(text, truncation=False, return_offsets_mapping=True)
  offsets = encoding['offset_mapping']
  if len(offsets) > 1024:
    raise HTTPException(413, len(offsets))
  ex = detector.extract(text)
  scores, thresholds, glossary, activations = {}, {}, {}, {}
  for tau in TAUS:
    head = detector.load_head('logreg', tau)
    detection = detector.explain(ex, head)
    thresholds[str(tau)] = head.threshold
    result = {'p_ai': detection.p_ai, 'logit': detection.logit, 'bias': detection.bias,
              'residual': detection.residual, 'positive': [], 'negative': []}
    for feature in detection.features:
      group = result['positive' if feature.importance > 0 else 'negative']
      group.append({'id': feature.id, 'importance': feature.importance})
      # All three heads score the same extraction. Keep its sparse map once.
      if feature.id in activations:
        continue
      activations[feature.id] = feature.highlights or []
      if feature.id in detector.feature_table:
        glossary[feature.id] = describe(feature.id)
    scores[str(tau)] = result
  return {'model': MANIFEST['repo'], 'revision': MANIFEST['revision'],
          'thresholds': thresholds, 'glossary': glossary,
          'chunks': [{'section': '', 'text': text, 'tokens': len(offsets), 'scores': scores,
                      'offsets': offsets, 'activations': activations}]}


@app.post('/detect')
def detect(payload: dict[str, str], request: Request):
  if request.headers.get('content-type', '').split(';')[0] != 'application/json':
    raise HTTPException(415)
  text = payload.get('text', '')
  if not text.strip():
    raise HTTPException(400)
  if len(text) > 100000:
    raise HTTPException(413)
  # The extractor installs hooks on a shared model for the duration of a call.
  with LOCK:
    return score(text)


if __name__ == '__main__':
  torch.set_num_threads(min(os.cpu_count() or 1, 4))
  torch.set_num_interop_threads(1)
  detector = AuditableDetector.from_pretrained(str(ROOT / 'model'), local_files_only=True)
  if detector.extractor.device != 'cpu':
    raise RuntimeError('Expected a CPU model.')
  with gzip.open(ASSETS / 'zh.json.gz', 'rt', encoding='utf-8') as stream:
    translations = json.load(stream)
  if set(translations) != set(map(str, detector.feature_table)):
    raise RuntimeError('Translation IDs do not match this model revision.')
  sample = score('The library opens at nine. I returned two books on my way to work.')['chunks'][0]
  for result in sample['scores'].values():
    if not 0 <= result['p_ai'] <= 1:
      raise RuntimeError('Invalid smoke-test scores.')
    for feature in result['positive'] + result['negative']:
      if not sample['activations'][feature['id']]:
        raise RuntimeError('Missing token activations in smoke test.')
  server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=PORT, access_log=False))
  server.run()
