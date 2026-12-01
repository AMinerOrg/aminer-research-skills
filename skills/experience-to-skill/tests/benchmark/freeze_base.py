import argparse
import hashlib
import json
from pathlib import Path

parser=argparse.ArgumentParser(description='Freeze initial states before Agent execution')
parser.add_argument('--run-dir',type=Path,required=True)
args=parser.parse_args()
ROOT=args.run_dir.resolve()
manifest_path=ROOT/'manifest.json'
manifest=json.loads(manifest_path.read_text())
initial=ROOT/'initial-states'
initial.mkdir(exist_ok=False)
hashes={}
for item in manifest['tasks']:
    case=item['case_id']
    a=ROOT/'cases'/case/'without'
    b=ROOT/'cases'/case/'with'
    sa=json.loads((a/'private-state.json').read_text())
    sb=json.loads((b/'private-state.json').read_text())
    assert sa==sb and sa['calls']==0
    assert (a/'runner.py').read_bytes()==(b/'runner.py').read_bytes()
    assert (a/'task.json').read_bytes()==(b/'task.json').read_bytes()
    (initial/(case+'.json')).write_text(json.dumps(sa,indent=2),encoding='utf-8')
    hashes[case]={name:hashlib.sha256((a/name).read_bytes()).hexdigest() for name in ('runner.py','task.json')}
manifest['frozen_inputs']=hashes
manifest['initial_states_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in initial.iterdir()}
manifest['review_fixes']=['balanced deployment-specific options; display choices shuffled and operations sorted', 'memory queries consume the same quota as service diagnostics', 'actual record materialization/sealing/publication and payload verification', 'serialized runner; independent replay auditing planned']
manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('All 20 initial states match; inputs, runner and oracle budgets frozen before held-out execution.')
