"""Show the next blind batch or apply the main agent's decisions and finish the report."""

import argparse
import hashlib
import json
import math
import sys
from html import escape
from itertools import zip_longest
from pathlib import Path
from string import Template

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
SIDES = ('ai', 'human')
TARGET, BATCH, MAX_REJECTED, MAX_REVIEWED = 10, 10, 50, 70


def excerpt(text, span):
  start, end = span
  before = ('…' if start > 72 else '') + text[max(0, start-72):start]
  after = text[end:end+72] + ('…' if end+72 < len(text) else '')
  hit = text[start:end]
  if not hit.strip():
    hit = hit.replace('\n', '↵').replace('\t', '⇥').replace(' ', '␣') or '∅'
  return before, hit, after


def prefix(ranked, grades):
  # A different head's screening pick may be far down this ranking. Count it
  # only when the review reaches it. Pending items reserve one slot each.
  slots = TARGET
  for fid in ranked:
    yield fid
    if fid not in grades or grades[fid][0] in ('A', 'B'):
      slots -= 1
      if not slots:
        break


def batch(state):
  heads, grades = state['heads'], state['grades']
  rejected = sum(g[0] in ('C', 'D') for g in grades.values())
  out = {'reviewed': len(grades), 'rejected': rejected}
  if 'tau' not in state:
    # No logits, weights, labels or competing scores in the selection prompt.
    first = {t: {s: next(iter(h[s]), None) for s in SIDES} for t, h in heads.items()}
    out['choose_tau'] = first
    ids = list(dict.fromkeys(i for pair in first.values() for i in pair.values() if i))
  else:
    queues = []
    confirmed = 0
    for side in SIDES:
      ranked = heads[state['tau']][side]
      pending = []
      for fid in prefix(ranked, grades):
        if fid not in grades:
          pending.append(fid)
        elif grades[fid][0] in ('A', 'B'):
          confirmed += 1
      queues.append(pending)
    ids = [i for pair in zip_longest(*queues) for i in pair if i]
    limit = min(BATCH, MAX_REVIEWED-len(grades), MAX_REJECTED-rejected)
    if limit <= 0 and confirmed < TARGET * len(SIDES):
      return dict(out, status='fallback')
    if not ids:
      return dict(out, status='complete')
    ids = ids[:limit]

  out['features'] = {}
  for fid in ids:
    ft = state['features'][fid]
    samples = [excerpt(state['text'], span) for span in ft['spans']]
    out['features'][fid] = {'description': ft['description'],
                            'peaks': [f'{a}【{word}】{b}' for a, word, b in samples]}
  digest = hashlib.sha256(json.dumps([state['text'], state.get('tau'), out]).encode())
  return dict(out, status='review', batch=digest.hexdigest()[:16])


def submit(state, pending, reply):
  fields = {'batch', 'grades'}
  if 'choose_tau' in pending:
    fields.update(('tau', 'why'))
  if (pending['status'] != 'review' or not isinstance(reply, dict) or set(reply) != fields
      or reply['batch'] != pending['batch'] or not isinstance(reply['grades'], dict)
      or reply['grades'].keys() != pending['features'].keys()):
    raise ValueError('Submit exactly the current batch and its IDs. Resume without --submit.')
  for fid, item in reply['grades'].items():
    if (not isinstance(item, list) or len(item) != 3 or item[0] not in ('A', 'B', 'C', 'D')
        or type(item[1]) is not int or not 1 <= item[1] <= len(pending['features'][fid]['peaks'])
        or not isinstance(item[2], str) or not item[2].strip()):
      raise ValueError(f'Expected [grade A-D, 1-based peak number, reason] for #{fid}.')
  if 'choose_tau' in pending:
    if (not isinstance(reply['tau'], str) or reply['tau'] not in pending['choose_tau']
        or not isinstance(reply['why'], str) or not reply['why'].strip()):
      raise ValueError('Choose a listed tau as a string and explain why.')
    state.update(tau=reply['tau'], why=reply['why'])
  state['grades'].update(reply['grades'])


def render(state, result):
  zh = state['lang'] == 'zh'

  def tr(cn, en):
    return cn if zh else en

  tau, grades = state['tau'], state['grades']
  head = state['heads'][tau]
  fallback = result['status'] == 'fallback'
  kept = {s: [] for s in SIDES}
  removed, hidden = [], 0
  if not fallback:
    for side in SIDES:
      for fid in prefix(head[side], grades):
        weight = head[side][fid]
        grade, location, reason = grades[fid]
        if grade == 'D':
          removed.append((fid, weight, reason))
        elif grade == 'C':
          hidden += 1
        else:
          ft = state['features'][fid]
          span = ft['spans'][location-1]
          left, word, right = map(escape, excerpt(state['text'], span))
          label = tr('直接匹配', 'Direct') if grade == 'A' else tr('上下文匹配', 'Context')
          kept[side].append(
              f'<li><small>#{fid} · {label}</small><b>{weight:+.4f}</b>'
              f'<h3>{escape(ft["title"])}</h3>'
              f'<blockquote>{left}<mark>{word}</mark>{right}</blockquote>'
              f'<p>{escape(reason)}</p></li>')

  def score(z):
    return 100 / (1 + math.exp(-z))

  original = score(head['logit'])
  adjusted = score(head['logit'] - math.fsum(w for _, w, _ in removed))
  result.update(tau=tau, original=round(original, 2), adjusted=round(adjusted, 2),
                removed=len(removed), hidden=hidden, ai=len(kept['ai']), human=len(kept['human']))
  change = result['adjusted'] - result['original']
  if fallback:
    note = tr('复核预算已用完。全部修正已撤销，右侧沿用原始分数，不展示未完成的特征列表。',
              'Review limit reached. All changes were rolled back. The second score repeats the original; partial lists are withheld.')
  else:
    note = tr(f'本档剔除 {len(removed)} 条明显错配的特征，另有 {hidden} 条证据不足，仅隐藏解释。',
              f'Removed {len(removed)} mismatched contributions. Kept the weights of {hidden} inconclusive features while hiding their explanations.')
    if any(len(items) < TARGET for items in kept.values()):
      note += tr('候选用尽时，只列已确认项。', ' Short lists show only supported features.')
  content = ''
  if not fallback:
    content = '<div class="evidence">'
    for side, label in zip(SIDES, (tr('AI 特征', 'AI features'), tr('人工特征', 'Human features'))):
      items = kept[side]
      body = ''.join(items) or '<li>' + tr('没有可确认的特征。', 'No supported features.') + '</li>'
      content += f'<section class="{side}"><h2>{label} · {len(items)}</h2><ol>{body}</ol></section>'
    content += '</div>'
  if removed:
    content += '<section><h2>' + tr('已移除的贡献', 'Removed contributions') + '</h2><ul>'
    for fid, weight, reason in removed:
      title = escape(state['features'][fid]['title'])
      content += f'<li><b>#{fid} · {weight:+.4f}</b> {title}<p>{escape(reason)}</p></li>'
    content += '</ul></section>'
  template = Template((ASSETS / 'report.html').read_text(encoding='utf-8'))
  return template.substitute(
      lang=state['lang'], title=tr('AI 写作特征复核报告', 'AI writing evidence review'),
      status=tr('预算回退', 'Review limit') if fallback else tr('主会话已复核', 'Reviewed in chat'),
      original_label=tr('原始分数', 'Original score'), original=f'{original:.2f}',
      adjusted_label=tr('修正后参考分', 'Adjusted estimate'), adjusted=f'{adjusted:.2f}',
      change=tr('未修正', 'No adjustment') if fallback else tr(f'变化 {change:+.2f} 分', f'Change: {change:+.2f} points'),
      tau=escape(tau), why=escape(state['why']), note=note, content=content,
      count=tr(f'含初筛共复核 {len(grades)} 项', f'{len(grades)} reviewed including screening'),
      limit=tr('同一档位下，分数越高，模型越偏向 AI（0 至 100 分）。修正分未经校准。两者都不能证明作者身份或衡量 AI 撰写占比。',
               'Both scores use the same head. Higher scores (0–100) lean toward AI. The adjustment is uncalibrated. Neither score measures the share of AI-written words or proves authorship.'),
      legend='' if fallback else tr('按影响大小排序。正值提高 AI 分数，负值降低分数，数值是模型内部贡献（logit），不是分数差。高亮标出触发位置，↵ 表示换行。',
                'Ranked by strength. Positive values raise the AI score; negative values lower it. Contributions are logits, not points. Highlights mark activated tokens; ↵ means a line break.'),
      source=tr('检测原文', 'Submitted passage'), text=escape(state['text']),
      tokens=str(state['tokens']) + tr(' 个词元', ' tokens'),
      footer=tr('只读报告 · 如需检测新文本，请在主会话中提交。', 'Read-only report · Submit new text in the main conversation.'))


def unique_fields(pairs):
  fields = dict(pairs)
  if len(fields) != len(pairs):
    raise ValueError('Duplicate JSON field or feature ID. Submit each only once.')
  return fields


def main():
  sys.stdout.reconfigure(encoding='utf-8')
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('job', type=Path)
  parser.add_argument('--submit', type=Path,
                      help='Current review decisions in JSON, or - for stdin')
  args = parser.parse_args()
  path = args.job / 'state.json'
  state = json.loads(path.read_text(encoding='utf-8'))
  result = batch(state)
  if args.submit:
    raw = sys.stdin.buffer.read() if str(args.submit) == '-' else args.submit.read_bytes()
    submit(state, result, json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_fields))
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(state), encoding='utf-8')
    temp.replace(path)
    result = batch(state)
  if result['status'] != 'review':
    report = args.job / 'report.html'
    report.write_text(render(state, result), encoding='utf-8')
    result['report'] = str(report)
  print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
  try:
    main()
  except (OSError, ValueError) as error:
    sys.exit(str(error))
