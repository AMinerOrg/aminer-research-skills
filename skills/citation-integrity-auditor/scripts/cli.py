#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""citation-integrity-auditor CLI

用法：
    python scripts/cli.py check --input refs.bib --out report.md
    python scripts/cli.py check --input refs.txt --json-out result.json --limit 20
    python scripts/cli.py check --input refs.bib --offline --cache .cache
    python scripts/cli.py parse --input refs.bib
    python scripts/cli.py selftest
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sources
from extract import load, Ref
from judge import judge, aggregate, STATUS_CN, FAKE_STATES
from report import render_markdown, render_json, render_console

VERSION = '1.0.0'


def _log(msg: str, quiet: bool = False):
    if not quiet:
        print(msg, file=sys.stderr, flush=True)


def cmd_parse(args) -> int:
    refs = load(args.input)
    print(f'解析到 {len(refs)} 条引用\n')
    for r in refs[: args.limit or len(refs)]:
        print(f'[{r.key}]')
        print(f'  title  : {r.title}')
        print(f'  authors: {", ".join(r.authors)}')
        print(f'  year   : {r.year}')
        print(f'  venue  : {r.venue}')
        print(f'  doi    : {r.doi or "-"}')
        print(f'  url    : {r.url or "-"}')
        print(f'  arxiv  : {r.arxiv or "-"}')
        print()
    return 0


def cmd_check(args) -> int:
    refs = load(args.input)
    if args.limit:
        refs = refs[: args.limit]
    if not refs:
        _log('未解析到任何引用，请检查输入格式（支持 .bib / .txt / .json / .pdf）')
        return 2

    cache_dir = args.cache
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
    sources.set_cache_only(args.offline)
    enabled = [s.strip() for s in args.sources.split(',') if s.strip()]

    _log(f'共 {len(refs)} 条，数据源：{", ".join(enabled)}'
         f'{("（离线，仅用缓存）" if args.offline else "")}')

    rows = []
    for i, ref in enumerate(refs, 1):
        query = sources.build_query(ref)
        if args.no_network:
            candidates, status = [], {'disabled': 'no-network'}
        else:
            candidates, status = sources.query_all(
                query, cache_dir=cache_dir, rows=args.rows,
                enabled=enabled, mailto=args.mailto,
            )
            # DOI 是权威标识：有 DOI 就先直查，标题检索只作补充
            if ref.doi and 'crossref' in enabled:
                try:
                    hit = sources.query_crossref_doi(ref.doi, cache_dir=cache_dir)
                except Exception as e:                       # 直查失败不影响标题检索结果
                    status['crossref_doi'] = f'error: {type(e).__name__}'
                    hit = []
                if hit:
                    status['crossref_doi'] = 'hit'
                    candidates = hit + candidates
                else:
                    status.setdefault('crossref_doi', 'miss')
            # arXiv 编号同理：编号直查远比标题检索可靠
            if ref.arxiv and 'arxiv' in enabled:
                try:
                    hit = sources.query_arxiv_id(ref.arxiv, cache_dir=cache_dir)
                except Exception as e:
                    status['arxiv_id'] = f'error: {type(e).__name__}'
                    hit = []
                if hit:
                    status['arxiv_id'] = 'hit'
                    candidates = hit + candidates
                else:
                    status.setdefault('arxiv_id', 'miss')
        v = judge(ref, candidates, status)
        rows.append({'ref': ref, 'verdict': v, 'source_status': status})
        _log(f'  [{i}/{len(refs)}] {STATUS_CN[v.status]:<6} {v.score:.2f}  '
             f'{(ref.title or ref.raw)[:58]}')

    meta = {
        'input': args.input,
        'sources': enabled,
        'time': dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'version': VERSION,
        'offline': args.offline,
    }

    md = render_markdown(rows, meta)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(md)
        _log(f'\n报告已写入 {args.out}')
    if args.json_out:
        with open(args.json_out, 'w', encoding='utf-8') as f:
            f.write(render_json(rows, meta))
        _log(f'JSON 已写入 {args.json_out}')
    if not args.out and not args.json_out:
        print(render_console(rows))

    agg = aggregate([r['verdict'] for r in rows])
    _log(f'\n完成：伪造 {agg["fake"]} 条，待复核 {agg["needs_review"]} 条，'
         f'真实 {agg["verified"]} 条（共 {agg["total"]} 条）')

    if args.fail_on_fake and agg['fake'] > 0:
        return 1
    return 0


# ---------------- 离线自检 ----------------
SELFTEST_CASES = [
    # (说明, Ref 参数, 候选, 期望状态)
    ('真实论文-多源一致',
     dict(key='t1', title='Attention is all you need', authors=['vaswani'], year=2017,
          venue='NeurIPS'),
     [{'source': 'crossref', 'title': 'Attention is all you need', 'authors': ['vaswani', 'shazeer'],
       'year': 2017, 'venue': 'NeurIPS', 'doi': '10.5555/3295222', 'url': ''}],
     'VERIFIED'),
    ('作者调包-标题对作者错',
     dict(key='t2', title='Attention is all you need', authors=['zhang'], year=2017,
          venue='NeurIPS'),
     [{'source': 'crossref', 'title': 'Attention is all you need', 'authors': ['vaswani', 'shazeer'],
       'year': 2017, 'venue': 'NeurIPS', 'doi': '', 'url': ''}],
     'LIKELY_FAKE'),
    ('占位符-结构性编造',
     dict(key='t3', title='Maskgpt: Uniform denoising diffusion for language',
          raw='Sheng Shi and et al. Maskgpt: Uniform denoising diffusion for language. '
              'arXiv preprint arXiv:2401.XXXX, 2024',
          authors=['shi'], year=2024, venue='arXiv'),
     [],
     'FABRICATED'),
    ('查不到-不得判假',
     dict(key='t4', title='A very obscure regional monograph on local history',
          authors=['unknown'], year=1998, venue=''),
     [],
     'NEEDS_REVIEW'),
    ('数据集链接-覆盖边界',
     dict(key='t5', title='Open Citation Data for Educational Research',
          authors=['weimer'], year=2025, venue='',
          url='https://doi.org/10.5281/zenodo.16325125'),
     [],
     'NEEDS_REVIEW'),
    ('查询全失败-不可判',
     dict(key='t6', title='Some Real Paper Title', authors=['li'], year=2023, venue=''),
     [],
     'NEEDS_REVIEW'),
]


def cmd_selftest(args) -> int:
    ok = 0
    print(f'citation-integrity-auditor v{VERSION} 离线自检\n')
    for i, (desc, kw, cand_dicts, expect) in enumerate(SELFTEST_CASES, 1):
        ref = Ref(**kw)
        cands = [sources.Candidate(**c) for c in cand_dicts]
        if desc.startswith('查询全失败'):
            status = {'crossref': 'error: timeout', 'openalex': 'error: HTTP 429'}
        else:
            status = {'crossref': 'ok' if cand_dicts else 'empty',
                      'openalex': 'ok' if cand_dicts else 'empty'}
        v = judge(ref, cands, status)
        good = v.status == expect
        ok += good
        print(f'{"PASS" if good else "FAIL"}  {i}. {desc}: {v.status}'
              f'（期望 {expect}, 分数 {v.score:.2f}）')
        if not good:
            for r in v.reasons:
                print(f'      · {r}')
    total = len(SELFTEST_CASES)
    print(f'\n{ok}/{total} 通过')
    return 0 if ok == total else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog='citation-integrity-auditor',
        description='引用完整性审计：检测虚构、作者调包、元数据错误，三态输出。',
    )
    p.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    sub = p.add_subparsers(dest='cmd', required=True)

    pc = sub.add_parser('check', help='检测引用并生成报告')
    pc.add_argument('--input', '-i', required=True, help='.bib / .txt / .json / .pdf')
    pc.add_argument('--out', '-o', help='Markdown 报告输出路径')
    pc.add_argument('--json-out', help='JSON 结果输出路径')
    pc.add_argument('--limit', type=int, default=0, help='只处理前 N 条')
    pc.add_argument('--sources', default='crossref,openalex,dblp,arxiv',
                    help='逗号分隔，可选 crossref,openalex,dblp,arxiv')
    pc.add_argument('--rows', type=int, default=3, help='每个源返回候选数')
    pc.add_argument('--cache', default='.citation-cache', help='缓存目录')
    pc.add_argument('--offline', action='store_true', help='只用缓存，不联网')
    pc.add_argument('--no-network', action='store_true', help='完全不查询，仅做结构性检查')
    pc.add_argument('--mailto', default='', help='OpenAlex 礼貌池邮箱（可选）')
    pc.add_argument('--fail-on-fake', action='store_true', help='发现伪造时返回退出码 1')
    pc.set_defaults(func=cmd_check)

    pp = sub.add_parser('parse', help='只解析输入，检查字段抽取是否正确')
    pp.add_argument('--input', '-i', required=True)
    pp.add_argument('--limit', type=int, default=0)
    pp.set_defaults(func=cmd_parse)

    ps = sub.add_parser('selftest', help='离线自检判定逻辑')
    ps.set_defaults(func=cmd_selftest)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
