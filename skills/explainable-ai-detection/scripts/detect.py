"""Private extraction step, launched inside the verified CPU environment."""

import gzip
import json
import os
import sys
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')

import torch
from detectorscope import AuditableDetector

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
TAUS = ('0.60', '0.65', '0.70', '0.75', '0.85')


def extract(model, text, lang):
  torch.set_num_threads(min(os.cpu_count() or 1, 4))
  torch.set_num_interop_threads(1)
  detector = AuditableDetector.from_pretrained(model, local_files_only=True)
  if detector.extractor.device != 'cpu':
    sys.exit('Expected a CPU model.')
  encoding = detector.extractor.tokenizer(text, truncation=False, return_offsets_mapping=True)
  offsets = encoding['offset_mapping']
  if len(offsets) > 1024:
    sys.exit(f'{len(offsets)} tokens including <bos> exceed the 1,024 limit. '
             'Agree on sections of at most 1,023 passage tokens before splitting.')
  with gzip.open(ASSETS / 'zh.json.gz', 'rt', encoding='utf-8') as stream:
    translations = json.load(stream)
  if set(translations) != set(map(str, detector.feature_table)):
    sys.exit('Translation IDs do not match this model revision.')

  doc = detector.extract(text)
  if len(doc.tokens) != len(offsets):
    sys.exit('Tokenizer offsets do not match the extraction. No report produced.')
  heads, features = {}, {}
  for tau in TAUS:
    detection = detector.explain(doc, detector.load_head('logreg', float(tau)))
    # Upstream sorts by absolute contribution. Preserve order within each side.
    head = {'logit': detection.logit, 'ai': {}, 'human': {}}
    for feature in detection.features:
      fid = str(feature.id)
      # A feature without a description or a source span cannot be reviewed.
      # Leave its contribution in the original logit and out of both queues.
      if not feature.description or not feature.highlights:
        continue
      if fid not in features:
        hits = sorted(feature.highlights, key=lambda hit: -hit[1])
        spans = [offsets[i] for i, _ in hits if offsets[i][0] < offsets[i][1]]
        if not spans:
          continue
        features[fid] = {
            'description': feature.description,
            'title': translations[fid][0] if lang == 'zh' else feature.description,
            'spans': spans[:3],
        }
      head['ai' if feature.importance > 0 else 'human'][fid] = feature.importance
    if head['ai'] or head['human']:
      heads[tau] = head
  if not features:
    sys.exit('No evidence to review. Provide a longer English passage.')
  return {'text': text, 'tokens': len(offsets), 'lang': lang, 'heads': heads,
          'features': features, 'grades': {}}


if __name__ == '__main__':
  model, source, directory, language = sys.argv[1:]
  try:
    passage = Path(source).read_bytes().decode('utf-8-sig')
  except UnicodeDecodeError:
    sys.exit('Extract plain UTF-8 text before running detection.')
  if not passage.strip() or len(passage) > 100000:
    sys.exit('Provide a non-empty English passage of at most 1,023 tokens.')
  state = extract(model, passage, language)
  job = Path(directory)
  job.mkdir(mode=0o700, parents=True)
  (job / 'state.json').write_text(json.dumps(state, allow_nan=False), encoding='utf-8')
  print('Review required:', job)
