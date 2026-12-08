"""Question-only canonical/family/exposure register; no benchmark access."""
from workflow import *
from collections import Counter

class Union:
    def __init__(self):self.p={}
    def find(self,x):
        self.p.setdefault(x,x)
        if self.p[x]!=x:self.p[x]=self.find(self.p[x])
        return self.p[x]
    def join(self,a,b):
        a,b=self.find(a),self.find(b)
        if a!=b:
            lo,hi=sorted([a,b],key=lambda s:s.encode('utf-8'));self.p[hi]=lo

def load_structures():
    new=read(OUT/'COMPONENTS_PRELOOKUP.json')['components']
    old=[]
    for b in read(BASE/'consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json')['batches']:
        ledger=read(ROOT/b['latest_unit_ledger'])
        rows=ledger if isinstance(ledger,list) else ledger.get('components',ledger.get('units',[]))
        old+=rows
    for u in old:
        u['proposed_wording']=u.get('proposed_wording') or u.get('closeout_wording') or (u.get('historical_proposed_component') or {}).get('proposed_wording') or u.get('original_assistant_wording')
    inherited=read(BASE/'next50_20261014_r001/FAMILY_AND_EXPOSURE_REGISTER.json')
    return new,old,inherited

def build(extra_edges=(),exclusions=None):
    new,old,inherited=load_structures()
    edges=list(inherited['edges'])+list(extra_edges)
    allunits=old+new
    norm=lambda q:re.sub(r'\s+',' ',unicodedata.normalize('NFKC',q).casefold()).strip().rstrip('?.')
    lookup={}
    for u in allunits:
        uid=u['unit_id'];q=u.get('proposed_wording') or u.get('execution_wording') or u.get('atomic_question') or u.get('question')
        if not q:continue
        key=norm(q)
        if key in lookup and lookup[key]!=uid:edges.append({'left':uid,'right':lookup[key],'type':'EQUIVALENT_FACT','basis':'Identical normalized atomic wording; answer-independent.'})
        lookup[key]=uid
    for p in read(OUT/'PARENT_PROJECTION.json'):
        for uid in p['component_ids'][1:]:edges.append({'left':uid,'right':p['component_ids'][0],'type':'SAME_PARENT','basis':'All components of the same raw parent share one family.'})
    fam=Union();eq=Union()
    for e in edges:
        fam.join(e['left'],e['right'])
        if e['type'] in ('EQUIVALENT_FACT','CANONICAL_EQUIVALENCE'):eq.join(e['left'],e['right'])
    reg=read(BASE/'exclusion_register.json')
    anchors=list(inherited['prior_family_ids'])+[p['source_id']+'#c001' for p in reg['prior_executed']]+[x+'#c001' for x in reg['reserved_ids']]
    tainted={fam.find(x) for x in anchors}
    rows=[]
    for u in new:
        uid=u['unit_id'];f=fam.find(uid);canonical=eq.find(uid)
        reason=(exclusions or {}).get(f"{u['global_rank']}.{u['component_ordinal']}") or (exclusions or {}).get(str(u['global_rank']))
        disp='NEEDS_SOURCE_RESEARCH'
        if f in tainted:disp='PRIOR_FAMILY_OVERLAP'
        elif uid!=canonical:disp='DUPLICATE_ALIAS'
        elif reason:disp='AMBIGUOUS_SCOPE'
        rows.append({**u,'canonical_component_id':canonical,'family_id':f,'prior_or_reserved_family_overlap':f in tainted,'assistant_disposition':disp,'structural_reason':reason})
    return {'created_utc':now(),'scope':'Registered entire500 structural projection; no final frame freeze or family representative selection','edges':edges,'prior_family_ids':anchors,'components':rows,'all_structural_components':[{k:u.get(k) for k in ('unit_id','source_id','global_rank','proposed_wording','original_query')} for u in allunits],'full_500_frame_frozen':False,'ranking_performed':False,'selected_representatives':[],'historical_records_modified':False}

if __name__=='__main__':
    result=build()
    print(dict(Counter(u['assistant_disposition'] for u in result['components'])))
    for u in result['components']:
        print(f"{u['global_rank']}.{u['component_ordinal']}|{u['unit_id']}|{u['assistant_disposition']}|{u['canonical_component_id']}|{u['proposed_wording']}")
