"""Apply hard constraints/dedup to an existing agent semantic ranking, offline."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ranker.cli import write_json
from ranker.semantic import apply_semantic_order
from ranker.validation import read_json

parser=argparse.ArgumentParser()
parser.add_argument('--input',required=True)
parser.add_argument('--ranking',required=True)
parser.add_argument('--output',required=True)
args=parser.parse_args()
if Path(args.output).resolve() in (Path(args.input).resolve(),Path(args.ranking).resolve()):
    parser.error('Output must not overwrite request or agent ranking')
ranking=read_json(args.ranking)
if 'cases' in ranking:
    if len(ranking['cases'])!=1:
        parser.error('Expected one case in agent response')
    ranking=ranking['cases'][0]
write_json(apply_semantic_order(read_json(args.input),ranking),args.output)
