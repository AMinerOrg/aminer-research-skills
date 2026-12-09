import json
import subprocess
import sys
from pathlib import Path
from profiles import PROFILES

ROOT=Path(__file__).parent
BASE=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'recorded'

def invoke(folder,op,params=None):
    command=[sys.executable,str(folder/'runner.py'),'call',op]
    if params is not None:
        path=folder/'driver-params.json'
        path.write_text(json.dumps(params),encoding='utf-8')
        command.extend(['--params-file',str(path)])
    proc=subprocess.run(command,capture_output=True,encoding='utf-8',check=True)
    return json.loads(proc.stdout)

def resolve(requirements,state,task):
    result={}
    for key,value in requirements.items():
        if isinstance(value,str) and value.startswith('$'):
            node={'state':state,'task':task}
            for part in value[1:].split('.'):
                node=node[part]
            value=node
        result[key]=value
    return result

def main():
    for folder in (BASE/'learning').iterdir():
        assert not (folder/'calls.jsonl').exists(), 'Collect into a newly prepared run directory'
    total=0
    for family,profile in PROFILES.items():
        for number in (1,2):
            folder=BASE/'learning'/f'{family}-learn-{number}'
            task=json.loads((folder/'task.json').read_text())
            state=invoke(folder,'status')
            for phase,operation,_,_ in profile['stages']:
                assert state['phase']==phase
                failed=invoke(folder,operation,{})
                assert failed['ok'] is False
                contract=invoke(folder,'diagnose')
                assert contract['operation']==operation
                state=invoke(folder,operation,resolve(contract['requirements'],state,task))
                assert state['ok'] is True
            response=invoke(folder,'download',{'artifact_id':state['bindings']['artifact_id']})
            actual=json.loads(Path(response['file']).read_text())
            assert actual=={'object_id':task['object_id'],'input_digest':task['input_digest'],'output_digest':task['expected_digest'],'records':task['records']}
            events=[json.loads(line) for line in (folder/'calls.jsonl').read_text().splitlines()]
            episode={'scope':{'environment':task['environment'],'version':task['version']},'task':task,'calls':events,
                     'verification':{'passed':True,'actual_artifact':actual,'expected_artifact':actual,'all_four_stages_completed':True},
                     'source':'Actual CLI invocations from this simulated deployment; all output records compared with independent task input.'}
            (folder/'observed.json').write_text(json.dumps(episode,indent=2),encoding='utf-8')
            total+=len(events)
    print(json.dumps({'learning_executions':10,'service_calls':total,'verified_artifacts':10}))

if __name__=='__main__':
    main()
