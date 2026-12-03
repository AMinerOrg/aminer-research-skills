# -*- coding: utf-8 -*-
"""报告渲染：Markdown / JSON。"""
from __future__ import annotations

import json

from judge import STATUS_CN, FAKE_STATES, aggregate, NEEDS_REVIEW

RISK_ORDER = {'FABRICATED': 0, 'LIKELY_FAKE': 1, 'NEEDS_REVIEW': 2,
              'LIKELY_REAL': 3, 'VERIFIED': 4}


def _short(s: str, n: int = 160) -> str:
    s = ' '.join((s or '').split())
    return s if len(s) <= n else s[:n] + '…'


def _display_ref(ref) -> str:
    """把 BibTeX 原文换成可读的引用行，避免报告里出现整块 @article{...}。"""
    raw = (ref.raw or '').lstrip()
    if raw.startswith('@'):
        parts = []
        if ref.authors:
            shown = ', '.join(a[:1].upper() + a[1:] for a in ref.authors[:5])
            parts.append(shown + (' 等' if len(ref.authors) > 5 else ''))
        if ref.year:
            parts.append(f'({ref.year})')
        if ref.title:
            parts.append(ref.title)
        if ref.venue:
            parts.append(ref.venue)
        return _short('. '.join(parts), 300) if parts else _short(ref.raw, 200)
    return _short(ref.raw, 400)


def render_markdown(rows: list[dict], meta: dict) -> str:
    """rows 每项：{ref, verdict, source_status}"""
    verdicts = [r['verdict'] for r in rows]
    agg = aggregate(verdicts)
    L = []
    L.append('# 引用完整性审计报告\n')
    L.append(f"- 输入：`{meta.get('input', '')}`")
    L.append(f"- 条目数：{agg['total']}")
    L.append(f"- 数据源：{', '.join(meta.get('sources', []))}")
    L.append(f"- 生成时间：{meta.get('time', '')}")
    L.append(f"- 工具：citation-integrity-auditor v{meta.get('version', '1.0.0')}\n")

    L.append('## 一、结论摘要\n')
    L.append('| 状态 | 条数 | 占比 |\n|---|---:|---:|')
    for st in ('FABRICATED', 'LIKELY_FAKE', 'NEEDS_REVIEW', 'LIKELY_REAL', 'VERIFIED'):
        n = agg['by_status'].get(st, 0)
        pct = f'{n / max(agg["total"], 1) * 100:.1f}%'
        L.append(f'| {STATUS_CN[st]}（{st}） | {n} | {pct} |')
    L.append(f'\n- **判为伪造**：{agg["fake"]} 条（{agg["fake_rate"] * 100:.1f}%）')
    L.append(f'- **需要人工复核**：{agg["needs_review"]} 条（{agg["needs_review_rate"] * 100:.1f}%）')
    L.append(f'- **确认为真实**：{agg["verified"]} 条（{agg["verified_rate"] * 100:.1f}%）\n')
    L.append('> 口径说明：只有「结构性编造」与「疑似伪造」计入判假。'
             '「待复核」不计入判假——查不到不等于不存在。\n')
    L.append('> 分数含义：越接近 1 表示与索引记录的字段一致性越高。'
             '低分配合「待复核」只说明没找到相近记录，不是判假结论；'
             '原始分见 JSON 的 signals.raw_score。\n')

    risky = [r for r in rows if r['verdict'].status in FAKE_STATES]
    if risky:
        L.append('## 二、高风险条目\n')
        L.append('| # | 引用 | 状态 | 分数 | 主要理由 |\n|---:|---|---|---:|---|')
        for i, r in enumerate(risky, 1):
            v = r['verdict']
            L.append(f'| {i} | {_short(r["ref"].title or r["ref"].raw, 70)} | '
                     f'{STATUS_CN[v.status]} | {v.score:.2f} | {_short(v.reasons[0] if v.reasons else "", 60)} |')
        L.append('')

    review = [r for r in rows if r['verdict'].status == NEEDS_REVIEW]
    if review:
        L.append('## 三、待复核条目\n')
        L.append('这些条目没有足够证据下结论，建议人工核对原文或换用其他数据源。\n')
        L.append('| # | 引用 | 分数 | 原因 |\n|---:|---|---:|---|')
        for i, r in enumerate(review, 1):
            v = r['verdict']
            L.append(f'| {i} | {_short(r["ref"].title or r["ref"].raw, 70)} | '
                     f'{v.score:.2f} | {_short(v.reasons[0] if v.reasons else "", 60)} |')
        L.append('')

    L.append('## 四、逐条明细\n')
    ordered = sorted(rows, key=lambda r: RISK_ORDER.get(r['verdict'].status, 9))
    for i, r in enumerate(ordered, 1):
        ref, v = r['ref'], r['verdict']
        L.append(f'### {i}. {ref.key} — {STATUS_CN[v.status]}（{v.score:.2f}）\n')
        L.append(f'- **引用原文**：{_display_ref(ref)}')
        if ref.title:
            L.append(f'- **解析标题**：{_short(ref.title, 200)}')
        if ref.authors:
            L.append(f'- **解析作者**：{", ".join(ref.authors[:8])}')
        if ref.year:
            L.append(f'- **年份**：{ref.year}')
        if ref.doi:
            L.append(f'- **DOI**：{ref.doi}')
        if ref.url:
            L.append(f'- **链接**：{ref.url}')
        L.append(f'- **判定**：{STATUS_CN[v.status]}（{v.status}），置信度 {v.score:.2f}')
        L.append('- **理由**：')
        for reason in v.reasons:
            L.append(f'  - {reason}')
        if v.evidence:
            L.append('- **检索证据**：')
            for e in v.evidence[:2]:
                L.append(f'  - [{e.get("source")}] {_short(e.get("title", ""), 100)}'
                         f'（{e.get("year") or "年份未知"}）'
                         f'{(" DOI: " + e["doi"]) if e.get("doi") else ""}')
        errs = {k: val for k, val in (r.get('source_status') or {}).items() if str(val).startswith('error')}
        if errs:
            L.append(f'- **数据源异常**：{errs}')
        L.append('')

    L.append('## 五、方法与局限\n')
    L.append('判定采用三态加两级的五级输出：结构性编造、疑似伪造、待复核、可能真实、已核实。'
             '判假需要正向证据，索引未命中只降级为待复核。\n')
    L.append('已知局限：\n')
    L.append('1. 依赖公开学术索引，对最新预印本、非英文文献、人文社科专著的覆盖有限。')
    L.append('2. 数据集、软件、标准、机构页面不在论文索引内，已由覆盖边界规则保护，但仍可能漏判。')
    L.append('3. 作者名跨语言转写与姓名缩写会造成匹配偏差，报告中的「待复核」包含这类噪声。')
    L.append('4. 本工具给出的是证据与建议，不替代人工终审。\n')
    return '\n'.join(L)


def render_json(rows: list[dict], meta: dict) -> str:
    verdicts = [r['verdict'] for r in rows]
    payload = {
        'meta': meta,
        'summary': aggregate(verdicts),
        'items': [
            {
                'key': r['ref'].key,
                'raw': r['ref'].raw,
                'parsed': r['ref'].to_dict(),
                'verdict': r['verdict'].to_dict(),
                'source_status': r.get('source_status') or {},
            }
            for r in rows
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_console(rows: list[dict]) -> str:
    """终端简表。"""
    lines = []
    head = f'{"状态":<10}{"分数":>6}  {"引用":<60}'
    lines.append(head)
    lines.append('-' * 80)
    for r in sorted(rows, key=lambda x: RISK_ORDER.get(x['verdict'].status, 9)):
        v = r['verdict']
        lines.append(f'{STATUS_CN[v.status]:<10}{v.score:>6.2f}  '
                     f'{_short(r["ref"].title or r["ref"].raw, 56)}')
    return '\n'.join(lines)
