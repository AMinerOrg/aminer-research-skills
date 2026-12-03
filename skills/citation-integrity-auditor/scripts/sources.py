# -*- coding: utf-8 -*-
"""学术数据源查询：Crossref / OpenAlex / DBLP / arXiv。

全部使用标准库 urllib，无需 API key。每个源独立失败，失败只记录不抛出，
让判定引擎能把「查不到」与「查询失败」区分开。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict, field

from normalize import fix_mojibake, split_authors, extract_year

USER_AGENT = 'citation-integrity-auditor/1.0 (https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/citation-integrity-auditor)'
TIMEOUT = 15
MIN_INTERVAL = 0.25          # 全局礼貌间隔（秒）
RETRY_BACKOFF = 3.0          # 429/503 退避秒数
_last_call = [0.0]
CACHE_ONLY = False           # True 时只读缓存，不发起网络请求


def set_cache_only(flag: bool) -> None:
    """离线模式：只读缓存，未命中即视为查询失败。"""
    global CACHE_ONLY
    CACHE_ONLY = bool(flag)


@dataclass
class Candidate:
    source: str
    title: str = ''
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ''
    doi: str = ''
    url: str = ''
    type: str = ''

    def to_dict(self) -> dict:
        return asdict(self)


class SourceError(Exception):
    pass


def _throttle():
    dt = time.time() - _last_call[0]
    if dt < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - dt)
    _last_call[0] = time.time()


def _cache_path(cache_dir: str, key: str) -> str:
    h = hashlib.sha1(key.encode('utf-8')).hexdigest()[:20]
    return os.path.join(cache_dir, f'{h}.json')


def _http_json(url: str, cache_dir: str | None = None, ttl_days: int = 30) -> dict:
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        cp = _cache_path(cache_dir, url)
        if os.path.exists(cp):
            age_days = (time.time() - os.path.getmtime(cp)) / 86400
            if age_days <= ttl_days:
                try:
                    with open(cp, 'r', encoding='utf-8') as f:
                        return json.load(f)
                except Exception:
                    pass
        if CACHE_ONLY:
            raise SourceError('cache miss (offline 模式)')

    _throttle()
    req = urllib.request.Request(url, headers={
        'User-Agent': USER_AGENT,
        'Accept': 'application/json',
    })
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = json.loads(resp.read().decode('utf-8', errors='replace'))
            break
        except urllib.error.HTTPError as e:
            # 429/503 是临时限流，退避后重试一次；仍失败才向上报错
            if e.code in (429, 503) and attempt == 0:
                time.sleep(RETRY_BACKOFF)
                continue
            raise SourceError(f'HTTP {e.code}') from e
        except Exception as e:
            raise SourceError(f'{type(e).__name__}: {e}') from e

    if cache_dir:
        try:
            with open(_cache_path(cache_dir, url), 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass
    return data


def _http_text(url: str, cache_dir: str | None = None, ttl_days: int = 30) -> str:
    if cache_dir:
        cp = _cache_path(cache_dir, url)
        if os.path.exists(cp):
            age_days = (time.time() - os.path.getmtime(cp)) / 86400
            if age_days <= ttl_days:
                with open(cp, 'r', encoding='utf-8') as f:
                    return f.read()
        if CACHE_ONLY:
            raise SourceError('cache miss (offline 模式)')
    _throttle()
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            text = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        raise SourceError(f'{type(e).__name__}: {e}') from e
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        try:
            with open(_cache_path(cache_dir, url), 'w', encoding='utf-8') as f:
                f.write(text)
        except Exception:
            pass
    return text


# ---------------- Crossref ----------------
def _crossref_candidate(it: dict) -> Candidate:
    title = ' '.join(it.get('title') or [])
    authors = []
    for a in it.get('author') or []:
        fam = (a.get('family') or '').strip().lower()
        if fam:
            authors.append(re.sub(r'[^a-z\u4e00-\u9fff\- ]', '', fam))
    year = None
    parts = (it.get('issued') or {}).get('date-parts') or [[None]]
    if parts and parts[0] and parts[0][0]:
        year = int(parts[0][0])
    return Candidate(
        source='crossref',
        title=fix_mojibake(title),
        authors=authors,
        year=year,
        venue=' '.join(it.get('container-title') or []),
        doi=it.get('DOI') or '',
        url=it.get('URL') or '',
        type=it.get('type') or '',
    )


def query_crossref(query: str, rows: int = 3, cache_dir: str | None = None) -> list[Candidate]:
    url = ('https://api.crossref.org/works?query.bibliographic='
           f'{urllib.parse.quote(query)}&rows={rows}'
           '&select=title,author,issued,container-title,DOI,URL,type')
    data = _http_json(url, cache_dir)
    items = (data.get('message') or {}).get('items') or []
    return [_crossref_candidate(it) for it in items]


def query_crossref_doi(doi: str, cache_dir: str | None = None) -> list[Candidate]:
    """按 DOI 直查 Crossref。DOI 是权威标识，命中即最高质量证据。

    标题检索在短标题、通用词（如 quantum supremacy）上常常召回不准，
    有 DOI 时先走这条路，避免「明明有 DOI 却查不到」的假阴性。
    """
    d = (doi or '').strip().lower()
    if not d:
        return []
    url = f'https://api.crossref.org/works/{urllib.parse.quote(d)}'
    try:
        data = _http_json(url, cache_dir)
    except SourceError as e:
        # 404 说明这个 DOI 在 Crossref 查无此条，是「未命中」而非「查询失败」
        if '404' in str(e):
            return []
        raise
    msg = data.get('message') or {}
    if not msg or not (msg.get('title') or msg.get('DOI')):
        return []
    return [_crossref_candidate(msg)]


# ---------------- OpenAlex ----------------
def query_openalex(query: str, rows: int = 3, cache_dir: str | None = None,
                   mailto: str = '') -> list[Candidate]:
    url = f'https://api.openalex.org/works?search={urllib.parse.quote(query)}&per-page={rows}'
    if mailto:
        url += f'&mailto={urllib.parse.quote(mailto)}'
    data = _http_json(url, cache_dir)
    out = []
    for it in data.get('results') or []:
        authors = []
        for a in it.get('authorships') or []:
            name = ((a.get('author') or {}).get('display_name') or '')
            fam = name.split()[-1].lower() if name else ''
            if fam:
                authors.append(re.sub(r'[^a-z\u4e00-\u9fff\- ]', '', fam))
        loc = it.get('primary_location') or {}
        src = (loc.get('source') or {}) if isinstance(loc, dict) else {}
        out.append(Candidate(
            source='openalex',
            title=fix_mojibake(it.get('title') or it.get('display_name') or ''),
            authors=authors,
            year=it.get('publication_year'),
            venue=src.get('display_name') or '',
            doi=(it.get('doi') or '').replace('https://doi.org/', ''),
            url=it.get('id') or '',
            type=it.get('type') or '',
        ))
    return out


# ---------------- DBLP ----------------
def query_dblp(query: str, rows: int = 3, cache_dir: str | None = None) -> list[Candidate]:
    url = f'https://dblp.org/search/publ/api?q={urllib.parse.quote(query)}&format=json&h={rows}'
    data = _http_json(url, cache_dir)
    hits = (((data.get('result') or {}).get('hits') or {}).get('hit')) or []
    if isinstance(hits, dict):
        hits = [hits]
    out = []
    for h in hits:
        info = h.get('info') or {}
        au = info.get('authors') or {}
        alist = au.get('author') if isinstance(au, dict) else au
        if isinstance(alist, dict):
            alist = [alist]
        authors = []
        for a in alist or []:
            name = a.get('text', '') if isinstance(a, dict) else str(a)
            if name:
                fam = name.split()[-1].lower()
                authors.append(re.sub(r'[^a-z\u4e00-\u9fff\- ]', '', fam))
        out.append(Candidate(
            source='dblp',
            title=fix_mojibake(info.get('title') or ''),
            authors=authors,
            year=extract_year(str(info.get('year') or '')),
            venue=info.get('venue') or '',
            doi=info.get('doi') or '',
            url=info.get('ee') or info.get('url') or '',
            type=info.get('type') or '',
        ))
    return out


# ---------------- arXiv ----------------
ATOM = '{http://www.w3.org/2005/Atom}'
ARXIV_NS = '{http://arxiv.org/schemas/atom}'


def _arxiv_candidates(url: str, cache_dir: str | None) -> list[Candidate]:
    text = _http_text(url, cache_dir)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise SourceError(f'XML 解析失败: {e}') from e
    out = []
    for entry in root.findall(f'{ATOM}entry'):
        title = ' '.join((entry.findtext(f'{ATOM}title') or '').split())
        authors = []
        for a in entry.findall(f'{ATOM}author'):
            name = a.findtext(f'{ATOM}name') or ''
            if name:
                fam = name.split()[-1].lower()
                authors.append(re.sub(r'[^a-z\u4e00-\u9fff\- ]', '', fam))
        published = entry.findtext(f'{ATOM}published') or ''
        doi = entry.findtext(f'{ARXIV_NS}doi') or ''
        out.append(Candidate(
            source='arxiv',
            title=fix_mojibake(title),
            authors=authors,
            year=extract_year(published),
            venue='arXiv',
            doi=doi,
            url=entry.findtext(f'{ATOM}id') or '',
            type='preprint',
        ))
    return out


def query_arxiv(query: str, rows: int = 3, cache_dir: str | None = None) -> list[Candidate]:
    url = ('https://export.arxiv.org/api/query?search_query='
           f'all:{urllib.parse.quote(query)}&start=0&max_results={rows}')
    return _arxiv_candidates(url, cache_dir)


def query_arxiv_id(aid: str, cache_dir: str | None = None) -> list[Candidate]:
    """按 arXiv 编号直查。编号是权威标识，比标题检索可靠。"""
    a = (aid or '').strip()
    if not a:
        return []
    url = ('https://export.arxiv.org/api/query?id_list='
           f'{urllib.parse.quote(a)}&max_results=1')
    return _arxiv_candidates(url, cache_dir)


# ---------------- 统一入口 ----------------
SOURCES = {
    'crossref': query_crossref,
    'openalex': query_openalex,
    'dblp': query_dblp,
    'arxiv': query_arxiv,
}


def _friendly_error(exc: Exception) -> str:
    """把底层异常翻译成可读原因，避免报告里出现原始 traceback 片段。"""
    msg = str(exc)
    low = msg.lower()
    if 'certificate verify failed' in low or 'certificate_verify_failed' in low:
        return 'SSL 证书校验失败（本机 CA 或代理配置问题）'
    if 'timed out' in low or 'timeout' in low:
        return '请求超时'
    if '429' in msg:
        return '限流（HTTP 429），稍后重试或减少条目数'
    if '403' in msg:
        return '拒绝访问（HTTP 403），可能触发反爬'
    if 'name or service not known' in low or 'getaddrinfo' in low:
        return '域名解析失败（网络不可达）'
    if 'connection' in low:
        return '连接失败（网络或代理问题）'
    return msg[:120]


def query_all(query: str, cache_dir: str | None = None, rows: int = 3,
              enabled: list[str] | None = None, mailto: str = '') -> tuple[list[Candidate], dict]:
    """查询所有可用源，返回 (候选列表, 各源状态)。

    状态值：ok / empty / error: 原因，供报告区分「没查到」与「查询失败」。
    """
    enabled = enabled or list(SOURCES.keys())
    candidates: list[Candidate] = []
    status: dict[str, str] = {}
    for name in enabled:
        fn = SOURCES.get(name)
        if not fn:
            continue
        try:
            if name == 'openalex':
                res = fn(query, rows=rows, cache_dir=cache_dir, mailto=mailto)
            else:
                res = fn(query, rows=rows, cache_dir=cache_dir)
            status[name] = f'ok({len(res)})' if res else 'empty'
            candidates.extend(res)
        except SourceError as e:
            status[name] = f'error: {_friendly_error(e)}'
        except Exception as e:                                   # 防御：单源异常不影响整体
            status[name] = f'error: {_friendly_error(e)}'
    return candidates, status


def build_query(ref) -> str:
    """构造检索串：标题为主，年份与第一作者做约束。"""
    parts = []
    if ref.title:
        parts.append(ref.title)
    if ref.authors:
        parts.append(ref.authors[0])
    if ref.year:
        parts.append(str(ref.year))
    return ' '.join(parts)[:300]
