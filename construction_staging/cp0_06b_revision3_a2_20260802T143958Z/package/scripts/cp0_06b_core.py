from __future__ import annotations
import hashlib, json, re, unicodedata
from pathlib import Path
from typing import Any, Iterable

VERTICAL = {'\r':'\n','\x0b':'\n','\x0c':'\n','\x85':'\n','\u2028':'\n','\u2029':'\n'}
PROHIBITED_MANIFEST_KEYS = {'manifest_sha256','manifest_file_sha256','approval_status','approved','frozen','final'}

class CP0Error(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f'{code}: {message}'); self.code=code; self.message=message

def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')

def sha256_bytes(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def sha256_file(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def strict_unicode_ok(s: str) -> bool:
    try: return s.encode('utf-8','strict').decode('utf-8','strict') == s
    except UnicodeError: return False

def normalize_text(s: str) -> tuple[str,dict[str,bool]]:
    if not isinstance(s,str): raise CP0Error('BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION','required text is not a string')
    if not strict_unicode_ok(s): raise CP0Error('QUARANTINED_INVALID_UNICODE_SCALAR','invalid Unicode scalar')
    d={k:False for k in ['unicode_nfc_changed','line_ending_changed','horizontal_separator_changed','repeated_space_collapsed','line_boundary_trimmed','outer_blank_line_trimmed','preexisting_replacement_character','zero_width_or_format_control_present','bidi_control_present','unexpected_c0_control_present']}
    d['preexisting_replacement_character']='\ufffd' in s
    d['zero_width_or_format_control_present']=any(unicodedata.category(ch)=='Cf' for ch in s)
    d['bidi_control_present']=any(ord(ch) in set(range(0x202A,0x202F))|set(range(0x2066,0x206A)) for ch in s)
    d['unexpected_c0_control_present']=any(ord(ch)<32 and ch not in '\r\n\t\x0b\x0c' for ch in s)
    x=s.replace('\r\n','\n')
    if x!=s: d['line_ending_changed']=True
    y=''.join(VERTICAL.get(ch,ch) for ch in x)
    if y!=x: d['line_ending_changed']=True
    x=y
    y=''.join(' ' if (ch=='\t' or unicodedata.category(ch)=='Zs') else ch for ch in x)
    if y!=x: d['horizontal_separator_changed']=True
    lines=[]
    for line in y.split('\n'):
        z=re.sub(r' +',' ',line)
        if z!=line: d['repeated_space_collapsed']=True
        t=z.strip(' ')
        if t!=z: d['line_boundary_trimmed']=True
        lines.append(t)
    while lines and lines[0]=='': lines.pop(0); d['outer_blank_line_trimmed']=True
    while lines and lines[-1]=='': lines.pop(); d['outer_blank_line_trimmed']=True
    x='\n'.join(lines)
    y=unicodedata.normalize('NFC',x)
    if y!=x: d['unicode_nfc_changed']=True
    if not strict_unicode_ok(y): raise CP0Error('QUARANTINED_INVALID_UNICODE_SCALAR','normalization failed strict round trip')
    return y,d

def payload_sha(payload: Any) -> str:
    if isinstance(payload,str): return sha256_bytes(payload.encode('utf-8'))
    return sha256_bytes(canonical_json_bytes(payload))

def source_id(space:str,parent_snapshot_id:str,parent_hash:str,occurrence_key:str)->str:
    obj={'artifact_space':space,'entity_type':'source_occurrence','identifier_schema':'cp0_06a_06_v1','parent_snapshot_content_sha256':parent_hash,'parent_snapshot_id':parent_snapshot_id,'upstream_locator':{'layer1_occurrence_key':occurrence_key},'upstream_locator_schema':'cp0_05b_layer1_occurrence_key_v1'}
    return f"src-{space}-{sha256_bytes(canonical_json_bytes(obj))}"

def normalize_record(space:str, rec:dict, parent_snapshot_id:str,parent_hash:str)->dict:
    required={'dataset_id','snapshot_role','layer1_occurrence_key','retrievable_payload','payload_sha256'}
    if not isinstance(rec,dict) or set(rec)!=required: raise CP0Error('BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION',f'logical record must have exact keys {sorted(required)}')
    occ=rec['layer1_occurrence_key']
    if not isinstance(occ,str) or not occ: raise CP0Error('BLOCKED_LAYER1_OCCURRENCE_KEY_TYPE_OR_VALUE','logical occurrence key must already be a nonempty string')
    sid=source_id(space,parent_snapshot_id,parent_hash,occ)
    base={'artifact_space':space,'layer1_occurrence_key':occ,'source_id':sid,'parent_snapshot_id':parent_snapshot_id,'upstream_locator_schema':'cp0_05b_layer1_occurrence_key_v1','upstream_locator':{'layer1_occurrence_key':occ},'normalization_policy_version':'cp0_06a_02_v1','exclusion_policy_version':'cp0_06a_03_v1'}
    p=rec['retrievable_payload']
    if payload_sha(p) != str(rec['payload_sha256']).lower():
        raise CP0Error('BLOCKED_INPUT_IDENTITY_MISMATCH',f'payload_sha256 mismatch for {occ}')
    try:
        if space in {'rgbn','rgbc'}:
            if not isinstance(p,dict) or set(p)!={'text'} or not isinstance(p['text'],str): raise CP0Error('BLOCKED_LAYER1_LOGICAL_PAYLOAD_SCHEMA_MISMATCH','RGB logical payload must be exact {text:string} object')
            body,diag=normalize_text(p['text']); title=None; sentences=None; title_presence='absent_by_schema'
            body_hash=sha256_bytes(body.encode('utf-8')); title_hash=None
            exact={'payload_schema':'rgb_evidence_body_v1','body':body}
            empty=(body=='')
        else:
            if not isinstance(p,dict) or set(p.keys())!={'title','sentences'} or not isinstance(p['title'],str) or not isinstance(p['sentences'],list) or any(not isinstance(value,str) for value in p['sentences']): raise CP0Error('BLOCKED_LAYER1_LOGICAL_PAYLOAD_SCHEMA_MISMATCH','HotpotQA payload must be exact {title:string,sentences:string[]} object')
            title,td=normalize_text(p['title']); sentences=[]; diags=[td]
            for s in p['sentences']:
                ns,sd=normalize_text(s); sentences.append(ns); diags.append(sd)
            diag={k:any(x.get(k,False) for x in diags) for k in diags[0]}
            title_presence='present_empty' if title=='' else 'present_nonempty'
            title_hash=sha256_bytes(title.encode('utf-8'))
            body_hash=sha256_bytes(canonical_json_bytes({'payload_schema':'hotpotqa_sentence_array_v1','sentences':sentences}))
            exact={'payload_schema':'hotpotqa_article_v1','title':title,'sentences':sentences}
            body=None; empty=all(s=='' for s in sentences)
    except CP0Error as e:
        if e.code=='QUARANTINED_INVALID_UNICODE_SCALAR':
            return base|{'disposition':'QUARANTINED_INVALID_UNICODE_SCALAR','exclusion_or_quarantine_reason':'INVALID_UNICODE_SCALAR','mapped_document_id':None,'normalization_status':'quarantined','diagnostics':{}}
        raise
    exact_b=canonical_json_bytes(exact); exact_h=sha256_bytes(exact_b)
    disposition='EXCLUDED_EMPTY_AFTER_NORMALIZATION' if empty else 'ACTIVE_PENDING_DEDUP'
    return base|{'disposition':disposition,'exclusion_or_quarantine_reason':'EMPTY_AFTER_NORMALIZATION' if empty else None,'normalization_status':'normalized','diagnostics':diag,'title_presence':title_presence,'title_normalized':title,'title_text_sha256':title_hash,'body_normalized':body,'sentences_normalized':sentences,'body_text_sha256':body_hash,'document_payload_schema':exact['payload_schema'],'document_payload_sha256':exact_h,'document_payload_bytes':exact_b,'mapped_document_id':None}

def iter_jsonl(path:Path)->Iterable[dict]:
    with path.open('r',encoding='utf-8',errors='strict',newline='') as f:
        for n,line in enumerate(f,1):
            if not line.endswith('\n'): raise CP0Error('BLOCKED_INPUT_IDENTITY_MISMATCH',f'{path} line {n} missing LF')
            yield json.loads(line)

def write_json(path:Path,obj:Any):
    path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(canonical_json_bytes(obj))
def write_jsonl(path:Path,rows:Iterable[dict],key):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:
        for row in sorted(rows,key=key): f.write(canonical_json_bytes(row)+b'\n')
def sidecar(path:Path):
    s=sha256_file(path); (path.parent/(path.name+'.sha256')).write_text(f'{s}  {path.name}\n',encoding='ascii',newline='\n'); return s

def assert_manifest_no_self_reference(obj:Any):
    def walk(x):
        if isinstance(x,dict):
            for k,v in x.items():
                if k.lower() in PROHIBITED_MANIFEST_KEYS: raise CP0Error('BLOCKED_MANIFEST_SELF_REFERENCE',f'prohibited manifest key {k}')
                walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(obj)
