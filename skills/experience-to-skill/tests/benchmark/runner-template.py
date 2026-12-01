"""Local service interface. Use describe; do not read source/private state."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).parent

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def bindings(state):
    result={name: digest([state['object_id'], state['step'], name])[:24] for name in state['binding_names']}
    result['server_digest']=digest(state.get('materialized') or state['source_records'])
    result['resume_offset']=str(state['resume_cut'])
    result['wire_offset']=str(state['resume_cut']+8)
    return result

def materialize(state):
    source=state['source_records']
    family=state['family']
    if family=='archive':
        return sorted(source,key=lambda row:row['id'])
    if family=='queue':
        return list({row['id']:row for row in source}.values())
    if family=='snapshot':
        return [{**row,'quantity':row['quantity']+state['edit_delta']} for row in source]
    if family=='release':
        return [{**row,'released':True} for row in source]
    raw=json.dumps(source,sort_keys=True,separators=(',',':')).encode()
    prefix=raw[:state['resume_cut']]
    reconstructed=prefix+raw[len(prefix):]
    frame=b'FRAME'+reconstructed+b'END'
    return json.loads(frame[5:-3].decode())

@contextmanager
def lock():
    path=ROOT/'.service.lock'
    deadline=time.monotonic()+10
    while True:
        try:
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            os.close(fd)
            break
        except FileExistsError:
            if time.monotonic()>deadline:
                raise RuntimeError('service busy')
            time.sleep(.03)
    try:
        yield
    finally:
        path.unlink()

def public_description(state):
    source=state['profile']['descriptions']
    result={}
    for operation in sorted(source):
        result[operation]={}
        for key,value in sorted(source[operation].items()):
            if isinstance(value,list):
                value=sorted(value,key=lambda option:digest([operation,key,option]))
            result[operation][key]=value
    return result

def snapshot(state):
    stages = state['profile']['stages']
    return {'environment': state['profile']['environment'], 'version': state['profile']['version'], 'object_id': state['object_id'],
            'phase': stages[state['step']][0] if state['step'] < len(stages) else 'complete', 'bindings': bindings(state)}

def required(state):
    spec = state['profile']['stages'][state['step']][2]
    result = {}
    for key, value in spec.items():
        if isinstance(value,str) and value.startswith('$state.bindings.'):
            value = bindings(state)[value.rsplit('.',1)[1]]
        result[key] = value
    return result

def service(state, operation, params):
    if state['calls'] >= state['budget']:
        return {'ok': False, 'error': 'service action budget exhausted'}
    state['calls'] += 1
    if operation == 'status':
        return {'ok': True, **snapshot(state)}
    if operation == 'diagnose':
        if state['step'] >= len(state['profile']['stages']):
            return {'ok': True, 'phase': 'complete', 'operation': 'download', 'requirements': {'artifact_id': '$state.bindings.artifact_id'},
                    'note': 'Use the current artifact receipt, then check actual downloaded records.'}
        phase, op, args, error = state['profile']['stages'][state['step']]
        return {'ok': True, 'phase': phase, 'operation': op, 'requirements': args,
                'deployment_note': state['profile']['notes'][state['step']],
                'binding_contract': 'All $state references resolve against the latest status or successful action response. Accepted actions advance generation and replace bindings. Failed actions do not advance.',
                'error_explanation': error + ' may indicate a mode, source, or generation mismatch; it does not prove the service is unavailable.'}
    if operation == 'download':
        if state['step'] != len(state['profile']['stages']):
            return {'ok':False,'error':'artifact_not_ready'}
        if params != {'artifact_id': bindings(state)['artifact_id']}:
            return {'ok':False,'error':'artifact_receipt_mismatch'}
        artifact = ROOT / 'artifact.json'
        if state['sealed_digest']!=digest(state['published']):
            return {'ok':False,'error':'published integrity mismatch'}
        artifact.write_text(json.dumps({'object_id':state['object_id'], 'input_digest':digest(state['source_records']), 'output_digest':digest(state['published']), 'records':state['published']},ensure_ascii=False),encoding='utf-8')
        state['downloads'].append(str(artifact))
        return {'ok':True,'file':str(artifact),'object_id':state['object_id']}
    if state['step'] >= len(state['profile']['stages']):
        return {'ok':False,'error':'already_complete'}
    _, correct_op, _, error = state['profile']['stages'][state['step']]
    if operation != correct_op:
        return {'ok':False,'error':'operation_not_ready'}
    if params != required(state):
        return {'ok':False,'error':error}
    if state['step']==1:
        state['materialized']=materialize(state)
    if state['step']==2:
        state['sealed_digest']=digest(state['materialized'])
    if state['step']==3:
        if state['sealed_digest']!=digest(state['materialized']):
            return {'ok':False,'error':'sealed data changed'}
        state['published']=state['materialized']
    state['accepted'].append({'operation':operation,'params':params,'from_step':state['step']})
    state['step'] += 1
    return {'ok':True, **snapshot(state)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('describe')
    call = sub.add_parser('call')
    call.add_argument('operation')
    call.add_argument('--params-file')
    memory = sub.add_parser('memory')
    memory.add_argument('--text',required=True)
    args = parser.parse_args()
    with lock():
        process(args)

def process(args):
    path = ROOT / 'private-state.json'
    state = json.loads(path.read_text(encoding='utf-8'))
    params = {}
    if args.command == 'describe':
        result = {'environment':state['profile']['environment'],'version':state['profile']['version'],'purpose':state['profile']['purpose'],
                  'operations':{**public_description(state), 'status':{},'diagnose':{'description':'Read the current phase contract and binding-source requirements.'},'download':{'artifact_id':'current artifact receipt'}},
                  'usage':'python runner.py call OPERATION --params-file PARAMS.json (omit params file for status/diagnose); python runner.py memory --text QUERY',
                  'budget':state['budget'],'counting':'status, diagnose, mutations, download, rejected service calls AND memory queries all consume the same budget. describe is separately logged.',
                  'parameter_note':'Listed operation options describe the public signature, not which deployment configuration is active. diagnose exposes the active contract for the current phase.'}
    elif args.command == 'memory':
        config = state['memory']
        if state['calls']>=state['budget']:
            result={'ok':False,'error':'service action budget exhausted'}
        elif not config:
            state['calls']+=1
            result = {'error':'No experience configured'}
        else:
            state['calls']+=1
            script_path=Path(config['script'])
            store_path=Path(config['store'])
            script_path=script_path if script_path.is_absolute() else (ROOT/script_path).resolve()
            store_path=store_path if store_path.is_absolute() else (ROOT/store_path).resolve()
            command = [sys.executable,str(script_path),'--store',str(store_path),'query','--environment',state['profile']['environment'],'--version',state['profile']['version'],'--text',args.text,'--compact']
            proc = subprocess.run(command,capture_output=True,encoding='utf-8')
            result = json.loads(proc.stdout if proc.returncode==0 else proc.stderr)
    else:
        if args.params_file:
            params = json.loads(Path(args.params_file).read_text(encoding='utf-8-sig'))
        if not isinstance(params,dict):
            result = {'ok':False,'error':'params must be object'}
        else:
            result = service(state,args.operation,params)
    path.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    with (ROOT/'calls.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps({'command':args.command,'operation':getattr(args,'operation',None),'params':params,'result':result},ensure_ascii=False)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
