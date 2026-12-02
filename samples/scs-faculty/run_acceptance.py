"""Run the faculty engineering acceptance without replacing preserved first-run records."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
from swpurag.qa_eval import qa_archive
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--db',type=Path,default=ROOT/'data/corpus.sqlite3')
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
folder=ROOT/'samples/scs-faculty'
frozen=json.loads((folder/'freeze.json').read_text(encoding='utf-8'))
assert sha256((folder/'acceptance.json').read_bytes()).hexdigest()==frozen['questions_sha256']
runpy.run_path(str(ROOT/'samples/campus-services/run_acceptance.py'))['load_key']()
archive=qa_archive()
args.output.parent.mkdir(parents=True,exist_ok=True)
with args.output.open('x',encoding='utf-8') as output:
    for case in json.loads((folder/'acceptance.json').read_text(encoding='utf-8')):
        run=subprocess.run([sys.executable,'-B','-X','utf8','-m','swpurag','--db',str(args.db),'ask',case['question'],'--json'],capture_output=True,text=True,encoding='utf-8',timeout=180)
        result=json.loads(run.stdout)
        row=dict(case,result=result,returncode=run.returncode,all_archived=all(archive.verify(r) for r in result['evidence']))
        output.write(json.dumps(row,ensure_ascii=False)+'\n');output.flush()
        print(case['id'],result['status'],flush=True)
