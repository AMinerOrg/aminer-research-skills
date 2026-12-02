"""解析结果数据结构（全部可 JSON 序列化）。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Paragraph:
    id: int
    page: int  # 1-based
    section: str
    text: str
    kind: str = "body"  # body | abstract | caption | aux (table / footnote / figure text)
    back_matter: bool = False  # after the reference list (appendices, checklists, ...)


@dataclass
class Reference:
    id: int  # 文献表中的序号（数字制即 [n] 的 n；作者-年份制为出现顺序）
    raw: str
    label: str = ""  # 原始标签，如 "[12]"、"12."；作者-年份制为空
    # 结构化字段（由 LLM / 规则 / BibTeX 填充）
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    doi: str = ""
    arxiv: str = ""
    url: str = ""
    kind: str = ""  # journal | conference | preprint | book | thesis | web | software | dataset | other


@dataclass
class Citation:
    """文中一处引用句。"""

    id: int
    paragraph_id: int
    page: int
    section: str
    sentence: str
    context: str
    markers: list[str]
    ref_ids: list[int]


@dataclass
class Section:
    title: str
    level: int
    page: int


@dataclass
class ParsedDocument:
    title: str = ""
    lang: str = "en"  # en | zh
    pages: int = 0
    source: str = "pdf"  # pdf | text | bib
    citation_style: str = "unknown"  # numeric | author-year | superscript | unknown
    paragraphs: list[Paragraph] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    references: list[Reference] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    references_text: str = ""  # 参考文献区原文（规则切分失败时交给 LLM）
    warnings: list[str] = field(default_factory=list)
    # 正文之外被跳过的文字（表格、脚注、图内文字）：只用于判断“列而未引”，不进入引用句
    aux_paragraphs: list[Paragraph] = field(default_factory=list)
