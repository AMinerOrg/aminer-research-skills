# -*- coding: utf-8 -*-
"""离线单元测试：不发起任何网络请求。

运行：
    python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))

from normalize import (                                    # noqa: E402
    fix_mojibake, norm_title, title_similarity, split_authors,
    author_overlap, coverage_kind, doi_format_ok, has_placeholder,
    detect_garbled, extract_doi, extract_arxiv, arxiv_id_ok,
)
from extract import (                                       # noqa: E402
    parse_bibtex, parse_text, parse_json, parse_ris, Ref,
)
from judge import (                                        # noqa: E402
    judge, VERIFIED, LIKELY_REAL, NEEDS_REVIEW, LIKELY_FAKE, FABRICATED,
)
from sources import Candidate                              # noqa: E402


class TestNormalize(unittest.TestCase):
    def test_fix_mojibake(self):
        self.assertEqual(fix_mojibake('Timothâ€™e'), "Timoth'e")
        self.assertEqual(fix_mojibake('MÃ¼ller'), 'Müller')

    def test_detect_garbled(self):
        self.assertTrue(detect_garbled('Kr\u00e4ger â€“ study')[0])
        self.assertFalse(detect_garbled('Krüger study')[0])

    def test_norm_title_ignores_case_and_punct(self):
        self.assertEqual(norm_title('Attention Is All You Need!'),
                         norm_title('attention is all you need'))

    def test_title_similarity_high_for_minor_diff(self):
        a = 'Attention Is All You Need'
        b = 'Attention is all you need.'
        self.assertGreater(title_similarity(a, b), 0.95)

    def test_title_similarity_low_for_different(self):
        a = 'Attention Is All You Need'
        b = 'Diffusion Models Beat GANs on Image Synthesis'
        self.assertLess(title_similarity(a, b), 0.4)

    def test_split_authors_bibtex_and(self):
        self.assertEqual(split_authors('Vaswani, Ashish and Shazeer, Noam'),
                         ['vaswani', 'shazeer'])

    def test_split_authors_drops_etal(self):
        self.assertEqual(split_authors('Du, Caifan and others'), ['du'])

    def test_author_overlap_tolerates_truncation(self):
        self.assertEqual(author_overlap(['vaswani'], ['vaswani', 'shazeer']), 1.0)

    def test_coverage_kind(self):
        self.assertEqual(coverage_kind('https://github.com/meta-llama/llama3'), 'software')
        self.assertEqual(coverage_kind('https://doi.org/10.5281/zenodo.1'), 'institutional')
        self.assertIsNone(coverage_kind('https://example.org/paper'))

    def test_doi_format(self):
        self.assertTrue(doi_format_ok('10.1007/978-3-642-04346-8_62'))
        self.assertTrue(doi_format_ok('10.5555/3295222.3295349'))
        self.assertFalse(doi_format_ok('doi:10.1000'))
        self.assertFalse(doi_format_ok(''))

    def test_placeholder(self):
        self.assertTrue(has_placeholder('arXiv:2402.XXXX, 2024'))
        self.assertFalse(has_placeholder('arXiv:2402.13144, 2024'))

    def test_extract_identifiers(self):
        self.assertEqual(extract_doi('see 10.1145/3292500.3330701.'), '10.1145/3292500.3330701')
        self.assertEqual(extract_arxiv('arXiv:2302.13971v2'), '2302.13971')


class TestExtract(unittest.TestCase):
    BIB = '''
@article{a1,
  title = {A Study of {Nested} Braces in Titles},
  author = {Smith, John and Doe, Jane},
  journal = {Journal of Tests},
  year = {2020},
  doi = {10.1000/xyz123}
}
@inproceedings{a2,
  title = {Second Paper},
  author = {Lee, Kai},
  booktitle = {Proc. of Testing},
  year = {2021}
}
'''

    def test_parse_bibtex_count_and_fields(self):
        refs = parse_bibtex(self.BIB)
        self.assertEqual(len(refs), 2)
        self.assertEqual(refs[0].key, 'a1')
        self.assertIn('Nested', refs[0].title)
        self.assertEqual(refs[0].authors, ['smith', 'doe'])
        self.assertEqual(refs[0].year, 2020)
        self.assertEqual(refs[0].doi, '10.1000/xyz123')

    def test_parse_text_numbered(self):
        text = """[1] Smith, J. A Great Paper About Things. Journal, 2020.
[2] Lee, K. Another Paper With Enough Length. Conf, 2021.
[3] Wang, L. Third Paper That Is Long Enough. arXiv, 2022."""
        refs = parse_text(text)
        self.assertEqual(len(refs), 3)
        self.assertEqual(refs[1].year, 2021)

    RIS = """TY  - JOUR
TI  - Attention is all you need
AU  - Vaswani, Ashish
AU  - Shazeer, Noam
PY  - 2017
JO  - Advances in Neural Information Processing Systems
DO  - 10.5555/3295222.3295349
ER  -

TY  - ELEC
TI  - Generative agents interactive simulacra of human behavior
AU  - Park, Joon Sung
PY  - 2023
UR  - https://arxiv.org/abs/2304.03442
AN  - arXiv:2304.03442
ER  -
"""

    def test_parse_ris_fields(self):
        refs = parse_ris(self.RIS)
        self.assertEqual(len(refs), 2)
        self.assertEqual(refs[0].title, 'Attention is all you need')
        self.assertEqual(refs[0].authors, ['vaswani', 'shazeer'])
        self.assertEqual(refs[0].year, 2017)
        self.assertIn('Neural Information', refs[0].venue)
        self.assertEqual(refs[0].doi, '10.5555/3295222.3295349')

    def test_parse_ris_extracts_arxiv_from_an(self):
        refs = parse_ris(self.RIS)
        self.assertEqual(refs[1].arxiv, '2304.03442')
        self.assertEqual(refs[1].url, 'https://arxiv.org/abs/2304.03442')

    def test_parse_ris_tolerates_missing_er(self):
        # 最后一条缺 ER 也要收尾，不能整条丢掉
        refs = parse_ris('TY  - JOUR\nTI  - Truncated Record Title Here\nPY  - 2021\n')
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].title, 'Truncated Record Title Here')

    def test_parse_json(self):
        text = '[{"title": "X Paper", "authors": "Smith, John", "year": 2020}]'
        refs = parse_json(text)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].title, 'X Paper')
        self.assertEqual(refs[0].authors, ['smith'])


def cand(**kw):
    base = dict(source='crossref', title='', authors=[], year=None, venue='', doi='', url='')
    base.update(kw)
    return Candidate(**base)


class TestJudge(unittest.TestCase):
    def test_verified_when_all_match(self):
        ref = Ref(key='a', title='Attention Is All You Need', authors=['vaswani'],
                  year=2017, venue='NeurIPS')
        cands = [cand(title='Attention is all you need', authors=['vaswani', 'shazeer'],
                      year=2017, venue='NeurIPS')]
        v = judge(ref, cands, {'crossref': 'ok'})
        self.assertEqual(v.status, VERIFIED)
        self.assertGreaterEqual(v.score, 0.82)

    def test_author_swap_is_fake(self):
        """标题对上、作者全不对：这是作者调包，必须判假而非「待复核」。"""
        ref = Ref(key='b', title='Attention Is All You Need', authors=['zhang'],
                  year=2017, venue='NeurIPS')
        cands = [cand(title='Attention Is All You Need', authors=['vaswani', 'shazeer'],
                      year=2017, venue='NeurIPS')]
        v = judge(ref, cands, {'crossref': 'ok'})
        self.assertEqual(v.status, LIKELY_FAKE)
        self.assertIn('作者调包', ' '.join(v.reasons))

    def test_placeholder_is_fabricated(self):
        ref = Ref(key='c', title='X Paper', raw='arXiv preprint arXiv:2401.XXXX, 2024')
        v = judge(ref, [], {'crossref': 'empty'})
        self.assertEqual(v.status, FABRICATED)

    def test_no_hit_is_not_fake(self):
        """查不到不得判假，这是本工具最重要的口径。"""
        ref = Ref(key='d', title='An Obscure Regional Monograph', authors=['li'], year=1999)
        v = judge(ref, [], {'crossref': 'empty', 'openalex': 'empty'})
        self.assertEqual(v.status, NEEDS_REVIEW)

    def test_all_sources_failed_is_not_fake(self):
        ref = Ref(key='e', title='Some Paper', authors=['wang'], year=2022)
        v = judge(ref, [], {'crossref': 'error: timeout', 'openalex': 'error: HTTP 429'})
        self.assertEqual(v.status, NEEDS_REVIEW)
        self.assertIn('查询失败', ' '.join(v.reasons))

    def test_dissimilar_candidates_are_not_fake(self):
        """返回的记录标题明显不同：说明没找到同一条文献，不能据此判假。

        回归用例：只有 Crossref 可用时（其他源 429/403），检索噪声会压低分数，
        旧逻辑把低分直接映射成 LIKELY_FAKE，连 Llama 这样的真实论文都会被判假。
        """
        ref = Ref(key='j', title='Llama: Open and Efficient Foundation Language Models',
                  authors=['touvron'], year=2023)
        cands = [cand(title='Efficient Training and Inference for Long Sequences',
                      authors=['zhang'], year=2022, venue='ACL')]
        v = judge(ref, cands, {'crossref': 'ok(3)'})
        self.assertEqual(v.status, NEEDS_REVIEW)
        # 状态与分数必须自洽：待复核不落在判假区间，原始分另存 raw_score
        self.assertGreaterEqual(v.score, 0.40)
        self.assertLess(v.signals['raw_score'], 0.40)

    def test_partial_match_with_conflict_is_not_fake(self):
        """标题部分相似、作者与年份都对不上：更像元数据有误，仍需人工核对。"""
        ref = Ref(key='k', title='Self-Evaluation Improves Selective Generation in Large Language Models',
                  authors=['ren'], year=2023)
        cands = [cand(title='Confidence Elicitation in Large Language Models',
                      authors=['kadavath'], year=2022)]
        v = judge(ref, cands, {'crossref': 'ok(3)'})
        self.assertEqual(v.status, NEEDS_REVIEW)

    def test_arxiv_id_accepts_both_schemes(self):
        for ok in ('2401.12345', '2304.03442v2', 'cs/0112017', 'hep-th/9901001',
                   'math.GT/0309136'):
            self.assertTrue(arxiv_id_ok(ok), ok)

    def test_arxiv_id_rejects_junk(self):
        for bad in ('', 'not-an-id', '2401', 'cs/011201', 'arXiv:2401.12345'):
            self.assertFalse(arxiv_id_ok(bad), bad)

    def test_legacy_arxiv_id_is_not_fabricated(self):
        # 旧式编号是合法编号，不能零检索判成结构性编造
        ref = Ref(key='l1', raw='He, K. Deep residual learning. arXiv:cs/0112017',
                  title='Deep residual learning', authors=['he'], year=2001,
                  arxiv='cs/0112017')
        v = judge(ref, [], {'crossref': 'empty'})
        self.assertNotEqual(v.status, FABRICATED)

    def test_coverage_boundary_protects_dataset(self):
        ref = Ref(key='f', title='A Dataset Paper', authors=['li'], year=2024,
                  url='https://zenodo.org/records/123')
        v = judge(ref, [], {'crossref': 'empty'})
        self.assertEqual(v.status, NEEDS_REVIEW)
        self.assertIn('不能据此判假', ' '.join(v.reasons))

    def test_future_year_is_fabricated(self):
        ref = Ref(key='g', title='Future Paper', authors=['li'], year=2999)
        v = judge(ref, [], {'crossref': 'empty'})
        self.assertEqual(v.status, FABRICATED)

    def test_year_mismatch_lowers_score(self):
        base_ref = Ref(key='h', title='Attention Is All You Need', authors=['vaswani'], year=2017)
        good = [cand(title='Attention Is All You Need', authors=['vaswani'], year=2017)]
        bad = [cand(title='Attention Is All You Need', authors=['vaswani'], year=2025)]
        self.assertGreater(judge(base_ref, good, {'crossref': 'ok'}).score,
                           judge(base_ref, bad, {'crossref': 'ok'}).score)

    def test_garbled_note_added(self):
        ref = Ref(key='i', title='Some Paper', raw='Kr\u00e4ger â€“ Some Paper',
                  authors=['kruger'], year=2020)
        v = judge(ref, [], {'crossref': 'empty'})
        self.assertTrue(v.signals['garbled'])


class TestReport(unittest.TestCase):
    def test_render_does_not_crash(self):
        from report import render_markdown, render_json
        ref = Ref(key='x', title='T', authors=['a'], year=2020, raw='raw')
        v = judge(ref, [], {'crossref': 'empty'})
        rows = [{'ref': ref, 'verdict': v, 'source_status': {'crossref': 'empty'}}]
        meta = {'input': 'x.bib', 'sources': ['crossref'], 'time': 'now', 'version': '1.0.0'}
        md = render_markdown(rows, meta)
        js = render_json(rows, meta)
        self.assertIn('引用完整性审计报告', md)
        self.assertIn('"summary"', js)


if __name__ == '__main__':
    unittest.main(verbosity=2)
