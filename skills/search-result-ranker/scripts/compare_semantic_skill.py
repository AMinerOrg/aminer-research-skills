"""Compare same-model Codex+Skill with frozen bare-Codex outputs, all ten cases."""
import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ranker.benchmark import aggregate,contract_checks,ranking_metrics
from ranker.semantic import apply_semantic_order
from ranker.util import digest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--directory',type=Path,default=ROOT/'evaluation/benchmark-10')
    args=parser.parse_args()
    out=args.directory
    data=json.loads((out/'dataset.json').read_text(encoding='utf-8'))
    bare_manifest=json.loads((out/'bare-codex/manifest.json').read_text(encoding='utf-8'))
    skill_manifest=json.loads((out/'codex-plus-skill/manifest.json').read_text(encoding='utf-8'))
    by_run={name:{row['case_id']:row for row in manifest['results']} for name,manifest in
            [('bare_codex',bare_manifest),('codex_plus_skill',skill_manifest)]}
    results=[]
    (out/'semantic-outputs').mkdir(exist_ok=True)
    for case in data['cases']:
        for method,directory in [('bare_codex','bare-codex'),('codex_plus_skill','codex-plus-skill')]:
            run=by_run[method][case['id']]
            if not run['success']:
                raise ValueError(f'Missing actual model response for {case["id"]}/{method}')
            prediction=json.loads((out/directory/f'{case["id"]}.json').read_text(encoding='utf-8'))
            if method=='codex_plus_skill':
                start=time.perf_counter()
                response=apply_semantic_order(case['request'],prediction)
                latency=run['latency_ms']+(time.perf_counter()-start)*1000
                (out/'semantic-outputs'/f'{case["id"]}.json').write_text(json.dumps(response,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                ids=[item['id'] for item in response['ranked_results']]
                checks=contract_checks({**prediction,'ranked_ids':ids,
                    'review_ids':[item['id'] for item in response['review_required']],
                    'excluded_ids':[item['id'] for item in response['excluded_results']]},case)
            else:
                response=prediction
                latency=run['latency_ms']
                ids=prediction['ranked_ids']
                checks=contract_checks(prediction,case)
            results.append({'case_id':case['id'],'group':case['group'],'method':method,
                            **ranking_metrics(ids,case),'ranked_ids':ids,'latency_ms':latency,
                            'contract_pass':all(checks.values()),'contract_checks':checks})
    summary={group:{method:aggregate([row for row in results if row['method']==method and (group=='all' or row['group']==group)])
                    for method in ('bare_codex','codex_plus_skill')} for group in ('all','functional')}
    report={'date':'2026-11-30','cases':10,'model':'gpt-6.2-sol','reasoning_effort':'none',
            'dataset_hash':digest(data),'skill_text':skill_manifest['skill_text'],'summary':summary,'per_case':results,
            'test_design':{'dataset':'10 author-written functional cases','generations_per_case_per_condition':1}}
    (out/'semantic-comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (out/'per-case-results.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        keys=['case_id','method','ndcg_at_5','precision_at_5','recall_at_5','mrr_at_5','constraint_violation_rate',
              'duplicate_rate','returned_count','contract_pass','latency_ms']
        writer=csv.DictWriter(stream,fieldnames=keys,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
