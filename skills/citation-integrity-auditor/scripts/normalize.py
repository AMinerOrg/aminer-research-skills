# -*- coding: utf-8 -*-
"""文本归一化、编码修复与相似度计算。

设计原则：只做可解释的规范化，不猜测语义。所有函数无第三方依赖。
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# Windows-1252 被误当 Latin-1 解码时的典型产物
MOJIBAKE_MAP = {
    'â€™': "'", 'â€˜': "'", 'â€œ': '"', 'â€\x9d': '"', 'â€"': '—', 'â€“': '–',
    'â€¦': '…', 'Ã©': 'é', 'Ã¨': 'è', 'Ã ': 'à', 'Ã¶': 'ö', 'Ã¼': 'ü',
    'Ã¤': 'ä', 'ÃŸ': 'ß', 'Ã±': 'ñ', 'Ã§': 'ç', 'Å"': 'œ', 'Å¡': 'š',
    'Å¾': 'ž', 'Ä\x8d': 'č', 'Ä‡': 'ć', 'Ã–': 'Ö', 'Ãœ': 'Ü', 'Ã„': 'Ä',
    'Â ': ' ', 'Â': '', '\u00a0': ' ',
}

PLACEHOLDER_PATTERNS = [
    r'\b\d{4}\.XXXX\b', r'\bXXXX\.\d{4}\b', r'\bXXX+\b', r'\bTODO\b',
    r'\bTBD\b', r'\bunknown\b', r'\bplaceholder\b', r'\bexample\.com\b',
]

# 常见非论文型学术资源域名（覆盖边界白名单）
COVERAGE_DOMAINS = {
    'dataset': [
        'zenodo.org', 'figshare.com', 'datadryad.org', 'osf.io', 'huggingface.co',
        'kaggle.com', 'openml.org', 'paperswithcode.com', 'datasetsearch',
    ],
    'software': [
        'github.com', 'gitlab.com', 'bitbucket.org', 'pypi.org', 'cran.r-project.org',
        'npmjs.com', 'sourceforge.net', 'readthedocs.io',
    ],
    'standard': [
        'iso.org', 'iec.ch', 'ieee.org', 'w3.org', 'rfc-editor.org', 'ietf.org',
        'niso.org', 'ansi.org', 'itu.int', 'unicode.org',
    ],
    'institutional': [
        'europa.eu', 'open-research-europe.ec.europa.eu', 'who.int', 'worldbank.org',
        'oecd.org', 'un.org', 'nist.gov', 'nih.gov', 'nsf.gov', 'europa.eu.int',
        'pkp.sfu.ca', 'opencitations.net', 'crossref.org', 'orcid.org', 'doi.org',
    ],
}


def fix_mojibake(text: str) -> str:
    """修复常见的 UTF-8 ↔ Windows-1252 误解码。幂等。"""
    if not text:
        return ''
    out = text
    for bad, good in MOJIBAKE_MAP.items():
        out = out.replace(bad, good)
    # 连续两个以上问号通常是编码丢字，保留一个做信号但压缩长度
    out = re.sub(r'\?{3,}', '?', out)
    return out


def detect_garbled(text: str) -> tuple[bool, list[str]]:
    """检测编码损坏。返回 (是否损坏, 命中的特征列表)。

    只报告可解释的信号，避免把正常的外文姓名误判为乱码。
    """
    if not text:
        return False, []
    hits = []
    for bad in ('â€™', 'â€', 'Ã©', 'Ã¨', 'Ã¼', 'Ã¶', 'Ã¤', 'Â ', 'Å¾'):
        if bad in text:
            hits.append(f'mojibake:{bad}')
            break
    if re.search(r'\?{2,}', text):
        hits.append('重复问号（编码丢字）')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', text):
        hits.append('控制字符')
    if re.search(r'[ÃÂ][\x80-\xbf]', text):
        hits.append('Latin-1 残留字节')
    return bool(hits), hits


def strip_accents(text: str) -> str:
    """去除变音符号，便于跨编码比较姓名。"""
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def norm_title(text: str) -> str:
    """标题归一化：修复编码、去变音、小写、去标点、压缩空白。"""
    if not text:
        return ''
    t = fix_mojibake(text)
    t = strip_accents(t)
    t = t.lower()
    t = re.sub(r'\{|\}|\\[a-z]+', ' ', t)          # BibTeX 残留
    t = re.sub(r'[^a-z0-9\u4e00-\u9fff ]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def title_similarity(a: str, b: str) -> float:
    """标题相似度，取 token Jaccard 与字符序列比的较大值。

    短标题（<4 词）更依赖字符比，长标题更依赖词集合，避免词序差异误伤。
    """
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    jac = len(ta & tb) / len(ta | tb) if (ta | tb) else 0.0
    seq = SequenceMatcher(None, na, nb).ratio()
    if len(ta) < 4 or len(tb) < 4:
        return max(jac, seq)
    return max(jac, seq * 0.95)


def split_authors(raw: str) -> list[str]:
    """拆分作者串，兼容 BibTeX 的 and、分号、逗号姓名倒置。"""
    if not raw:
        return []
    s = fix_mojibake(raw)
    s = re.sub(r'\{|\}', '', s)
    parts = re.split(r'\s+and\s+|;|\n', s, flags=re.I)
    out = []
    for p in parts:
        p = p.strip().strip(',').strip()
        if not p:
            continue
        # "Last, First M." -> Last
        if ',' in p:
            fam = p.split(',')[0].strip()
        else:
            tokens = p.split()
            fam = tokens[-1] if tokens else p
        fam = strip_accents(fam).lower()
        fam = re.sub(r'[^a-z\u4e00-\u9fff\- ]', '', fam).strip()
        if fam and fam not in ('et', 'al', 'others'):
            out.append(fam)
    return out


def author_overlap(a: list[str], b: list[str]) -> float:
    """作者姓氏集合重叠率（相对较小集合），容忍 et al. 截断。"""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    inter = sa & sb
    if not inter:
        return 0.0
    return len(inter) / min(len(sa), len(sb))


def extract_year(text: str) -> int | None:
    m = re.search(r'(19|20)\d{2}', text or '')
    return int(m.group(0)) if m else None


def extract_doi(text: str) -> str | None:
    m = re.search(r'10\.\d{4,9}/[^\s,;}"\']+', text or '')
    if not m:
        return None
    return m.group(0).rstrip('.').rstrip(')')


def extract_arxiv(text: str) -> str | None:
    # 新式（2007-04 起）：YYMM.NNNNN
    m = re.search(r'arXiv[:\s]*(\d{4}\.\d{4,5})(v\d+)?', text or '', re.I)
    if m:
        return m.group(1)
    m = re.search(r'arxiv\.org/abs/(\d{4}\.\d{4,5})', text or '', re.I)
    if m:
        return m.group(1)
    # 旧式（2007-03 前）：archive[.SC]/YYMMNNN，如 cs/0112017、hep-th/9901001
    m = re.search(r'arXiv[:\s]*([a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7})(v\d+)?', text or '', re.I)
    if m:
        return m.group(1)
    m = re.search(r'arxiv\.org/abs/([a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7})', text or '', re.I)
    return m.group(1) if m else None


ARXIV_NEW = re.compile(r'^\d{4}\.\d{4,5}(v\d+)?$')
ARXIV_OLD = re.compile(r'^[a-z][a-z\-]*(?:\.[A-Z]{2})?/\d{7}(v\d+)?$')


def arxiv_id_ok(aid: str) -> bool:
    """arXiv 编号格式校验，同时接受新式与旧式。

    新式 YYMM.NNNNN（2007-04 起）与旧式 archive[.SC]/YYMMNNN
    （cs/0112017、hep-th/9901001）都是合法编号，不能只认前者。
    返回 False 仅表示「格式不像 arXiv 号」，不代表该引用不存在。
    """
    a = (aid or '').strip()
    if not a:
        return False
    return bool(ARXIV_NEW.match(a) or ARXIV_OLD.match(a))


def has_placeholder(text: str) -> bool:
    low = (text or '').lower()
    return any(re.search(p, low, re.I) for p in PLACEHOLDER_PATTERNS)


def coverage_kind(url: str) -> str | None:
    """判断 URL 是否属于覆盖边界资源，返回类别或 None。"""
    if not url:
        return None
    u = url.lower()
    for kind, domains in COVERAGE_DOMAINS.items():
        for dom in domains:
            if dom in u:
                return kind
    return None


def doi_format_ok(doi: str) -> bool:
    """只校验 DOI 的格式（前缀 10.xxxx/ 加非空后缀）。

    刻意不做 ISO 7064 校验位验证：实际注册的 DOI 大量不符合该校验算法
    （ACM、Zenodo、DataCite 等前缀尤其明显），用它判可疑会产生大量误报。
    格式校验只用于发现粘贴截断或明显拼写错误。
    """
    if not doi:
        return False
    return bool(re.match(r'^10\.\d{4,9}/\S+$', doi.strip()))
