"""Public primary-source archival for the authorized first-50 closeout only."""
import importlib.util
import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT=BASE/'closeout_20261008_r001'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--supplement',action='store_true');args=parser.parse_args()
    config=json.loads((OUT/('SUPPLEMENT_REQUESTS.json' if args.supplement else 'SOURCE_REQUESTS.json')).read_text(encoding='utf-8'))
    spec=importlib.util.spec_from_file_location('public_collector',ROOT/'implementation/cp1_screening_batch50/r004/collect_primary.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    mod.OUT=OUT/('supplement_http' if args.supplement else 'primary_http');mod.OUT.mkdir(parents=True,exist_ok=True)
    manifest=mod.OUT/'ACCESS_MANIFEST.json'
    if manifest.exists():raise SystemExit('Existing source attempt retained; do not overwrite.')
    records=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for future in as_completed([pool.submit(mod.fetch,(k,v['url'])) for k,v in config.items()]):
            r=future.result();records.append(r)
            print(json.dumps({k:r[k] for k in ['source_key','http_status','bytes','error_type'] if k in r}),flush=True)
    manifest.write_text(json.dumps(sorted(records,key=lambda r:r['source_key']),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
