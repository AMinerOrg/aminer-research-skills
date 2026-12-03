# -*- coding: utf-8 -*-
"""参考文献解析：BibTeX / RIS / 纯文本 / JSON / PDF（可选）。

不依赖 bibtexparser，手写一个容错解析器，能处理嵌套花括号、多行字段、
以及 LLM 常生成的「不完整 BibTeX」。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict

from normalize import (
    fix_mojibake, extract_doi, extract_arxiv, extract_year,
    split_authors,
)


@dataclass
class Ref:
    key: str = ''
    raw: str = ''
    title: str = ''
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ''
    doi: str = ''
    url: str = ''
    arxiv: str = ''
    source_line: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


BIB_TYPES = ('article', 'inproceedings', 'conference', 'book', 'incollection',
             'techreport', 'phdthesis', 'mastersthesis', 'misc', 'online',
             'unpublished', 'preprint', 'software', 'dataset')


def _find_entry_end(text: str, start: int) -> int:
    """从 '{' 后开始，按花括号配平找到条目结束位置。"""
    depth = 1
    i = start
    while i < len(text):
        c = text[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def _split_fields(body: str) -> dict[str, str]:
    """按顶层逗号切分 key=value，忽略花括号内的逗号。"""
    fields, depth, buf = {}, 0, []
    chunks = []
    for c in body:
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        if c == ',' and depth == 0:
            chunks.append(''.join(buf))
            buf = []
        else:
            buf.append(c)
    chunks.append(''.join(buf))

    out = {}
    for ch in chunks:
        if '=' not in ch:
            continue
        k, v = ch.split('=', 1)
        k = k.strip().lower()
        v = v.strip().strip(',').strip()
        # 去最外层花括号或引号
        while len(v) >= 2 and ((v[0] == '{' and v[-1] == '}') or (v[0] == '"' and v[-1] == '"')):
            v = v[1:-1].strip()
        v = re.sub(r'\\[a-zA-Z]+\s*', '', v)      # 去 LaTeX 命令
        v = v.replace('{', '').replace('}', '')
        out[k] = fix_mojibake(v)
    return out


def parse_bibtex(text: str) -> list[Ref]:
    """解析 BibTeX 文本。对残缺条目尽力提取，不抛异常。"""
    refs: list[Ref] = []
    # 定位每个 @type{
    for m in re.finditer(r'@\s*([A-Za-z]+)\s*[{(]', text):
        etype = m.group(1).lower()
        if etype in ('comment', 'string', 'preamble'):
            continue
        body_start = m.end()
        end = _find_entry_end(text, body_start)
        body = text[body_start:end]

        # key 在第一个逗号前
        if ',' in body:
            key, rest = body.split(',', 1)
            key = key.strip()
        else:
            key, rest = '', body

        f = _split_fields(rest)
        raw_start = m.start()
        raw = text[raw_start:min(end + 1, len(text))].strip()

        title = f.get('title', '') or f.get('booktitle', '')
        # booktitle 只在没有 title 时兜底
        title = f.get('title', '') or title
        author_raw = f.get('author', '') or f.get('editor', '')
        venue = f.get('journal', '') or f.get('booktitle', '') or f.get('publisher', '')
        year = extract_year(f.get('year', '') or f.get('date', ''))
        doi = f.get('doi', '') or (extract_doi(raw) or '')
        url = f.get('url', '') or f.get('howpublished', '')
        arxiv = f.get('eprint', '') if f.get('archiveprefix', '').lower() == 'arxiv' else ''
        arxiv = arxiv or (extract_arxiv(raw) or '')

        refs.append(Ref(
            key=key or f'ref{len(refs) + 1}',
            raw=raw,
            title=title.strip(),
            authors=split_authors(author_raw),
            year=year,
            venue=venue.strip(),
            doi=doi.strip(),
            url=url.strip(),
            arxiv=arxiv.strip(),
            source_line=text[:raw_start].count('\n') + 1,
        ))
    return refs


RIS_TAG = re.compile(r'^([A-Z][A-Z0-9])  -(?: (.*))?$')

# RIS 标签 → Ref 字段。T1/TI 都表标题，AU/A1 都表作者。
RIS_TITLE = ('TI', 'T1', 'CT')
RIS_AUTHOR = ('AU', 'A1')
RIS_YEAR = ('PY', 'Y1')
RIS_VENUE = ('JO', 'JF', 'T2', 'JA', 'BT')
RIS_DOI = ('DO',)
RIS_URL = ('UR', 'L2')
RIS_ID = ('AN', 'M3', 'ID')


def parse_ris(text: str) -> list[Ref]:
    """解析 RIS（.ris）参考文献文件。

    按「TY  -」起、「ER  -」止切分记录，再逐条收集标签值。
    同一标签可重复出现（典型如多个 AU），按出现顺序聚合。
    缺 ER 的残缺记录在文件末尾也能收尾，不抛异常。
    """
    text = fix_mojibake(text)
    refs: list[Ref] = []
    cur: dict[str, list[str]] = {}
    started = False
    raw_lines: list[str] = []
    line_no = 0
    start_line = 0

    def flush():
        nonlocal cur, raw_lines, started
        if not cur:
            started = False
            raw_lines = []
            return
        def pick(tags):
            for t in tags:
                vals = [v for v in cur.get(t, []) if v.strip()]
                if vals:
                    return vals
            return []
        titles = pick(RIS_TITLE)
        authors = pick(RIS_AUTHOR)
        years = pick(RIS_YEAR)
        venues = pick(RIS_VENUE)
        dois = pick(RIS_DOI)
        urls = pick(RIS_URL)
        ids = pick(RIS_ID)
        raw = '\n'.join(raw_lines).strip()
        # arXiv 号可能藏在 AN/M3 或任意 URL 里
        arxiv = ''
        for cand in ids + urls:
            arxiv = extract_arxiv(cand) or ''
            if arxiv:
                break
        refs.append(Ref(
            key=f'ref{len(refs) + 1}',
            raw=raw,
            title=' '.join(titles[0].split()) if titles else '',
            authors=split_authors(' and '.join(authors)) if authors else [],
            year=extract_year(years[0]) if years else None,
            venue=' '.join(venues[0].split()) if venues else '',
            doi=(extract_doi(dois[0]) or dois[0]) if dois else '',
            url=urls[0].strip() if urls else '',
            arxiv=arxiv,
            source_line=start_line,
        ))
        cur, raw_lines, started = {}, [], False

    for line_no, line in enumerate(text.splitlines(), 1):
        m = RIS_TAG.match(line.rstrip())
        if not m:
            continue
        tag, value = m.group(1), (m.group(2) or '').strip()
        if tag == 'TY':
            flush()
            started = True
            start_line = line_no
            cur['TY'] = [value]
            raw_lines = [line.rstrip()]
        elif tag == 'ER':
            flush()
        elif started:
            cur.setdefault(tag, []).append(value)
            raw_lines.append(line.rstrip())
    flush()
    return refs


NUM_PREFIX = re.compile(r'^\s*[\[\(]?\d{1,3}[\]\)\.]\s*')


def parse_text(text: str) -> list[Ref]:
    """解析纯文本参考文献列表。

    支持三种常见形态：
    1. 每行一条
    2. [1] / 1. 编号分段（条目可跨行）
    3. 空行分隔的段落
    """
    text = fix_mojibake(text)
    lines = [ln.rstrip() for ln in text.splitlines()]

    # 形态 2：超过 30% 的行以编号开头，按编号切段
    numbered = sum(1 for ln in lines if NUM_PREFIX.match(ln) and len(ln.strip()) > 8)
    non_empty = sum(1 for ln in lines if ln.strip())
    blocks: list[str] = []

    if non_empty and numbered / max(non_empty, 1) > 0.3:
        cur = []
        for ln in lines:
            if NUM_PREFIX.match(ln) and len(ln.strip()) > 8:
                if cur:
                    blocks.append(' '.join(cur).strip())
                cur = [NUM_PREFIX.sub('', ln)]
            elif ln.strip():
                cur.append(ln.strip())
        if cur:
            blocks.append(' '.join(cur).strip())
    # 形态 3：空行分段
    elif re.search(r'\n\s*\n', text):
        for para in re.split(r'\n\s*\n', text):
            p = ' '.join(x.strip() for x in para.splitlines() if x.strip())
            if len(p) > 20:
                blocks.append(p)
    # 形态 1：一行一条
    else:
        blocks = [ln.strip() for ln in lines if len(ln.strip()) > 20]

    refs = []
    for i, b in enumerate(blocks):
        refs.append(guess_ref(b, i))
    return refs


def guess_ref(text: str, idx: int = 0) -> Ref:
    """从一条自由文本引用里尽力猜出字段。猜不出的保持空，交给判定引擎降级。"""
    t = ' '.join(text.split())
    year = extract_year(t)
    doi = extract_doi(t) or ''
    arxiv = extract_arxiv(t) or ''
    url = ''
    m = re.search(r'https?://[^\s,;]+', t)
    if m:
        url = m.group(0).rstrip('.')

    # 标题猜测：优先取引号内，其次取年份后的段，最后整串
    title = ''
    q = re.search(r'[“"](.{10,200}?)[”"]', t)
    if q:
        title = q.group(1)
    else:
        # 去掉作者段与年份之后的期刊段，取中间最长的一段
        candidates = re.split(r'\.\s+', t)
        scored = [(len(c), c) for c in candidates if len(c) > 12]
        if scored:
            title = max(scored)[1]

    # 作者猜测：第一个句号/年份之前的段
    head = t.split(str(year))[0] if year else t.split('.')[0]
    authors = split_authors(head.strip(' .,'))[:8]

    return Ref(
        key=f'line{idx + 1}',
        raw=text,
        title=title.strip(' .,”"'),
        authors=authors,
        year=year,
        venue='',
        doi=doi,
        url=url,
        arxiv=arxiv,
        source_line=idx + 1,
    )


def parse_json(text: str) -> list[Ref]:
    """支持 [{title, authors, year, doi, url}, ...] 或 {"references": [...]}"""
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get('references') or data.get('items') or []
    refs = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        authors = item.get('authors') or []
        if isinstance(authors, str):
            authors = split_authors(authors)
        else:
            authors = [str(a).split()[-1].lower() for a in authors if str(a).strip()]
        refs.append(Ref(
            key=str(item.get('key') or f'item{i + 1}'),
            raw=json.dumps(item, ensure_ascii=False),
            title=str(item.get('title') or ''),
            authors=authors,
            year=extract_year(str(item.get('year') or '')),
            venue=str(item.get('venue') or item.get('journal') or ''),
            doi=str(item.get('doi') or ''),
            url=str(item.get('url') or ''),
            arxiv=str(item.get('arxiv') or ''),
            source_line=i + 1,
        ))
    return refs


def parse_file(path: str) -> list[Ref]:
    """按扩展名分派解析。"""
    with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
        text = f.read()
    low = path.lower()
    if low.endswith('.bib'):
        return parse_bibtex(text)
    if low.endswith('.ris'):
        return parse_ris(text)
    if low.endswith('.json'):
        return parse_json(text)
    # 内容嗅探
    if re.search(r'@\s*(article|inproceedings|misc|book)\s*[{(]', text, re.I):
        return parse_bibtex(text)
    if re.search(r'^TY  - ', text, re.M):
        return parse_ris(text)
    return parse_text(text)


def parse_pdf(path: str) -> list[Ref]:
    """抽取 PDF 参考文献段。需要 pypdf；不可用时给出明确提示。"""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError(
            '解析 PDF 需要 pypdf：pip install pypdf。'
            '或先用其他工具把参考文献导出为 .bib / .txt。'
        )
    reader = PdfReader(path)
    text = '\n'.join((page.extract_text() or '') for page in reader.pages)
    # 截取 References / Bibliography 之后的部分
    m = re.search(r'\n\s*(References|Bibliography|REFERENCES)\s*\n', text)
    tail = text[m.end():] if m else text
    return parse_text(tail)


def load(path: str) -> list[Ref]:
    if path.lower().endswith('.pdf'):
        return parse_pdf(path)
    return parse_file(path)


def summarize(ref: Ref) -> str:
    """一行摘要，用于日志与报告标题。"""
    t = ref.title or ref.raw[:60]
    return f'{ref.key}: {t[:70]}{"…" if len(t) > 70 else ""}'
