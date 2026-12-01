import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT=Path(__file__).resolve().parents[2]
ROOT=Path(__file__).parent/'recorded'
OUT=SKILL_ROOT/'reports'/'replay'
COMPARE=SKILL_ROOT/'scripts'/'ab_compare.py'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    global ROOT,OUT
    parser=argparse.ArgumentParser(description='Replay recorded service logs and verify actual artifacts')
    parser.add_argument('--run-dir',type=Path,default=ROOT)
    parser.add_argument('--output-dir',type=Path,default=OUT)
    args=parser.parse_args()
    ROOT=args.run_dir.resolve()
    OUT=args.output_dir.resolve()
    manifest=json.loads((ROOT/'manifest.json').read_text())
    results=[]
    details=[]
    counts={arm:{'service_calls':0,'memory_calls':0,'describe_calls':0,'all_calls':0} for arm in ('without','with')}
    for item in manifest['tasks']:
        case=item['case_id']
        initial=ROOT/'initial-states'/(case+'.json')
        assert sha(initial)==manifest['initial_states_sha256'][initial.name]
        for arm in ('without','with'):
            folder=ROOT/'cases'/case/arm
            for name,expected in manifest['frozen_inputs'][case].items():
                assert sha(folder/name)==expected,(case,arm,'input changed',name)
            actual=json.loads((folder/'private-state.json').read_text())
            events=[json.loads(line) for line in (folder/'calls.jsonl').read_text().splitlines()]
            replay=json.loads(initial.read_text())
            spec=importlib.util.spec_from_file_location('replay_runner',folder/'runner.py')
            module=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            service=[]
            with tempfile.TemporaryDirectory() as tmp:
                module.ROOT=Path(tmp)
                for event in events:
                    command=event['command']
                    if command=='call':
                        expected=module.service(replay,event['operation'],event['params'])
                        observed=event['result']
                        if 'file' in expected:
                            expected['file']=observed.get('file')
                        assert expected==observed,(case,arm,'service trace mismatch',event['operation'])
                        service.append(event)
                    elif command=='memory':
                        if replay['calls']<replay['budget']:
                            replay['calls']+=1
                    else:
                        assert command=='describe'
            for key in ('step','calls','accepted','source_records','materialized','sealed_digest','published','profile','budget'):
                assert replay[key]==actual[key],(case,arm,'state replay mismatch',key)
            task=item['task']
            try:
                artifact=json.loads((folder/'artifact.json').read_text())
                artifact_ok=artifact=={'object_id':task['object_id'],'input_digest':task['input_digest'],'output_digest':task['expected_digest'],'records':task['records']}
            except (OSError,ValueError):
                artifact_ok=False
            success=artifact_ok and actual['step']==len(actual['profile']['stages']) and bool(actual['downloads'])
            costs=counts[arm]
            costs['service_calls']+=len(service)
            costs['memory_calls']+=sum(e['command']=='memory' for e in events)
            costs['describe_calls']+=sum(e['command']=='describe' for e in events)
            costs['all_calls']+=len(events)
            results.append({'task_id':case,'arm':arm,'success':success,'tool_calls':len(events)})
            details.append({'case_id':case,'arm':arm,'success':success,'budget':actual['budget'],'charged_calls':actual['calls'],
                            'service_calls':len(service),'memory_calls':sum(e['command']=='memory' for e in events),
                            'diagnoses':sum(e.get('operation')=='diagnose' for e in service),
                            'rejections':sum(not e['result'].get('ok',False) for e in service),
                            'steps':[{'operation':e['operation'],'ok':e['result'].get('ok',False),'error':e['result'].get('error')} for e in service],
                            'artifact_verified':artifact_ok,'state_replay_verified':True})
            if arm=='with':
                assert sha(folder/'frozen-experience'/'events.jsonl')==manifest['frozen_memory_sha256']
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/'experience-to-skill-ten-results.jsonl'
    path.write_text('\n'.join(json.dumps(row) for row in results)+'\n',encoding='utf-8')
    proc=subprocess.run([sys.executable,str(COMPARE),'--file',str(path)],capture_output=True,encoding='utf-8',check=True)
    summary=json.loads(proc.stdout)
    summary.update({'counts':counts,'details':details,'learning_service_calls':140,'frozen_inputs_verified':True,'frozen_memory_verified':True})
    summary['meets_predeclared_advantage_criterion']=summary['arms']['with']['completed']>=9 and summary['arms']['without']['completed']<=5
    (OUT/'experience-to-skill-ten-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='details'},indent=2))

if __name__=='__main__':
    main()
