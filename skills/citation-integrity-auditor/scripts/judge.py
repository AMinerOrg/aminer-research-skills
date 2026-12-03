# -*- coding: utf-8 -*-
"""判定引擎：把「候选记录 + 查询状态」转成三态结论与可解释理由。

核心立场（本 skill 的方法论）：
1. 查不到 ≠ 不存在。索引未命中只降级为 NEEDS_REVIEW，绝不直接判假。
2. 判假需要正向证据：标题高度相似但作者全不同（作者调包）、占位符、
   DOI 校验失败、年份不可能。
3. 覆盖边界优先。数据集/软件/标准/机构页面天然不在学术索引里，
   命中这些 URL 时一律不算假。
4. 输出连续分 + 三态，让使用者按自己的容忍度设阈值。
"""
from __future__ import annotations

import datetime as _dt

from normalize import (
    title_similarity, author_overlap, detect_garbled, has_placeholder,
    coverage_kind, doi_format_ok, arxiv_id_ok,
)

# 状态常量
VERIFIED = 'VERIFIED'            # 多源确认
LIKELY_REAL = 'LIKELY_REAL'      # 高度可能真实，证据略弱
NEEDS_REVIEW = 'NEEDS_REVIEW'    # 无法判定，需人工/换源复核
LIKELY_FAKE = 'LIKELY_FAKE'      # 有正向伪造证据
FABRICATED = 'FABRICATED'        # 结构性编造（占位符/非法 DOI）

STATUS_CN = {
    VERIFIED: '已核实',
    LIKELY_REAL: '可能真实',
    NEEDS_REVIEW: '待复核',
    LIKELY_FAKE: '疑似伪造',
    FABRICATED: '结构性编造',
}

COVERAGE_CN = {
    'dataset': '数据集',
    'software': '软件或代码仓库',
    'standard': '标准规范',
    'institutional': '机构或数据平台',
}

# 这些状态在“判假”口径下计为命中
FAKE_STATES = (LIKELY_FAKE, FABRICATED)


class Verdict:
    def __init__(self, status: str, score: float, reasons: list[str],
                 signals: dict, evidence: list[dict], candidates: int = 0):
        self.status = status
        self.score = round(min(max(score, 0.0), 1.0), 3)
        self.reasons = reasons
        self.signals = signals
        self.evidence = evidence
        self.candidates = candidates

    @property
    def is_fake(self) -> bool:
        return self.status in FAKE_STATES

    def to_dict(self) -> dict:
        return {
            'status': self.status,
            'status_cn': STATUS_CN[self.status],
            'score': self.score,
            'reasons': self.reasons,
            'signals': self.signals,
            'evidence': self.evidence,
            'candidates': self.candidates,
        }


def _venue_similar(a: str, b: str) -> bool:
    if not a or not b:
        return False
    sa, sb = set(a.lower().split()), set(b.lower().split())
    if not sa or not sb:
        return False
    return len(sa & sb) / min(len(sa), len(sb)) >= 0.5


def _pick_best(ref, candidates):
    """综合标题、作者与年份挑最佳候选。

    标题相同但年份差异大的记录（同一论文的重复登记、预印本与正式版）会让
    年份信号失真，因此把年份接近度纳入选择，而不是只看标题与作者。
    """
    best, best_key = None, -1.0
    for c in candidates:
        ts = title_similarity(ref.title, c.title)
        ao = author_overlap(ref.authors, c.authors) if (ref.authors and c.authors) else 0.0
        if ref.year and c.year:
            diff = abs(ref.year - c.year)
            ys = 1.0 if diff == 0 else (0.65 if diff == 1 else (0.35 if diff == 2 else 0.0))
        else:
            ys = 0.5
        key = 0.60 * ts + 0.25 * ao + 0.15 * ys
        if key > best_key:
            best, best_key = c, key
    return best


def judge(ref, candidates: list, source_status: dict | None = None,
          current_year: int | None = None) -> Verdict:
    """对单条引用给出判定。纯函数，便于测试。"""
    source_status = source_status or {}
    current_year = current_year or _dt.date.today().year
    reasons: list[str] = []
    signals: dict = {}
    evidence: list[dict] = []

    title = ref.title or ''
    garbled, ghits = detect_garbled(ref.raw or title)
    cov = coverage_kind(ref.url)
    signals.update({
        'garbled': garbled,
        'garbled_hits': ghits,
        'coverage': cov,
        'has_doi': bool(ref.doi),
        'has_arxiv': bool(ref.arxiv),
        'candidates': len(candidates),
    })

    # ---------- 1. 结构性编造：无需检索即可判 ----------
    if has_placeholder(ref.raw) or has_placeholder(title):
        reasons.append('引用中含占位符（如 XXXX / TODO），在正式文献中不可能出现')
        return Verdict(FABRICATED, 0.05, reasons, signals, [], len(candidates))

    if ref.arxiv and not arxiv_id_ok(ref.arxiv):
        # 只记录，不短路：格式异常更可能是元数据错误，不足以单独定罪
        reasons.append(f'arXiv 编号格式不像有效编号：{ref.arxiv}（格式可疑，需人工确认）')
        signals['arxiv_format'] = False

    if ref.doi and not doi_format_ok(ref.doi):
        reasons.append(f'DOI 格式非法（缺少 10.xxxx/ 前缀或后缀被截断）：{ref.doi}')
        signals['doi_format'] = False

    if ref.year and ref.year > current_year + 1:
        reasons.append(f'年份 {ref.year} 超出当前年份，时间上不可能')
        return Verdict(FABRICATED, 0.10, reasons, signals, [], len(candidates))

    # ---------- 2. 检索失败：不可判 ----------
    errors = {k: v for k, v in source_status.items() if str(v).startswith('error')}
    oks = {k: v for k, v in source_status.items() if not str(v).startswith('error')}
    if not candidates and errors and not oks:
        reasons.append('全部数据源查询失败（网络/限流），本次无法判定，请稍后重试')
        for k, v in errors.items():
            reasons.append(f'  · {k}: {v}')
        return Verdict(NEEDS_REVIEW, 0.5, reasons, signals, [], 0)

    # ---------- 3. 无候选：查不到 ≠ 不存在 ----------
    if not candidates:
        if cov:
            reasons.append(f'未在学术索引命中，但链接指向{COVERAGE_CN.get(cov, cov)}（{ref.url}），'
                           '此类资源不在论文索引范围内，不能据此判假')
            return Verdict(NEEDS_REVIEW, 0.5, reasons, signals, [], 0)
        reasons.append('未在任何数据源命中。可能是索引未收录、标题解析偏差或确为编造，需人工确认')
        if errors:
            reasons.append(f'注意：部分数据源查询失败（{", ".join(errors)}），结果不完整')
        return Verdict(NEEDS_REVIEW, 0.5, reasons, signals, [], 0)

    # ---------- 4. 有候选：加权打分 ----------
    best = _pick_best(ref, candidates)
    ts = title_similarity(title, best.title)
    ao = author_overlap(ref.authors, best.authors) if (ref.authors and best.authors) else 0.0
    year_ok = bool(ref.year and best.year and ref.year == best.year)
    year_near = bool(ref.year and best.year and abs(ref.year - best.year) == 1)
    venue_ok = _venue_similar(ref.venue, best.venue)

    # 多源一致性：至少两个源都给出高相似标题
    strong_sources = set()
    for c in candidates:
        if title_similarity(title, c.title) >= 0.85:
            strong_sources.add(c.source)

    score = 0.0
    if ts >= 0.95:
        score += 0.50
    elif ts >= 0.88:
        score += 0.42
    elif ts >= 0.78:
        score += 0.28
    elif ts >= 0.65:
        score += 0.12

    if ao >= 0.75:
        score += 0.22
    elif ao >= 0.50:
        score += 0.15
    elif ao >= 0.25:
        score += 0.07

    if year_ok:
        score += 0.10
    elif year_near:
        score += 0.05
    if venue_ok:
        score += 0.06
    if len(strong_sources) >= 2:
        score += 0.08
    if ref.doi and best.doi and ref.doi.lower().strip() == best.doi.lower().strip():
        score += 0.25

    signals.update({
        'title_sim': round(ts, 3),
        'author_overlap': round(ao, 3),
        'year_match': year_ok,
        'year_near': year_near,
        'venue_match': venue_ok,
        'strong_sources': sorted(strong_sources),
        'best_source': best.source,
        'best_title': best.title,
    })
    evidence = [c.to_dict() for c in candidates[:3]]

    # ---------- 5. 作者调包：标题对得上、作者完全对不上 ----------
    if ts >= 0.85 and ref.authors and best.authors and ao == 0.0:
        reasons.append('标题与已发表论文高度一致，但作者姓氏集合完全不重合——'
                       '疑似作者调包（把真实标题挂到不存在的作者名下）')
        return Verdict(LIKELY_FAKE, min(score, 0.30), reasons, signals, evidence, len(candidates))

    # ---------- 6. 覆盖边界保护 ----------
    if cov and score < 0.62:
        reasons.append(f'链接指向{COVERAGE_CN.get(cov, cov)}，学术索引不覆盖，按覆盖边界规则不判假')
        return Verdict(NEEDS_REVIEW, max(score, 0.45), reasons, signals, evidence, len(candidates))

    # ---------- 7. 状态映射 ----------
    if score >= 0.82:
        status = VERIFIED
        reasons.append('标题、作者、年份在多源上一致，判定为真实存在')
    elif score >= 0.62:
        status = LIKELY_REAL
        reasons.append('主要字段匹配，但存在年份/会议/作者不完全一致，判定为可能真实')
    elif score >= 0.40:
        status = NEEDS_REVIEW
        reasons.append('仅部分字段匹配，证据不足以下结论，建议人工核对原文')
    else:
        # 低分只说明“没找到足够相似的记录”，这是证据缺失而不是伪造证据。
        # 唯一允许据此判假的情形是上面的作者调包（标题高度一致而作者完全不重合）；
        # 其余情况一律降级为待复核，否则索引覆盖不足、单源限流都会被误读成造假。
        status = NEEDS_REVIEW
        if ts >= 0.65:
            reasons.append('找到标题相近的记录，但作者/年份/会议存在实质冲突；'
                           '更像条目元数据有误，需人工核对，暂不判假')
        else:
            reasons.append('检索到的记录与引用描述差异较大，无法确认是否同一文献；'
                           '可能是索引未收录或标题解析偏差，需人工核对，暂不判假')
        signals['raw_score'] = round(score, 3)
        # 分数与状态自洽：待复核不应落在判假区间（<0.40），否则报告前后矛盾。
        # 原始分保留在 raw_score，供需要区分「有多不确定」时查看。
        score = max(score, 0.40)

    if garbled:
        reasons.append(f'引用文本存在编码损坏（{"; ".join(ghits)}），'
                       '匹配失败可能由解析问题而非伪造造成，建议先修复编码再复核')
    if len(strong_sources) >= 2:
        reasons.append(f'多源一致：{", ".join(sorted(strong_sources))}')
    if ref.doi and not signals.get('doi_format', True):
        reasons.append('DOI 格式异常，若该 DOI 无法解析则进一步支持伪造判断')

    return Verdict(status, score, reasons, signals, evidence, len(candidates))


def aggregate(verdicts: list[Verdict]) -> dict:
    """汇总统计。"""
    from collections import Counter
    c = Counter(v.status for v in verdicts)
    total = len(verdicts) or 1
    fake = c[LIKELY_FAKE] + c[FABRICATED]
    return {
        'total': len(verdicts),
        'by_status': dict(c),
        'fake': fake,
        'fake_rate': round(fake / total, 4),
        'needs_review': c[NEEDS_REVIEW],
        'needs_review_rate': round(c[NEEDS_REVIEW] / total, 4),
        'verified': c[VERIFIED] + c[LIKELY_REAL],
        'verified_rate': round((c[VERIFIED] + c[LIKELY_REAL]) / total, 4),
        'mean_score': round(sum(v.score for v in verdicts) / total, 4) if verdicts else 0,
    }
