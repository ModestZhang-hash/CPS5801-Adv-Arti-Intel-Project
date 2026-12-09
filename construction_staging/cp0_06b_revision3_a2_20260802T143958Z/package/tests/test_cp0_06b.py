from pathlib import Path
import json, shutil, sqlite3, subprocess, tempfile, sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'scripts'))
from cp0_06b_core import *

def ok(cond,msg):
    if not cond: raise AssertionError(msg)

def main():
    x,d=normalize_text('  Cafe\u0301\r\nline\t two  '); ok(x=='Café\nline two','normalization'); ok(d['unicode_nfc_changed'],'NFC flag')
    y,_=normalize_text(x); ok(y==x,'idempotence')
    p1=canonical_json_bytes({'payload_schema':'hotpotqa_article_v1','title':'A','sentences':['x','y']}); p2=canonical_json_bytes({'sentences':['x','y'],'title':'A','payload_schema':'hotpotqa_article_v1'}); ok(p1==p2,'canonical JSON')
    s1=source_id('rgbn','snap','a'*64,'k'); s2=source_id('rgbn','snap','a'*64,'k'); ok(s1==s2 and len(s1.split('-')[-1])==64,'source ID')
    try: normalize_text('\ud800'); raise AssertionError('surrogate accepted')
    except CP0Error as e: ok(e.code=='QUARANTINED_INVALID_UNICODE_SCALAR','surrogate code')
    m={'identity':{'processed_corpus_id':'pc-rgbn-'+'a'*64}}; assert_manifest_no_self_reference(m)
    try: assert_manifest_no_self_reference({'manifest_sha256':'a'*64}); raise AssertionError('self hash accepted')
    except CP0Error: pass
    r=normalize_record('rgbn',{'dataset_id':'rgb','snapshot_role':'natural_source','layer1_occurrence_key':'x','retrievable_payload':{'text':' A  '},'payload_sha256':payload_sha({'text':' A  '})},'snap','b'*64)
    ok(r['body_normalized']=='A' and r['upstream_locator']['layer1_occurrence_key']=='x','record normalization and locator')
    h=normalize_record('hqan',{'dataset_id':'hotpotqa','snapshot_role':'natural_source','layer1_occurrence_key':'h','retrievable_payload':{'title':'T','sentences':[' a ','b']},'payload_sha256':payload_sha({'title':'T','sentences':[' a ','b']})},'snap','c'*64)
    ok(h['sentences_normalized']==['a','b'] and h['title_normalized']=='T','Hotpot payload')
    print(json.dumps({'status':'PASS','tests':9},sort_keys=True))
if __name__=='__main__': main()
