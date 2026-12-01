import argparse
import os
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

SKILL_ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description='Validate and freeze learned rules into a fresh run')
parser.add_argument('--run-dir',type=Path,required=True)
parser.add_argument('--store',type=Path)
parser.add_argument('--evidence-dir',type=Path)
args=parser.parse_args()
BASE=args.run_dir.resolve()
STORE=args.store.resolve() if args.store else BASE/'learned-store'
EVIDENCE=args.evidence_dir.resolve() if args.evidence_dir else BASE/'learning'
SCRIPT=SKILL_ROOT/'scripts'/'experience.py'
spec=importlib.util.spec_from_file_location('experience_module',SCRIPT)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
episodes,rules,_,_=module.load(STORE)
assert len(episodes)==10 and len(rules)==5
checks=0
for observed in sorted(EVIDENCE.glob('*/observed.json')):
    trace=json.loads(observed.read_text())
    task=trace['task']
    candidates=[wrapper['rule'] for wrapper in rules.values() if wrapper['rule']['scope']==trace['scope']]
    assert len(candidates)==1
    rule=candidates[0]
    assert rule['status']=='verified' and len(rule['action_map'])==5
    current=None
    for event in trace['calls']:
        result=event['result']
        op=event['operation']
        if event['command']=='call' and result.get('ok') and op not in ('status','diagnose'):
            advice=module.resolve_action(rule,current,task)
            assert advice['applicable'] and advice['operation']==op and advice['params']==event['params'], (observed,op,'unfaithful action card')
            checks+=1
        if result.get('ok') and all(key in result for key in ('phase','bindings','object_id','environment','version')):
            current=result
assert checks==50
journal=STORE/'events.jsonl'
digest=hashlib.sha256(journal.read_bytes()).hexdigest()
manifest_path=BASE/'manifest.json'
manifest=json.loads(manifest_path.read_text())
for item in manifest['tasks']:
    folder=BASE/'cases'/item['case_id']/'with'
    store=folder/'frozen-experience'
    store.mkdir(exist_ok=False)
    shutil.copyfile(journal,store/'events.jsonl')
    state_path=folder/'private-state.json'
    state=json.loads(state_path.read_text())
    assert state['calls']==0
    state['memory']={'script':os.path.relpath(SCRIPT,folder),'store':'frozen-experience'}
    state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
manifest['frozen_memory_sha256']=digest
manifest['training_card_checks']=checks
manifest['skill_runtime_sha256']=hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print(json.dumps({'episodes':len(episodes),'verified_rules':len(rules),'training_card_checks':checks,'frozen_with_stores':10}))
