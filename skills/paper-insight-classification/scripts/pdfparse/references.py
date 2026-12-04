"""参考文献区切分 + 文中引用定位。

切分策略（依次尝试）：
  1. 方括号标签 [n]
  2. 连续编号 1. 2. 3.（严格递增，避免把年份/页码误判为编号）
  3. 版式：悬挂缩进 / 首行缩进 / 行间距
引用定位支持：数字制 [1,3-5]、作者-年份制 (Smith et al., 2020)、叙述式 Smith et al. (2020)、中文（张三等，2020）。
"""

from __future__ import annotations

import re
from statistics import median

from .models import Citation, Paragraph, Reference
from .text_utils import ascii_fold, join_lines, split_sentences

RefLine = tuple[int, float, float, float, float, str]  # page, x0, y0, x1, y1, text

_BRACKET_START = re.compile(r"^\s*[\[［](\d{1,3})[\]］]\s*")
# IJCAI / "named" style labels: [Agashe et al., 2023]  [Chen et al., 2023a]  [OpenAI, 2023]  [Wang and Li, 2022]
_BRACKET_AY_START = re.compile(r"^\s*\[([^\[\]]{2,80}?,?\s*(?:19|20)\d{2}[a-z]?)\]\s*")
_NUM_START = re.compile(r"^\s*(\d{1,3})(?:[.．、)]\s*|\s+)(?=[A-Za-z一-鿿\"“'À-ɏ])")
_MAX_RAW = 5000  # long author lists (GPT-4 report, foundation-model reports) push the title past 1-2k characters
_PURE_NUM = re.compile(r"^\s*\d{1,3}(?:\s*,\s*\d{1,3})*\s*$")
_BACKREF_TAIL = re.compile(r"(?<=[.\])])\s+\d{1,3}(?:\s*,\s*\d{1,3})*\s*$")
_AUTHOR_START = re.compile(r"^\s*(?:[A-ZÀ-Þ][A-Za-zÀ-ɏ'’\-]+,\s*[A-ZÀ-Þ]|[A-ZÀ-Þ][a-zà-ÿ]+(?:\s+[A-ZÀ-Þ]\.?)+[,.]|[A-ZÀ-Þ]\.\s|[一-鿿]{2,4}[,，、\s])")

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>{}]+)", re.I)
# "arXiv:2104.08836", "arXiv preprint arXiv:…", "Arxiv-1712.05474", "arxiv.org/abs/…", and the CoRR / ACL form "abs/2107.03374"
ARXIV_RE = re.compile(r"(?:arxiv(?:\s*preprint)?\s*(?:arxiv)?\s*[:/\-]?\s*|arxiv\.org/(?:abs|pdf)/|\babs/)(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"]+", re.I)
YEAR_RE = re.compile(r"(?<![\d.])(19[5-9]\d|20[0-4]\d)[a-z]?(?!\d|\.\d)")  # not the "2005" of arXiv:2005.14165


def _clean_entry(text: str) -> str:
    text = _BRACKET_START.sub("", text, count=1)
    text = _BACKREF_TAIL.sub("", text).strip()
    return re.sub(r"\s{2,}", " ", text)


_YEARISH = re.compile(r"^(?:19|20)\d{2}[a-z]?[.,;]?$")
_URL_PIECE = re.compile(r"^(?:[a-z0-9][\w\-~%?=&#]*(?:[/.][\w\-~%?=&#]+)+|\d{3,}[\w\-~%]*)[./]?$")


def _glue_wrapped(raw: str, end: int, kind: str) -> int:
    """End index of a DOI / URL that a line wrap cut into pieces ("10.1109/CVPR. 2018.00430",
    "https://aclanthology. org/P18-2124"). A piece is glued on only after a joiner and only when it looks like the
    rest of the identifier, so "...P19-1346. URL https://..." or "...chatgpt. 2022." stay apart."""
    while True:
        m = re.match(r"\s+(\S+)", raw[end:])
        if not m or not raw[:end].endswith((".", "-", "/", "_", ":", "=", "%")):
            return end
        tok = m.group(1)
        if kind == "doi":
            ok = tok[0].isdigit() and not _YEARISH.match(tok)
        else:
            ok = bool(_URL_PIECE.match(tok)) and not _YEARISH.match(tok)
        if not ok:
            return end
        end += m.end()


def _identifier(raw: str, m: re.Match, group: int, kind: str) -> str:
    end = _glue_wrapped(raw, m.end(group), kind)
    return re.sub(r"\s+", "", raw[m.start(group):end]).rstrip(".,;)]}")


def quick_fields(ref: Reference) -> Reference:
    """规则抽取 DOI / arXiv / URL / 年份（LLM 结构化前的兜底）。"""
    raw = ref.raw
    if not ref.url:
        m = URL_RE.search(raw)
        if m:
            ref.url = _identifier(raw, m, 0, "url")
    if not ref.doi:
        m = DOI_RE.search(raw)
        if m:
            ref.doi = _identifier(raw, m, 1, "doi")
        else:  # only inside a link that a line wrap broke: "https://doi.org/10. 1609/aimag.v22i2.1558"
            m = DOI_RE.search(ref.url)
            ref.doi = m.group(1).rstrip(".,;)]}") if m else ""
    if not ref.arxiv:
        m = ARXIV_RE.search(raw) or ARXIV_RE.search(ref.url)
        if m:
            ref.arxiv = m.group(1)
    if ref.year is None:
        text = DOI_RE.sub(" ", URL_RE.sub(" ", raw))  # not the "2019" of ".../2019jan/p4.pdf" or "10.1145/2019.123"
        paren = re.search(r"[(（]\s*(19[5-9]\d|20[0-4]\d)[a-z]?\s*[)）]", text)
        years = YEAR_RE.findall(text)
        if paren:
            ref.year = int(paren.group(1))
        elif years:
            ref.year = int(years[-1])
    return ref


def _segments_by_starts(texts: list[str], starts: list[int]) -> list[str]:
    segs = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(texts)
        segs.append(join_lines(texts[s:e]))
    return segs


def _lead_ok(starts: list[int], n_lines: int) -> bool:
    """A label-based split must begin at the top of the reference region. Labels that only show up far below
    (e.g. "[1] textbox 'Search'" in an appendix that ended up in the region) belong to something else."""
    return bool(starts) and starts[0] <= max(3, n_lines // 20)


def _split_bracket(texts: list[str]) -> list[tuple[str, str]] | None:
    starts = [i for i, t in enumerate(texts) if _BRACKET_START.match(t)]
    if len(starts) < 2 or not _lead_ok(starts, len(texts)):
        return None
    segs = _segments_by_starts(texts, starts)
    return [(f"[{_BRACKET_START.match(texts[s]).group(1)}]", seg) for s, seg in zip(starts, segs)]


def _split_bracket_author_year(texts: list[str]) -> list[tuple[str, str]] | None:
    """Author-year labels in brackets (IJCAI "named" style): [Agashe et al., 2023] Saaket Agashe, ..."""
    starts = [i for i, t in enumerate(texts) if _BRACKET_AY_START.match(t)]
    if len(starts) < 3 or not _lead_ok(starts, len(texts)):
        return None
    segs = _segments_by_starts(texts, starts)
    out = []
    for s, seg in zip(starts, segs):
        label = "[" + " ".join(_BRACKET_AY_START.match(texts[s]).group(1).split()) + "]"
        out.append((label, _BRACKET_AY_START.sub("", seg, count=1)))
    return out


def _split_numbered(texts: list[str]) -> list[tuple[str, str]] | None:
    starts, labels, expected = [], [], 1
    for i, t in enumerate(texts):
        m = _NUM_START.match(t)
        if m and int(m.group(1)) == expected:
            starts.append(i)
            labels.append(m.group(1))
            expected += 1
    if len(starts) < 3 or not _lead_ok(starts, len(texts)):
        return None
    segs = _segments_by_starts(texts, starts)
    out = []
    for lab, seg in zip(labels, segs):
        seg = re.sub(r"^\s*" + lab + r"(?:[.．、)]\s*|\s+)", "", seg, count=1)
        out.append((lab + ".", seg))
    return out


def _columns(lines: list[RefLine]) -> list[list[RefLine]]:
    """按页、按栏分组（保持阅读顺序）。"""
    groups: list[list[RefLine]] = []
    by_page: dict[int, list[RefLine]] = {}
    for ln in lines:
        by_page.setdefault(ln[0], []).append(ln)
    for page in sorted(by_page):
        pl = by_page[page]
        xs = sorted(l[1] for l in pl)
        if xs[-1] - xs[0] > 150:
            mid = (xs[0] + xs[-1]) / 2
            left = [l for l in pl if l[1] < mid]
            right = [l for l in pl if l[1] >= mid]
            groups.extend(g for g in (left, right) if g)
        else:
            groups.append(pl)
    return groups


def _split_layout(lines: list[RefLine]) -> list[tuple[str, str]]:
    entries: list[list[str]] = []
    for col in _columns(lines):
        col_min = min(l[1] for l in col)
        flush = [l[1] <= col_min + 2.0 for l in col]
        ind_frac = 1 - sum(flush) / len(col)

        def score(start_flags: list[bool]) -> float:
            hits = total = 0
            for i, (l, st) in enumerate(zip(col, start_flags)):
                if st and i > 0:
                    total += 1
                    hits += bool(_AUTHOR_START.match(l[5])) + (col[i - 1][5].rstrip().endswith((".", "。")) * 0.5)
            return hits / total if total else 0.0

        starts: list[bool] | None = None
        if 0.1 < ind_frac < 0.9:
            hanging = flush
            first_line = [not f for f in flush]
            starts = hanging if score(hanging) >= score(first_line) else first_line
        if starts is None or score(starts) < 0.5:
            gaps = [col[i][2] - col[i - 1][4] for i in range(1, len(col))]
            if gaps:
                g = median(gaps)
                gap_starts = [True] + [gp > g + 1.5 and gp > 0 for gp in gaps]
                if sum(gap_starts) >= 2 and (starts is None or score(gap_starts) > score(starts)):
                    starts = gap_starts
        if starts is None or sum(starts) < 2:
            starts = [i == 0 or (_AUTHOR_START.match(l[5]) is not None and col[i - 1][5].rstrip().endswith("."))
                      for i, l in enumerate(col)]
        for l, st in zip(col, starts):
            if st or not entries:
                entries.append([l[5]])
            else:
                entries[-1].append(l[5])
    return [("", join_lines(e)) for e in entries]


def _finalize(pairs: list[tuple[str, str]]) -> list[Reference]:
    refs: list[Reference] = []
    numeric_labels = all(re.match(r"^\[?\d+[\].]?$", lab) for lab, _ in pairs if lab) and any(lab for lab, _ in pairs)
    for i, (lab, seg) in enumerate(pairs, 1):
        text = _clean_entry(seg)
        if len(text) < 15:
            continue
        rid = int(re.sub(r"\D", "", lab)) if numeric_labels and lab else len(refs) + 1
        refs.append(quick_fields(Reference(id=rid, raw=text[:_MAX_RAW], label=lab)))
    # 去重 id（编号异常时退化为顺序号）
    if len({r.id for r in refs}) != len(refs):
        for i, r in enumerate(refs, 1):
            r.id = i
    return refs


def split_references(lines: list[RefLine]) -> list[Reference]:
    lines = [l for l in lines if l[5].strip() and not _PURE_NUM.match(l[5])]
    if not lines:
        return []
    texts = [l[5] for l in lines]
    pairs = _split_bracket(texts) or _split_bracket_author_year(texts) or _split_numbered(texts) or _split_layout(lines)
    return _finalize(pairs)


def split_references_from_text(text: str) -> list[Reference]:
    raw_lines = [ln for ln in text.replace("\r\n", "\n").split("\n")]
    texts = [ln for ln in raw_lines if ln.strip() and not _PURE_NUM.match(ln)]
    if not texts:
        return []
    pairs = _split_bracket(texts) or _split_bracket_author_year(texts) or _split_numbered(texts)
    if pairs is None:
        blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
        if len(blocks) >= 2:
            pairs = [("", join_lines(b.split("\n"))) for b in blocks]
        else:
            pairs = [("", t) for t in texts]
    return _finalize(pairs)


# ----------------------------------------------------------------- 文中引用
NUM_CITE_RE = re.compile(r"[\[［]\s*(\d{1,3}(?:\s*[,，;；\-–—~]\s*\d{1,3})*)\s*[\]］]")
_NAME = r"[A-ZÀ-Þ][A-Za-zÀ-ɏ'’\-]+(?:\s+(?:van|von|de|der|da|di|la|le)\s+[A-Z][A-Za-zÀ-ɏ'’\-]+)?"
# groups: 1 first surname, 2 second surname ("A and B"), 3 year, 4 year suffix
_AY_ITEM = re.compile(
    r"(" + _NAME + r")(?:\s+et\s+al\.?|\s+(?:and|&)\s+(" + _NAME + r")|,\s+" + _NAME + r",?\s+(?:and|&)\s+" + _NAME + r")?"
    r",?\s*((?:19|20)\d{2})([a-z])?"
)
_AY_PAREN = re.compile(r"[(（]([^()（）]{4,400}?(?:19|20)\d{2}[a-z]?[^()（）]{0,40})[)）]")
# IJCAI / "named" style: [Agashe et al., 2023; Chen et al., 2023a]
_AY_BRACKET = re.compile(r"[\[［]([^\[\]［］]{4,400}?(?:19|20)\d{2}[a-z]?[^\[\]［］]{0,40})[\]］]")
_AY_NARRATIVE = re.compile(
    r"(" + _NAME + r")(?:\s+et\s+al\.?|\s+(?:and|&)\s+(" + _NAME + r"))?\s*[(（\[]((?:19|20)\d{2})([a-z])?"
    r"((?:[,;，；][^)）\]]*)?)[)）\]]"
)
_ZH_AY = re.compile(r"([一-鿿]{2,4})(?:等|等人)?[,，]\s*((?:19|20)\d{2})([a-z])?")
_EXTRA_SUFFIX = re.compile(r"[,;，；]\s*([a-z])\b(?![a-z.])")  # "Wang et al. (2023a; b)"


def expand_numbers(spec: str) -> list[int]:
    nums: list[int] = []
    for part in re.split(r"[,，;；]", spec):
        part = part.strip()
        if not part:
            continue
        rng = re.split(r"\s*[\-–—~]\s*", part)
        try:
            if len(rng) == 2:
                a, b = int(rng[0]), int(rng[1])
                if 0 < a <= b and b - a <= 60:
                    nums.extend(range(a, b + 1))
            else:
                nums.append(int(part))
        except ValueError:
            continue
    return nums


_WORD = re.compile(r"[a-z][a-z'’\-]*[a-z]|[a-z]")
_TITLE_START = re.compile(r"(?<=[a-z]{2})\.\s+(?=[A-Z])")  # "... Yuandong Tian. Extending context ..."


def _label_key(label: str) -> str:
    return re.sub(r"[^a-z0-9]", "", ascii_fold(label).lower())


class _AuthorYearIndex:
    """(surname, year, suffix, second surname) -> reference id.

    The surname must be a whole word of the entry's author part (substring matching sent "Wei" to "Weize" and "Li" to
    "Lichao"); entries whose first author has the surname win; 2023a / 2023b is resolved by the suffix printed in the
    entry (ACL style "... Zhang. 2023a.") and otherwise by list order. Bracket labels ([Agashe et al., 2023]) are
    matched exactly first.
    """

    def __init__(self, refs: list[Reference]):
        self.items = []
        self.labels: dict[str, int] = {}
        for r in refs:
            raw = ascii_fold(r.raw)
            m = YEAR_RE.search(raw)
            head = raw[: m.start()] if m and m.start() > 5 else raw[:250]
            t = _TITLE_START.search(head)
            if t and t.start() > 3:
                head = head[: t.start()]
            head = head.lower()
            first = re.split(r",|\band\b|&|;", head, maxsplit=1)[0]
            suffixes = set(re.findall(r"(?<!\d)((?:19|20)\d{2}[a-z])(?![a-z])", raw.lower()))
            n_authors = sum(1 for part in re.split(r",|\band\b|&", head) if re.search(r"[a-z]{2}", part))
            self.items.append((r.id, set(_WORD.findall(head)), set(_WORD.findall(first)),
                               {int(y) for y in YEAR_RE.findall(raw)}, suffixes, n_authors))
            if r.label and not re.fullmatch(r"\[?\d+[\].]?", r.label):
                self.labels.setdefault(_label_key(r.label), r.id)

    def by_label(self, text: str) -> int | None:
        return self.labels.get(_label_key(text)) if self.labels else None

    def lookup(self, surname: str, year: int, suffix: str | None, second: str | None = None,
               et_al: bool = False) -> int | None:
        words = _WORD.findall(ascii_fold(surname).lower())
        second_words = _WORD.findall(ascii_fold(second).lower()) if second else []
        if not words:
            return None
        cands = []
        for rid, head_words, first_words, years, suffixes, n_authors in self.items:
            if year not in years or not all(w in head_words for w in words):
                continue
            if second_words and not all(w in head_words for w in second_words):
                continue
            cands.append((0 if words[-1] in first_words else 1, rid, suffixes, n_authors))
        if not cands:
            return None
        rank = min(c[0] for c in cands)
        cands = [c for c in cands if c[0] == rank]
        if suffix and len(cands) > 1:
            exact = [c[1] for c in cands if f"{year}{suffix}" in c[2]]
            if len(exact) == 1:
                return exact[0]
            ordered = sorted(c[1] for c in cands)
            idx = ord(suffix) - ord("a")
            if 0 <= idx < len(ordered):
                return ordered[idx]
        if len(cands) > 1 and not second_words:
            # "Creswell et al., 2022" vs "Creswell & Shanahan, 2022": et al. means three or more authors,
            # a bare surname means a single author
            fit = [c for c in cands if (c[3] >= 3 if et_al else c[3] <= 1)]
            cands = fit or cands
        return min(c[1] for c in cands)


def _group_ids(content: str, ay_index: _AuthorYearIndex) -> list[int]:
    """Reference ids for the inside of "(Yao et al., 2023; Chen et al., 2023a, b)" or "[Agashe et al., 2023]"."""
    rid = ay_index.by_label(content)
    if rid is not None:
        return [rid]
    found: list[int] = []
    last = None
    for part in re.split(r"[;；]", content):
        rid = ay_index.by_label(part)
        if rid is not None:
            found.append(rid)
            continue
        if last and re.fullmatch(r"\s*[a-z]\s*", part):  # "(Chen et al., 2023a; b)"
            rid = ay_index.lookup(last[0], last[1], part.strip(), last[2], last[3])
            found += [rid] if rid is not None else []
            continue
        bare_year = re.fullmatch(r"\s*((?:19|20)\d{2})([a-z])?\s*", part)
        if last and bare_year:  # "(Schmidhuber, 1987; 1993a)"
            rid = ay_index.lookup(last[0], int(bare_year.group(1)), bare_year.group(2), last[2], last[3])
            found += [rid] if rid is not None else []
            continue
        for im in _AY_ITEM.finditer(part):
            surname, second, year = im.group(1), im.group(2), int(im.group(3))
            et_al = "et al" in im.group(0)
            rid = ay_index.lookup(surname, year, im.group(4), second, et_al)
            found += [rid] if rid is not None else []
            last = (surname, year, second, et_al)
            for sm in _EXTRA_SUFFIX.finditer(part[im.end():im.end() + 12]):  # "2023a,b"
                rid = ay_index.lookup(surname, year, sm.group(1), second, et_al)
                found += [rid] if rid is not None else []
        for im in _ZH_AY.finditer(part):
            rid = ay_index.lookup(im.group(1), int(im.group(2)), im.group(3))
            found += [rid] if rid is not None else []
    return found


def _narrative_ids(m: re.Match, ay_index: _AuthorYearIndex) -> list[int]:
    """"Yao et al. (2023)", "Wang et al. (2023a; b)", "Park et al. [2023]"."""
    surname, second, year, rest = m.group(1), m.group(2), int(m.group(3)), m.group(5) or ""
    et_al = "et al" in m.group(0)
    found = []
    rid = ay_index.lookup(surname, year, m.group(4), second, et_al)
    found += [rid] if rid is not None else []
    for sm in _EXTRA_SUFFIX.finditer(rest):
        rid = ay_index.lookup(surname, year, sm.group(1), second, et_al)
        found += [rid] if rid is not None else []
    for ym in re.finditer(r"((?:19|20)\d{2})([a-z])?", rest):
        rid = ay_index.lookup(surname, int(ym.group(1)), ym.group(2), second, et_al)
        found += [rid] if rid is not None else []
    return found


def extract_citations(paragraphs: list[Paragraph], refs: list[Reference], lang: str) -> tuple[list[Citation], str]:
    """Citing sentences and the reference ids they point to.

    Numeric markers ([3], [1-4]) count only when the reference list is numbered or when the text has no author-year
    citations at all: in an author-year paper "[1]" is a list index, an equation tag or an accessibility-tree id.
    """
    ref_ids = {r.id for r in refs}
    numbered_list = any(re.fullmatch(r"\[?\d+[\].]?", r.label or "") for r in refs)
    ay_index = _AuthorYearIndex(refs) if refs else None
    hits = []  # (paragraph, sentence index, sentences, numeric ids, numeric markers, author-year ids, author-year markers)
    n_numeric = n_ay = 0

    for p in paragraphs:
        if p.kind not in ("body", "caption", "abstract", "aux"):
            continue
        sents = split_sentences(p.text, lang)
        for si, sent in enumerate(sents):
            num_ids: list[int] = []
            num_markers: list[str] = []
            for m in NUM_CITE_RE.finditer(sent):
                nums = expand_numbers(m.group(1))
                if not nums or 0 in nums:
                    continue
                if ref_ids:
                    nums = [n for n in nums if n in ref_ids]
                    if not nums:
                        continue
                num_markers.append(m.group(0))
                num_ids.extend(nums)
            ay_ids: list[int] = []
            ay_markers: list[str] = []
            if ay_index is not None:
                spans: list[tuple[int, int]] = []
                for m in list(_AY_PAREN.finditer(sent)) + list(_AY_BRACKET.finditer(sent)):
                    found = _group_ids(m.group(1), ay_index)
                    if found:
                        ay_ids.extend(found)
                        ay_markers.append(m.group(0))
                        spans.append(m.span())
                for m in _AY_NARRATIVE.finditer(sent):
                    if any(a <= m.start(3) < b for a, b in spans):
                        continue
                    found = _narrative_ids(m, ay_index)
                    if found:
                        ay_ids.extend(found)
                        ay_markers.append(m.group(0))
            if num_ids or ay_ids:
                hits.append((p, si, sents, num_ids, num_markers, ay_ids, ay_markers))
                n_numeric += len(num_markers)
                n_ay += len(ay_markers)

    use_numeric = numbered_list or n_ay == 0
    citations: list[Citation] = []
    for p, si, sents, num_ids, num_markers, ay_ids, ay_markers in hits:
        ids = (num_ids if use_numeric else []) + ay_ids
        if not ids:
            continue
        markers = (num_markers if use_numeric else []) + ay_markers
        context = (sents[si - 1] + " " + sents[si]) if si > 0 else sents[si]
        citations.append(Citation(
            id=len(citations) + 1, paragraph_id=p.id, page=p.page, section=p.section,
            sentence=sents[si], context=context, markers=list(dict.fromkeys(markers)), ref_ids=list(dict.fromkeys(ids)),
        ))
    if use_numeric and n_numeric and n_numeric >= n_ay:
        style = "numeric"
    else:
        style = "author-year" if n_ay else "unknown"
    return citations, style
