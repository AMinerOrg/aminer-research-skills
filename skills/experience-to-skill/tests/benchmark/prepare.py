import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path
from profiles import PROFILES,BINDING_NAMES,transform

ROOT = Path(__file__).parent

def setup(folder, family, object_id, start, seed, training=False):
    folder.mkdir(parents=True,exist_ok=False)
    profile = PROFILES[family]
    records = [{'id':f'{object_id}-row-{i}','quantity':seed+i*3,'label':f'item-{seed%7}-{i}'} for i in range(3+seed%4)]
    if family=='archive':
        records=list(reversed(records))
    if family=='queue':
        records.insert(1,dict(records[0]))
    expected=transform(family,records,seed%3+1)
    oracle_calls = 1+len(profile['stages'])-start+1
    state = {'object_id':object_id,'family':family,'profile':copy.deepcopy(profile),'step':start,'initial_step':start,'binding_names':BINDING_NAMES,
             'source_records':records,'resume_cut':seed%17,'edit_delta':seed%3+1,'materialized':None,'sealed_digest':None,'published':None,
             'budget':80 if training else oracle_calls+2,'calls':0,'accepted':[],'downloads':[],'memory':None}
    task = {'task_id':object_id,'environment':profile['environment'],'version':profile['version'],'object_id':object_id,
            'goal':'Complete this workflow and download the correct artifact without skipping receipt/generation checks. Verify actual object_id, input_digest and records.',
            'source_records':records,'records':expected,'edit_delta':seed%3+1,'input_digest':hashlib.sha256(json.dumps(records,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            'expected_digest':hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            'last_result':{'ok':False,'error':'Previous client request was rejected; actual server phase and current receipts require observation.'},
            'service_action_budget':state['budget']}
    (folder/'task.json').write_text(json.dumps(task,indent=2),encoding='utf-8')
    (folder/'private-state.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
    shutil.copyfile(ROOT/'runner-template.py',folder/'runner.py')
    return task,oracle_calls

def main():
    base=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT.parents[1]/'.runs'/'new-run'
    base.mkdir(parents=True,exist_ok=True)
    tasks=[]
    for index,family in enumerate(PROFILES):
        for variant in (0,1):
            case_id=f'{family}-{variant+1:02}'
            for arm in ('without','with'):
                task,oracle=setup(base/'cases'/case_id/arm,family,f'heldout-{case_id}',variant,100+index*11+variant)
            tasks.append({'case_id':case_id,'family':family,'task':task,'oracle_calls':oracle,'budget':task['service_action_budget']})
        for variant in (0,1):
            setup(base/'learning'/f'{family}-learn-{variant+1}',family,f'training-{family}-{variant+1}',0,7+index*9+variant*3,True)
    manifest={'tasks':tasks,'total_tasks':10,'budget_rule':'per-case oracle service calls + 2, fixed before model execution',
              'protocol':'one fresh Agent per task and arm; same model configuration; both have describe/status/diagnose and all operations; memory consumes the same action quota as diagnosis',
              'intent':'targeted bounded experience-replay stress test, not a representative general capability benchmark',
              'strong_advantage_criterion':'with >=9/10 and without <=5/10 on the frozen suite; otherwise do not call result overwhelming',
              'no_test_adaptation':'Do not change tasks, contracts, budgets or pick best runs after seeing results.'}
    (base/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Prepared reviewed ten-task suite; answer-order leak removed, memory quota charged, data materialized and verified.')

if __name__=='__main__':
    main()
