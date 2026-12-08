"""Collect only public primary pages identified during this authorized closeout."""
import importlib.util
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001/closeout_20261014_r001'
spec = importlib.util.spec_from_file_location('existing_public_collector', ROOT / 'implementation/cp1_screening_batch50/r008/fetch_sources.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.OUT = OUT

if __name__ == '__main__':
    requests = json.loads((OUT / sys.argv[1]).read_text(encoding='utf-8'))
    with ThreadPoolExecutor(max_workers=5) as pool:
        for row in pool.map(module.fetch, requests):
            print(json.dumps({k: row.get(k) for k in ('key', 'http_status', 'extracted_chars', 'error')}, ensure_ascii=False), flush=True)
