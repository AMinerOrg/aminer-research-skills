"""Benchmark helpers with full-qrel denominators and unmodified predictions."""
import collections
import math
import random
import re
import statistics
from urllib.parse import urlsplit

from .util import ValidationError


def bm25_index(corpus):
    postings = collections.defaultdict(list)
    lengths = []
    for index, document in enumerate(corpus):
        terms = re.findall(r'[a-z0-9]+', (document['title'] + ' ' + document['text']).casefold())
        counts = collections.Counter(terms)
        lengths.append(len(terms))
        for term, frequency in counts.items():
            postings[term].append((index, frequency))
    return postings, lengths, statistics.mean(lengths)


def bm25_retrieve(query, corpus, index, limit=20, k1=1.2, b=.75):
    postings, lengths, average = index
    scores = collections.defaultdict(float)
    for term in sorted(set(re.findall(r'[a-z0-9]+', query.casefold()))):
        rows = postings.get(term, [])
        idf = math.log(1 + (len(corpus) - len(rows) + .5) / (len(rows) + .5))
        for position, frequency in rows:
            scores[position] += idf * frequency * (k1 + 1) / (frequency + k1 * (1 - b + b * lengths[position] / average))
    ordered = sorted(scores, key=lambda position: (-scores[position], corpus[position]['_id']))[:limit]
    return [(corpus[position], scores[position]) for position in ordered]


def ranking_metrics(ids, case, k=5):
    """Use all eligible gold units, even when retrieval missed them."""
    gold = case['qrels']
    eligible = set(case['eligible_ids'])
    units = {identity: identity for identity in set(gold) | eligible}
    for group in case.get('duplicate_groups', []):
        for identity in group:
            units[identity] = min(group)
    ideal = {}
    for identity, grade in gold.items():
        if identity in eligible:
            key = units[identity]
            ideal[key] = max(ideal.get(key, 0), grade)
    candidates = {item['id']: item for item in case['request']['candidates']}
    seen, gains, violations, duplicates, invalid = set(), [], 0, 0, 0
    for identity in ids[:k]:
        unit = units.get(identity, identity)
        known = identity in candidates
        invalid += not known
        violations += identity not in eligible or not known
        duplicates += unit in seen
        grade = gold.get(identity, 0) if known and identity in eligible and unit not in seen else 0
        gains.append(grade)
        seen.add(unit)
    def dcg(grades):
        return sum((2 ** grade - 1) / math.log2(rank + 2) for rank, grade in enumerate(grades[:k]))
    idcg = dcg(sorted(ideal.values(), reverse=True))
    positives = sum(grade > 0 for grade in ideal.values())
    hits = sum(grade > 0 for grade in gains)
    domains = [urlsplit(candidates[identity].get('url') or '').hostname for identity in ids[:k] if identity in candidates]
    domains = [domain for domain in domains if domain]
    return {
        'ndcg_at_5': dcg(gains) / idcg if idcg else 0,
        'precision_at_5': hits / k,
        'recall_at_5': hits / positives if positives else 0,
        'mrr_at_5': next((1 / (rank + 1) for rank, grade in enumerate(gains) if grade > 0), 0),
        'constraint_violation_rate': violations / len(ids[:k]) if ids[:k] else 0,
        'duplicate_rate': duplicates / len(ids[:k]) if ids[:k] else 0,
        'invalid_id_rate': invalid / len(ids[:k]) if ids[:k] else 0,
        'returned_count': len(ids[:k]), 'gold_positive_units': positives,
        'informative_query': bool(positives),
        'domain_diversity': len(set(domains)) / len(domains) if domains else None,
    }


def contract_checks(output, case):
    expected = case.get('expected', {})
    if 'ranked_results' in output:
        ids = [item['id'] for item in output['ranked_results']]
        review = {item['id'] for item in output['review_required']}
        excluded = {item['id'] for item in output['excluded_results']}
        merged = len(output['audit']['deduplication'])
    else:
        ids = output.get('ranked_ids', [])
        review, excluded = set(output.get('review_ids', [])), set(output.get('excluded_ids', []))
        merged = None
    checks = {
        'max_k': len(ids) <= case['request']['top_k'],
        'known_unique_ids': len(ids) == len(set(ids)) and set(ids) <= {item['id'] for item in case['request']['candidates']},
        'only_eligible_ranked': set(ids) <= set(case['eligible_ids']),
        'disjoint_dispositions': not (set(ids) & (review | excluded) or review & excluded),
    }
    for key, value in expected.items():
        if key == 'first_id':
            # A different representative of the same annotated document is valid.
            acceptable={value}
            for group in case.get('duplicate_groups', []):
                if value in group:
                    acceptable.update(group)
            checks[key] = bool(ids) and ids[0] in acceptable
        elif key == 'review_ids':
            checks[key] = set(value) <= review
        elif key == 'excluded_ids':
            checks[key] = set(value) <= excluded
        elif key == 'must_include_ids':
            checks[key] = set(value) <= set(ids)
        elif key == 'returned_count':
            checks[key] = len(ids) == value
        elif key == 'duplicate_count' and merged is not None:
            checks[key] = merged == value
    return checks


def aggregate(rows):
    if not rows:
        return {'case_count': 0}
    result = {'case_count': len(rows)}
    for key in ('ndcg_at_5', 'precision_at_5', 'recall_at_5', 'mrr_at_5', 'constraint_violation_rate',
                'duplicate_rate', 'invalid_id_rate', 'latency_ms', 'returned_count'):
        values = [row[key] for row in rows if row.get(key) is not None]
        result[key] = statistics.mean(values) if values else None
    informative = [row for row in rows if row['informative_query']]
    result['informative_case_count'] = len(informative)
    result['ndcg_at_5_informative'] = statistics.mean(row['ndcg_at_5'] for row in informative) if informative else None
    contracts = [row['contract_pass'] for row in rows if row.get('contract_pass') is not None]
    result['contract_pass_rate'] = statistics.mean(contracts) if contracts else None
    return result


def paired_bootstrap(rows_a, rows_b, metric='ndcg_at_5', repeats=2000, seed=20261130):
    left, right = {row['case_id']: row for row in rows_a}, {row['case_id']: row for row in rows_b}
    if set(left) != set(right) or not left:
        raise ValidationError('Paired comparison requires identical nonempty case IDs')
    differences = [left[key][metric] - right[key][metric] for key in sorted(left)]
    rng = random.Random(seed)
    samples = sorted(statistics.mean(rng.choices(differences, k=len(differences))) for _ in range(repeats))
    return {'metric': metric, 'paired_queries': len(differences), 'mean_delta_a_minus_b': statistics.mean(differences),
            'ci95_low': samples[int(.025 * repeats)], 'ci95_high': samples[min(repeats - 1, int(.975 * repeats))],
            'bootstrap_resamples': repeats, 'seed': seed}
