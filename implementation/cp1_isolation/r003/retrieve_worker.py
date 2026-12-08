"""Trusted frozen retrieval adapter; receives answer-free execution wording only."""
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
sys.path.insert(0, str(ROOT / 'implementation/natural_rgb_first_formal_cluster/r001'))
from retrieval_adapter import live_retrieve


def main():
    source, target = map(Path, sys.argv[1:3])
    q = json.loads(source.read_text(encoding='utf-8'))
    if set(q) != {'question_id','cluster_id','question_text','question_text_sha256','condition_id','replicate_id'}:
        raise ValueError('retrieval input contains non-execution fields')
    if q['condition_id'] != 'N' or q['replicate_id'] != 'cp1_first': raise ValueError('wrong retrieval condition/replicate')
    if hashlib.sha256(q['question_text'].encode('utf-8')).hexdigest() != q['question_text_sha256']:
        raise ValueError('retrieval wording hash mismatch')
    result = live_retrieve(q['question_id'], q['question_text'])
    with target.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)


if __name__ == '__main__': main()
