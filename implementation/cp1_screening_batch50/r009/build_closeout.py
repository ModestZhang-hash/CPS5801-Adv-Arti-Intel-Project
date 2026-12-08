"""Reconcile all 180 units in a new private revision, without replacing human input."""
import copy
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from urllib.parse import urlparse
from initialize_closeout import ROOT, BASE, BATCH, OUT, read, save, sha

FOLLOW = BATCH / 'followup_20261014_r001'
ALLOWED = {'可采纳', '不采纳', '待核实'}
NOW = datetime.now(timezone.utc).isoformat()

def rh(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()

def link(path, label): return f'[{label}](<{path.resolve().as_posix()}>)'
def flat(value):
    if isinstance(value, list): return [v for x in value for v in flat(x)]
    return [str(value)]

class Union:
    def __init__(self): self.parents = {}
    def find(self, key):
        self.parents.setdefault(key, key)
        if self.parents[key] != key: self.parents[key] = self.find(self.parents[key])
        return self.parents[key]
    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            low, high = sorted((a, b), key=lambda s: s.encode('utf-8'))
            self.parents[high] = low

def make_family_audit(old_units, originals, parents):
    register = read(BATCH / 'FAMILY_AND_EXPOSURE_REGISTER.json')
    first = read(BASE / 'closeout_20261008_r001/FAMILY_AND_EXPOSURE_AUDIT.json')
    exclusion = read(BASE / 'exclusion_register.json')
    graph = Union(); eq = Union(); edges = []; seen = set()
    def edge(a, b, kind, basis, origin):
        if a == b: graph.find(a); eq.find(a); return
        token = (min(a, b), max(a, b), kind)
        if token in seen: return
        seen.add(token)
        edges.append({'left': a, 'right': b, 'type': kind, 'basis': basis, 'origin': origin})
        graph.join(a, b)
        if kind in ('EQUIVALENT_FACT', 'CANONICAL_EQUIVALENCE'): eq.join(a, b)
    all_units = [u for u in old_units if not u['zero_component']] + originals
    for row in all_units:
        uid = row['unit_id']; graph.find(uid); eq.find(uid)
        if row.get('canonical_component_id'):
            edge(uid, row['canonical_component_id'], 'CANONICAL_EQUIVALENCE', 'Previously registered equivalent target, independent of answer equality.', 'existing component ledger')
        if row.get('family_id'):
            edge(uid, row['family_id'], 'REGISTERED_FAMILY_MEMBERSHIP', 'Previously documented family retained as provenance; not a full-500 freeze.', 'existing component ledger')
    for row in register['edges'] + first['confirmed_edges']:
        edge(row['left'], row['right'], row['type'], row.get('basis', row.get('rationale', 'registered grouping edge')), 'preserved prelookup / first50 confirmed edge')
    by_parent = defaultdict(list)
    for row in all_units: by_parent[row['unit_id'].split('#')[0]].append(row['unit_id'])
    for ids in by_parent.values():
        for uid in ids[1:]: edge(ids[0], uid, 'SAME_PARENT', 'All expressly requested siblings share the original source parent.', 'v2.5 section 4.2')
    edge('rgb:en_refine:48#c001', 'rgb:en_refine:49#c001', 'SAME_DECISIVE_EPISODE', 'Twitter acquisition completed 2022-10-27: acquirer and overall transaction valuation, different relations within the same transaction.', 'closeout structural audit')
    edge('rgb:en_fact:8#c001', 'rgb:en_fact:11#c001', 'SAME_DECISIVE_EPISODE', '2021 US Open completed edition, women and men singles titles; same edition grouping applied consistently with the already registered RG 2022 edition grouping. Distinct from the exposed 2022 US Open edition.', 'closeout cross-batch structural audit')
    prior_roots = {graph.find(uid) for uid in register['prior_family_ids']}
    prior_roots |= {graph.find(uid) for uid in graph.parents if uid.split('#')[0] in {r['source_id'] for r in exclusion['prior_executed']} | set(exclusion['reserved_ids'])}
    projection = []
    for row in all_units:
        uid = row['unit_id']
        projection.append({'unit_id': uid, 'canonical_component_id': eq.find(uid),
            'family_id': graph.find(uid), 'prior_or_reserved_family_overlap': graph.find(uid) in prior_roots,
            'development_exposed': uid.split('#')[0] not in exclusion['reserved_ids']})
    public_checks = []
    for row in exclusion['prior_executed']:
        p = ROOT / row['public_record']
        assert p.is_file() and sha(p) == row['sha256']
        public_checks.append({'source_id': row['source_id'], 'public_record': row['public_record'],
            'sha256': row['sha256'], 'verification': 'Public identity record bytes hashed only; protected truth and Agent output not opened.'})
    return {'created_utc': NOW, 'scope': 'Registered first200 components plus existing public exposure/canonical anchors only.',
        'components_in_first200': len(projection), 'edges': edges, 'components': projection,
        'prior_family_ids': sorted(prior_roots, key=lambda s: s.encode('utf-8')),
        'exclusion_register_path': (BASE / 'exclusion_register.json').relative_to(ROOT).as_posix(),
        'exclusion_register_sha256': sha(BASE / 'exclusion_register.json'), 'public_identity_hash_checks': public_checks,
        'historical_unconfirmed_edges_not_promoted': first['historical_unconfirmed_edges_retained'],
        'first50_eligibility_files_changed': False, 'first50_current_family_overlay_only': True,
        'full_500_grouping_frozen': False, 'other_300_truth_screened': False,
        'unresolved_scope_link_not_forced': first['unresolved_outside_links'],
        'event_boundary_note': 'One organization or matching answers never suffices. Different editions remain distinct. World Cup final, group draw, round-of-16 and Morocco quarter-final are distinct decisive episodes; undefined new-CEO wording is not silently linked to the Twitter acquisition.',
        'selected_representatives': [], 'ranking_performed': False}

PUBLISHERS = {
    'blog.google': 'Google', 'developers.google.com': 'Google for Developers', 'wtatennis.com': 'WTA',
    'atptour.com': 'ATP Tour', 'nintendo.com': 'Nintendo', 'nintendo.co.jp': 'Nintendo',
    'sec.gov': 'Named issuer/exchange filing through US SEC', 'dc.com': 'DC / Warner Bros.',
    'huskers.com': 'University of Nebraska Athletics', 'citrusbowlorlando.com': 'Citrus Bowl organizer',
    'nobelprize.org': 'Nobel Prize organization', 'lsusports.net': 'LSU Athletics', 'usctrojans.com': 'USC Athletics',
    'gov.uk': 'UK Government', 'nba.com': 'NBA / Charlotte Hornets', 'hoc.gr': 'Hellenic Olympic Committee',
    'paralympic.org': 'International Paralympic Committee', 'oscars.org': 'Academy of Motion Picture Arts and Sciences',
    'letour.fr': 'Tour de France organizer', 'ussoccer.com': 'US Soccer Federation official event record',
    'pgatour.com': 'PGA Tour official tournament record', 'fec.gov': 'US Federal Election Commission',
    'focusfeatures.com': 'Focus Features', 'microsoft.com': 'Microsoft', 'paramount.com': 'Paramount',
    'evo-cinemas.com': 'EVO Entertainment Group', 'orrinhatchfoundation.org': 'Hatch Foundation / family notice',
    'yahoo.com': 'Yahoo Finance, award issuer', 'rolandgarros.com': 'Roland-Garros organizer',
    'cnn.com': 'CNN Communications', 'nbcuniversal.com': 'NBCUniversal', 'nbcuniversalnewsgroup.com': 'NBCUniversal News Group',
    'ncaa.org': 'NCAA', 'seahawks.com': 'Seattle Seahawks, first-hand award-recipient record',
    'topuniversities.com': 'QS', 'square-enix.com': 'Square Enix', 'square-enix-games.com': 'Square Enix',
    'traceadkins.com': 'Trace Adkins / original performer statement', 'legacy.com': 'Family obituary via NYT/Legacy',
    'elstreestudios.co.uk': 'Elstree Studios, first-hand production-base announcement',
    'wimbledon.com': 'All England Lawn Tennis Club', 'flickr.com': 'White House official photo and original caption',
    'emnlp2023.org': 'EMNLP 2023 organizer', 'formula1.com': 'Formula 1 official result record',
}

PUBLICATION_DATES = {'PIXEL5A': '2021-08-17', 'WTA_DOHA2022': '2022-02-26', 'NAOMI_VOGUE': '2022-11-22',
    'ATP_USOPEN2021': '2021-09-12', 'MAXWELL2022': '2022-12-08', 'CMA2022': '2022-11-09',
    'CHATGPTIOS': '2023-05-18', 'CNN_FILM_FULL': '2021-12-22', 'ATP_YEAR2022': '2022-12-05',
    'FFPIXEL_ES': '2023-04-06', 'VALHALLA': '2020-10-20', 'WEB_NEAL': '2022-08-07',
    'NEBRASKA_APPOINT': '2022-11-26', 'NEBRASKA_EXTENSION': '2025-10-30',
    'NEBRASKA_SEP28': '2026-09-28', 'NEBRASKA_OCT05': '2026-10-05', 'ELSTREE_CROWN4': '2020-11-15',
    'WB_PRESS_REPRODUCTION': '2022-11-21', 'WB_UK_PRESS_REPRODUCTION': '2022-11-29'}

def source_catalog():
    old = read(BATCH / 'SOURCE_CATALOG.json')
    catalogs = {'O': old,
        'F': {p.name.removesuffix('.access.json'): read(p) for p in (FOLLOW / 'http').glob('*.access.json')},
        'C': {p.name.removesuffix('.access.json'): read(p) for p in (OUT / 'http').glob('*.access.json')}}
    catalogs['C']['IO_CALENDAR_WEB'] = {'key': 'IO_CALENDAR_WEB', 'publisher': 'Google for Developers',
        'title': 'Upcoming Developer Events & Conferences — historical event calendar',
        'url': 'https://developers.google.com/events?authuser=14',
        'web_trace': (OUT / 'web_evidence/12.json').relative_to(ROOT).as_posix(),
        'access_utc': read(OUT / 'web_evidence/12.json')['access_utc'],
        'snapshot_limitation': 'Web tool directly opened/read the official historical table; saved transcript is access evidence, not original HTML bytes. Direct base URL now serves a different current interface. No T0 snapshot or original pre-event announcement claimed.'}
    result = {}
    for prefix, rows in catalogs.items():
        for key, meta in rows.items():
            s = copy.deepcopy(meta)
            url = s.get('url', s.get('requested_url')); assert url
            host = urlparse(url).hostname or ''
            publisher = s.get('publisher') or next((value for domain, value in PUBLISHERS.items() if host == domain or host.endswith('.' + domain)), host)
            s.update(source_key=f'{prefix}:{key}', publisher=publisher, url=url,
                publication_date=s.get('publication_date', PUBLICATION_DATES.get(key)),
                publication_date_not_inferred_from_access_or_filename=True,
                human_examination_claimed_by_metadata=False)
            ptext = s.get('extracted_text_path'); pshot = s.get('snapshot_path'); ptrace = s.get('web_trace')
            if ptext:
                p = ROOT / ptext; assert sha(p) == s['extracted_text_sha256']
                body_lines = p.read_text(encoding='utf-8-sig').splitlines()
                s.setdefault('title', body_lines[0][:300] if body_lines else f'{publisher} access attempt ({key}); empty body')
                s['extracted_body_nonempty'] = bool(body_lines)
                s['retained_artifact_kind'] = 'Normalized public body extraction, with its own hash; not original HTML snapshot.'
            elif pshot:
                p = ROOT / pshot
                # Reused source manifests sometimes store a relative path next to their access record.
                if not p.exists() and s.get('reused_snapshot_path'):
                    p = ROOT / s['reused_snapshot_path']
                assert p.is_file() and sha(p) == s['snapshot_sha256']
                s['snapshot_path'] = p.relative_to(ROOT).as_posix()
                s.setdefault('title', f'{publisher} original record ({key})')
                s['retained_artifact_kind'] = 'Existing immutable source cache; no republication license asserted.'
            elif ptrace:
                p = ROOT / ptrace
                if not p.exists(): p = (BATCH if prefix == 'O' else FOLLOW) / ptrace
                assert p.is_file()
                if s.get('web_trace_sha256'): assert sha(p) == s['web_trace_sha256']
                s.update(web_trace=p.relative_to(ROOT).as_posix(), web_trace_sha256=sha(p))
                s.setdefault('title', f'{publisher} primary statement ({key})')
                s['retained_artifact_kind'] = 'Actual web body-reading trace, not a publisher-byte snapshot.'
            else:
                s.setdefault('title', f'{publisher} record ({key})')
                s['retained_artifact_kind'] = 'Access metadata and explicit snapshot limitation; assess locator and actual examination evidence.'
            if prefix in ('F', 'C'):
                if key == 'IO_CALENDAR_WEB': pass
                else:
                    p = (FOLLOW if prefix == 'F' else OUT) / 'http' / (key + '.access.json')
                    s.update(access_metadata=p.relative_to(ROOT).as_posix(), access_metadata_sha256=sha(p))
            if key == 'TWITTER_TOTAL':
                p = OUT / 'web_evidence/10.json'
                s.update(web_trace=p.relative_to(ROOT).as_posix(), web_trace_sha256=sha(p),
                    body_examined_through_web_despite_http_failure=True,
                    examined_locator='Official issuer Exhibit 99.1, first paragraph, web open lines 4-7.',
                    snapshot_limitation='Direct HTTP 403 retained; actual SEC issuer body read through web open. Transcript hash is not an original HTML hash.')
            if key == 'WB_PRESS_REPRODUCTION':
                s.update(publisher='Warner Bros. Home Entertainment statement, full reproduction on High-Def Disc News', primary_host_is_reproduction=True)
            if key == 'WB_UK_PRESS_REPRODUCTION':
                s.update(publisher='Warner Bros. UK statement, full reproduction on Get Your Comic On', primary_host_is_reproduction=True)
            if key == 'DIGGINS_REUSED': s['publisher'] = 'US Olympic & Paralympic Committee'
            if key == 'BARBIE_ROLES': s['publisher'] = 'Warner Bros. original production statement'
            if key in ('BEIJING_OPEN', 'BEIJING_CLOSE'): s['publisher'] = 'International Olympic Committee'
            if key == 'NBA_MEDIA': s['title'] = 'Charlotte Hornets 2023–24 Media Guide / NBA Draft History'
            if key.startswith('NINTENDO') and 'PDF' in key: s['title'] = f'Nintendo annual report {2021 if "2021" in key else 2022}'
            if key.startswith('NOBEL'): s['title'] = f'Nobel Prize official API / {key[-4:]} prizes'
            if key == 'WIMBLEDON2019': s['title'] = 'Wimbledon 2020 Compendium / 2019 ladies singles result'
            result[f'{prefix}:{key}'] = s
    return result

def benchmark_supplement(rows):
    results = {}
    special = {
        55: ('BENCHMARK_MATCH', 'May 26与原题明确2022年及独立实际活动日期一致；未从月份日号反推举办方。'),
        85: ('BENCHMARK_MATCH', 'September 8与原题明确2022常规赛及独立赛报日期一致。'),
        88: ('BENCHMARK_MATCH', '原44 billion在已固定的美元约数整体交易估值范围内对应；不将其当个人精确支出。'),
        89: ('BENCHMARK_MATCH', 'October 13与已固定的2022初代零售日期对应；未采用预订日。'),
        113: ('BENCHMARK_UNCLEAR', '原April 19 2023未带时区；独立材料支持PDT/EDT该日及JST次日，保留原值并记录缺少时区的精度限制。'),
        137: ('BENCHMARK_MATCH', '原asnwer1的May 11与12按已固定2022两天范围组成完整日期窗口；字段及数组原样保留。'),
        142: ('BENCHMARK_UNCLEAR', '原字段answer2绑定Frank Marshall，asnwer1绑定日期，和原问题导演/首播顺序错位；不调换字段或伪造改正后的benchmark。')}
    for row in rows:
        x = copy.deepcopy(row); rank = x['batch_rank']
        if rank in special: state, explanation = special[rank]
        elif x['independent_answer'] in flat(x['mapped_component_answer']):
            state, explanation = 'BENCHMARK_MATCH', '保留的原字段与此前封存的独立来源答案对应。'
        else: state, explanation = 'BENCHMARK_UNCLEAR', '保留原始字段，未建立可靠精度或别名对应；不据此改变资格。'
        x.update(comparison=state, explanation=explanation, eligibility_changed_by_benchmark=False)
        results[x['unit_id']] = x
    return results

def answer_contract(answer, scope):
    iso = bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', answer))
    if iso: typ = 'DATE'; precision = 'Day precision; equivalent date spellings preserving the stated time/geography.'
    elif ';' in answer or 'Silver —' in answer:
        typ = 'COMPLETE_SET'; precision = 'Complete members and required pairings from the recorded proposition; order immaterial, subset insufficient.'
    elif 'USD' in answer: typ = 'MONETARY_VALUE'; precision = scope
    elif ' g ' in answer or 'g (' in answer: typ = 'MASS'; precision = scope
    elif answer == '22': typ = 'ORDINAL_INTEGER'; precision = 'Integer rank 22; not score or subject rank.'
    elif 'UTC' in answer: typ = 'DATE_WITH_TIMEZONE'; precision = scope
    elif re.search(r'\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2}', answer): typ = 'DATE_WINDOW'; precision = 'Both endpoints required; inclusive day precision within stated event.'
    else: typ = 'ENTITY_OR_FIXED_TEXT'; precision = 'Same identified entity/title with ordinary Unicode, punctuation and unambiguous name normalization; no additional entity aliases inferred from benchmark.'
    return {'answer_type': typ, 'canonical_answer': answer, 'acceptable_aliases': [answer],
        'normalization_rule': 'General case/Unicode/whitespace/date normalization preserving the required proposition.',
        'precision_and_completeness': precision, 'scope_specific_aliases_and_precision': scope}

def main():
    if (OUT / 'UNIT_LEDGER.json').exists(): raise RuntimeError('Completed revision exists; do not overwrite it.')
    originals = read(BATCH / 'REVIEW_ASSISTANT_RECORDS.json')['units']
    receipt = read(FOLLOW / 'HUMAN_REVIEW_RECEIPT.json')
    humans = {r['unit_id']: r for r in receipt['units_received']}
    parents = read(BATCH / 'PARENT_PROJECTION.json')
    first_units = read(BASE / 'human_acceptance_20261008_r002/UNIT_LEDGER.json')
    family = make_family_audit(first_units, originals, parents)
    fmap = {r['unit_id']: r for r in family['components']}
    sources = source_catalog()
    supplement = read(OUT / 'SOURCE_DERIVED_SUPPLEMENT_SEAL.json')
    smap = {r['unit_id']: r for r in supplement['units']}
    gapmap = {r['unit_id']: r for r in supplement['gaps']}
    followmap = {r['unit_id']: r for r in read(FOLLOW / 'FOLLOWUP_RESULTS.json')['units']}
    bench_old = {r['unit_id']: r for r in read(BATCH / 'BENCHMARK_COMPARISON_REVISION.json')['components']}
    bench_new = benchmark_supplement(read(OUT / 'SUPPLEMENT_BENCHMARK_READ.json')['units'])
    form = BATCH / 'CP1_batch150_screening.md'; assert sha(form) == receipt['source_form_sha256']
    declaration = re.search(r'- \*\*可采纳\*\*：(.*?)(?=\n)', form.read_text(encoding='utf-8')).group(1)
    assert '本人查阅原始来源' in declaration
    units = []; truths = []; material = []; approvals = []; issue_rows = []
    for old in originals:
        uid = old['unit_id']; human = humans[uid]; hdecision = human['human_decision']
        assert hdecision in ALLOWED
        reason_codes = []; final = hdecision; status = 'PENDING_SCREEN'; primary = None
        tr = None; proof = None; explanation = ''; required_action = None
        word = old['proposed_wording']; stratum = old['stratum']; audit_source = 'received human review'
        if uid in gapmap:
            gap = gapmap[uid]; final = gap['conclusion']; primary = gap['reason_code']; reason_codes = [primary]
            explanation = gap['reason']; keys = gap['sources']; audit_source = 'closeout material/provenance audit'
            if gap['human_scope_confirmation_required']: required_action = '确认原游戏首次发行的事实范围，或保留待核实/不采纳；无需重新查找来源。'
            else: required_action = None
        elif uid in smap:
            spec = smap[uid]; final = '可采纳'; word = spec['proposed_wording']; stratum = spec['stratum']
            tr = {'independent_answer': spec['answer'], 'scope': spec['scope'], 'source_keys': spec['source_keys'],
                'examined_locator': spec['locator'], 'independent_verified_utc': read(OUT / 'SOURCE_DERIVED_SUPPLEMENT_SEAL.json')['created_utc'],
                'independent_verifier': 'Codex trusted unblinded research controller', 'benchmark_comparison': bench_new[uid]}
            explanation = '原人工可采纳及其明确范围修改已接收；同一事实的来源与协议材料补齐后沿用原查阅声明。'
            keys = spec['source_keys']; status = 'PASS'; audit_source = 'received human clarification + source-derived closeout seal'
        elif hdecision == '可采纳':
            assert old['assistant_disposition'] == 'FACT_VERIFIED' and old['truth_record']
            tr = copy.deepcopy(old['truth_record']); tr['source_keys'] = ['O:' + k for k in tr['source_keys']]
            tr['benchmark_comparison'] = copy.deepcopy(bench_old[uid]); keys = tr['source_keys']; status = 'PASS'
            explanation = '事实与原审核范围保持一致；沿用真实人工查阅声明，补齐统一台账及证据定位。'
        elif hdecision == '不采纳':
            keys = ['O:' + k for k in old.get('evidence_keys', [])]
            status = 'EXCLUDED_PRE_RUN'; explanation = human['human_note'] or old['assistant_explanation']
            primary = {'PRIOR_FAMILY_OVERLAP': 'PRIOR_EXPOSURE', 'DUPLICATE_ALIAS': 'DUPLICATE_ALIAS',
                'AMBIGUOUS_SCOPE': 'AMBIGUOUS_SCOPE', 'FACT_VERIFIED': 'AMBIGUOUS_SCOPE'}[old['assistant_disposition']]
            reason_codes = [primary]
        else:
            follow = followmap[uid]; final = follow['conclusion']; word = follow['proposed_wording']
            stratum = follow.get('stratum', old['stratum']); explanation = follow['reason']; audit_source = 'completed assistant followup'
            keys = ['F:' + k for k in follow['source_keys']]
            if final == '可采纳':
                tr = {'independent_answer': follow['answer'], 'scope': follow['reason'] + ' ' + follow.get('temporal_inference', ''),
                    'source_keys': keys, 'examined_locator': follow['locator'],
                    'independent_verified_utc': read(FOLLOW / 'FOLLOWUP_RESULTS.json')['created_utc'],
                    'independent_verifier': 'Codex trusted unblinded research controller',
                    'benchmark_comparison': copy.deepcopy(follow['benchmark_comparison']), 'source_limitation': follow['limitation']}
                primary = 'HUMAN_PRIMARY_EXAMINATION_ATTESTATION_MISSING'; reason_codes = [primary]
                required_action = '本人查阅已指定的来源后填写三选一结论及实际身份/日期；任务进度确认不替代该声明。'
            elif follow['reason_code'] in ('PRIOR_EXPOSURE', 'AMBIGUOUS_SCOPE', 'DUPLICATE_ALIAS'):
                primary = follow['reason_code']; reason_codes = [primary]; status = 'EXCLUDED_PRE_RUN'
            else:
                primary = 'NO_AUTHORITATIVE_TRUTH'; reason_codes = [primary]
        assert final in ALLOWED
        f = fmap[uid]
        if f['prior_or_reserved_family_overlap']:
            assert status != 'PASS' and tr is None
            primary = 'PRIOR_EXPOSURE'; reason_codes = list(dict.fromkeys([primary] + reason_codes))
            status = 'EXCLUDED_PRE_RUN'; final = '不采纳'
        if uid != f['canonical_component_id']:
            assert status != 'PASS' and tr is None
            if 'DUPLICATE_ALIAS' not in reason_codes: reason_codes.append('DUPLICATE_ALIAS')
            primary = primary or 'DUPLICATE_ALIAS'; status = 'EXCLUDED_PRE_RUN'; final = '不采纳'
        if tr and hdecision == '可采纳' and status == 'PASS':
            proof = {'reviewer': receipt['reviewer'], 'actual_review_date': receipt['actual_review_date'],
                'actual_review_date_raw': receipt['actual_review_date_raw'], 'review_date_precision': 'day explicitly supplied by human; exact examination time not invented',
                'statement': '可采纳 — ' + declaration, 'per_unit_human_note': human['human_note'],
                'evidence_reference': form.relative_to(ROOT).as_posix(), 'evidence_sha256': sha(form),
                'received_review_reference': (FOLLOW / 'HUMAN_REVIEW_RECEIPT.json').relative_to(ROOT).as_posix(),
                'received_review_sha256': sha(FOLLOW / 'HUMAN_REVIEW_RECEIPT.json'),
                'final_human_decision': '可采纳', 'examined_required_proposition': True,
                'same_fact_scope_receipt_reused': True, 'new_human_examination_claimed': False}
            if human['batch_rank'] == 107 and old['ordinal'] == 1:
                proof['shared_parent_scope_note_reference'] = 'rgb:en_int:36#c002: 明确为2022年ATP/WTA单打年终排名第一，并将are改为were'
            approvals.append({'unit_id': uid, **proof})
        if tr:
            scope = tr['scope']; answer = tr['independent_answer']
            tr.update(unit_id=uid, source_id=old['source_id'], original_query=old['original_query'],
                batch_rank=human['batch_rank'], global_rank=old['rank'], component_ordinal=old['ordinal'],
                confirmed_wording=word, confirmed_wording_sha256=hashlib.sha256(word.encode()).hexdigest(),
                wording_owner_confirmed=status == 'PASS', stratum=stratum,
                requested_reference_time=('2021 calendar year' if human['batch_rank'] in (36, 51) else read(OUT / 'AUTHORIZATION.json')['T0_utc']) if stratum == 'U' else scope,
                time_and_geographic_scope=scope, required_proposition=scope,
                **answer_contract(answer, scope), canonical_component_id=f['canonical_component_id'], family_id=f['family_id'],
                human_primary_examination=proof, formal_status=status,
                whole_frame_freeze_performed=False, real_dispatch_enabled=False,
                source_examination_utc_precision='Assistant verification timestamp; separate from human day-precision declaration.')
            tr['sources'] = []
            for key in keys:
                assert key in sources
                s = copy.deepcopy(sources[key]); s.update(effective_scope=scope, examined_locator=tr['examined_locator'],
                    evidence_description=scope, original_body_or_document_locator_preserved=True)
                assert s.get('extracted_text_path') or s.get('snapshot_path') or s.get('web_trace') or s.get('matches')
                tr['sources'].append(s)
            tr['source_conflicts'] = {'unresolved': False, 'resolution': 'Required target and precision fixed from recorded scope. Variant dates/statuses are distinguished in the scope; no later publication alone backdates a T0 state.'}
            tr['record_sha256'] = rh(tr); truths.append(tr)
        row = {'unit_id': uid, 'source_id': old['source_id'], 'batch_rank': human['batch_rank'],
            'global_rank': old['rank'], 'component_ordinal': old['ordinal'], 'original_query': old['original_query'],
            'original_assistant_wording': old['proposed_wording'], 'closeout_wording': word,
            'wording_owner_confirmed': status == 'PASS', 'stratum': stratum,
            'human_review': copy.deepcopy(human), 'final_review_conclusion': final,
            'final_review_conclusion_actor': 'Codex authorized closeout reconciliation; received human decision retained separately',
            'conclusion_basis': audit_source, 'closeout_explanation': explanation,
            'original_assistant_disposition': old['assistant_disposition'], 'formal_status': status,
            'candidate_pool_status': 'QUALIFIED_WITHIN_REGISTERED_SCOPE' if status == 'PASS' else 'NOT_ADMITTED',
            'primary_reason': primary, 'all_reasons': reason_codes, 'source_keys': keys,
            'canonical_component_id': f['canonical_component_id'], 'family_id': f['family_id'],
            'development_exposed': f['development_exposed'], 'prior_or_reserved_family_overlap': f['prior_or_reserved_family_overlap'],
            'family_grouping_complete_for_registered_first200': True, 'full_frame_frozen': False,
            'human_primary_examination': proof, 'truth_record_sha256': tr['record_sha256'] if tr else None,
            'actual_owner_source_lookup_task': False, 'required_owner_action': required_action,
            'assistant_processing_complete': True, 'real_dispatch_enabled': False}
        if status == 'PENDING_SCREEN':
            row['pending_explanation'] = 'Incomplete screening remains noneligible under v2.5 section 5 until applicable missing material is actually supplied or disposition is recorded at authorized full-frame freeze.'
            issue_rows.append({k: row[k] for k in ('unit_id', 'batch_rank', 'component_ordinal', 'final_review_conclusion',
                'primary_reason', 'closeout_explanation', 'required_owner_action', 'actual_owner_source_lookup_task')})
        if human['batch_rank'] == 5:
            row['human_note_mismatch'] = '原备注new head coach属于第004条，不属于本题2022 World Cup winner；原备注保留，未据此改变本题。'
        material.append({'unit_id': uid, 'batch_rank': human['batch_rank'],
            'received_human_conclusion': hdecision, 'original_assistant_disposition': old['assistant_disposition'],
            'closeout_conclusion': final, 'original_wording': old['proposed_wording'], 'closeout_wording': word,
            'material_scope_confirmation_required': bool(uid in gapmap and gapmap[uid]['human_scope_confirmation_required']),
            'missing_new_human_source_attestation': bool(tr and hdecision != '可采纳'),
            'existing_attestation_reused': proof is not None, 'existing_human_note_preserved': True,
            'scope_resolution_basis': human['human_note'] or ('Sibling #c002 explicitly applies ATP/WTA singles to both components.' if human['batch_rank'] == 107 else explanation),
            'new_lookup_assigned_to_owner': False})
        row['record_sha256'] = rh(row); units.append(row)
    counts = dict(Counter(r['formal_status'] for r in units)); conclusions = dict(Counter(r['final_review_conclusion'] for r in units))
    assert len(units) == 180 and len(parents) == 150 and sum(counts.values()) == 180
    assert [r['unit_id'] for r in units] == [r['unit_id'] for r in receipt['units_received']]
    qualified = [r for r in units if r['formal_status'] == 'PASS']
    assert len(qualified) == len(approvals)
    by_uid = {r['unit_id']: r for r in units}
    pledger = [{**p, 'components': [by_uid[uid] for uid in p['component_ids']],
        'component_review_conclusion_counts': dict(Counter(by_uid[uid]['final_review_conclusion'] for uid in p['component_ids'])),
        'formal_status_counts': dict(Counter(by_uid[uid]['formal_status'] for uid in p['component_ids'])),
        'closeout_processing_complete': True} for p in parents]
    cumulative = [{'unit_id': r['unit_id'], 'batch': 'FIRST50', 'formal_status': r['formal_status'],
        'zero_component': r['zero_component'], 'source_record_sha256': r['record_sha256'],
        'current_family_overlay': fmap.get(r['unit_id']), 'historical_eligibility_unchanged': True} for r in first_units]
    cumulative += [{'unit_id': r['unit_id'], 'batch': 'NEXT150', 'formal_status': r['formal_status'],
        'zero_component': False, 'source_record_sha256': r['record_sha256'], 'current_family_overlay': fmap[r['unit_id']]} for r in units]
    stats = {'version': 'cp1-next150-authorized-closeout-r009', 'created_utc': NOW,
        'scope': 'Ranks 51-200 only; read-only first50 cumulative reference.',
        'batch_closeout_authorized': True, 'assistant_closeout_processing_complete': True,
        'parents': 150, 'components': 180, 'all_component_decisions_received': True,
        'human_original_decision_counts': receipt['human_decision_counts'],
        'reviewer': receipt['reviewer'], 'actual_review_date': receipt['actual_review_date'],
        'closeout_review_conclusion_counts': conclusions, 'closeout_conclusion_is_not_new_human_attestation': True,
        'formal_status_counts': counts, 'formal_PASS_components': len(qualified),
        'source_supported_truth_records': len(truths),
        'qualified_strata': dict(Counter(r['stratum'] for r in qualified)),
        'qualified_parent_count': len({r['source_id'] for r in qualified}),
        'qualified_family_count_provisional': len({r['family_id'] for r in qualified}),
        'received_human_source_attestations_reused': len(approvals),
        'new_human_examinations_fabricated': 0,
        'new_source_supported_units_awaiting_human_attestation': [r['unit_id'] for r in units if r['primary_reason'] == 'HUMAN_PRIMARY_EXAMINATION_ATTESTATION_MISSING'],
        'material_scope_confirmation_units': [r['unit_id'] for r in units if r['required_owner_action'] and r['unit_id'] in gapmap],
        'source_or_time_gaps_remaining': [r['unit_id'] for r in units if r['formal_status'] == 'PENDING_SCREEN' and r['required_owner_action'] is None],
        'additional_owner_source_lookup_tasks': 0, 'unassigned_assistant_closeout_units': 0,
        'benchmark_comparison_counts_for_qualified_units': dict(Counter(t['benchmark_comparison']['comparison'] for t in truths if t['formal_status'] == 'PASS')),
        'cumulative_first200': {'parents': 200, 'components': 238, 'zero_component_parents': 1, 'historical_review_units': 239,
            'formal_status_counts_components': dict(Counter(r['formal_status'] for r in cumulative if not r['zero_component'])),
            'formal_status_counts_review_units': dict(Counter(r['formal_status'] for r in cumulative)),
            'formal_PASS_components': sum(r['formal_status'] == 'PASS' for r in cumulative)},
        'T0_utc': read(OUT / 'AUTHORIZATION.json')['T0_utc'], 'protocol_sha256': read(OUT / 'AUTHORIZATION.json')['protocol_sha256'],
        'actual_start_preflight': read(OUT / 'AUTHORIZATION.json')['actual_preflight'],
        'human_form_sha256': sha(form), 'original_historical_files_overwritten': False,
        'other_300_processing_authorized': False, 'full_frame_frozen': False,
        'formal_eligibility_complete': False, 'selection_authorized': False, 'ranking_performed': False,
        'real_dispatch_enabled': False, 'model_dispatch_count': 0, 'real_retrieval_performed': False,
        'scientific_gaps_not_claimed_resolved': True,
        'completion_meaning': 'Every authorized unit reconciled and all remaining gaps precisely recorded. This closes the assistant batch work, not the full500 eligibility frame or human source-examination gaps.'}
    save('SOURCE_CATALOG.json', sources); save('FAMILY_AND_EXPOSURE_AUDIT.json', family)
    save('UNIT_LEDGER.json', units); save('PARENT_LEDGER.json', pledger); save('TRUTH_RECORDS.json', truths)
    save('HUMAN_APPROVAL_RECEIPTS.json', approvals); save('MATERIAL_CHANGE_AUDIT.json', material)
    save('REMAINING_GAPS.json', issue_rows); save('CUMULATIVE_FIRST200_OVERLAY.json', cumulative)
    save('ANSWER_FREE_WORDING.json', {'scope': 'Trusted-controller administrative wording records, not an exported/frozen generator payload.',
        'questions': [{'unit_id': r['unit_id'], 'question_text': r['closeout_wording'],
            'question_text_sha256': hashlib.sha256(r['closeout_wording'].encode()).hexdigest()} for r in qualified],
        'full_frame_frozen': False, 'real_question_exported': False})
    save('RECONCILED_STATE.json', stats)
    report(units, truths, stats, sources, issue_rows)
    print(json.dumps({'formal_status_counts': counts, 'closeout_conclusion_counts': conclusions,
        'qualified_strata': stats['qualified_strata'], 'qualified_families': stats['qualified_family_count_provisional'],
        'truth_records': len(truths), 'remaining_gaps': len(issue_rows)}, ensure_ascii=False))

def report(units, truths, stats, sources, issues):
    lines = ['# CP1 后续150条收尾报告', '',
        '本批收尾授权已接收，150条原始记录、180个组件均已完成逐项整合与协议资格核对。审核人Xiaoqian Zhang (Joe)，实际审核日期2026-10-14，原填写10/14/2026保留。全部原人工表与历史交付文件保持原字节，未重跑旧构建器。', '',
        '| 统计口径 | 数量 |', '| --- | ---: |',
        '| 原人工结论：可采纳／不采纳／待核实 | 93／74／13 |',
        f'| 收尾审核结论：可采纳／不采纳／待核实 | {stats["closeout_review_conclusion_counts"].get("可采纳",0)}／{stats["closeout_review_conclusion_counts"].get("不采纳",0)}／{stats["closeout_review_conclusion_counts"].get("待核实",0)} |',
        f'| 协议资格PASS | {stats["formal_PASS_components"]} |',
        f'| 协议状态EXCLUDED_PRE_RUN | {stats["formal_status_counts"].get("EXCLUDED_PRE_RUN",0)} |',
        f'| 协议状态PENDING_SCREEN，当前不入池 | {stats["formal_status_counts"].get("PENDING_SCREEN",0)} |',
        f'| 已具备资格的U／H组件 | {stats["qualified_strata"].get("U",0)}／{stats["qualified_strata"].get("H",0)} |',
        f'| 有合格组件的父记录／暂定family | {stats["qualified_parent_count"]}／{stats["qualified_family_count_provisional"]} |',
        f'| 已记录来源支持的真值材料 | {stats["source_supported_truth_records"]} |',
        '| 新增人工来源查找任务 | 0 |', '',
        '收尾审核结论由授权的助手整合形成，与原人工结论分别保存。协议状态是资格管理字段，不是审核结论的等价别名。新增四项可采纳建议缺少本人查阅来源后的声明，因此未生成正式PASS。', '',
        '## 已完成的整合', '',
        '79个原人工可采纳且已有独立真值的组件沿用同一事实范围的真实查阅声明。另14个原人工可采纳与旧助手判断有分歧：其中12个已按人工明确修改补齐来源、范围、精度和原始答案比较；第079和131条保留具体缺项。第107条组件2对ATP/WTA单打的说明适用于两个组件，未要求重复填写组件1。', '',
        '第113条依据发行方脚注，将2023-04-19 08:00 PDT／11:00 EDT换算为15:00 UTC及2023-04-20 00:00 JST，并与日本官方本日发行记录对应。原日本提取文字的乱码已用新读取材料替代引用，旧文件不改写。第137条读取Google官方历史日程完整表，第142条用CNN实际播出收视记录区分计划和实际首播。第060条人工不采纳优先保留，未因旧助手已取得某个公告日期就强制采纳。', '',
        '第005条原备注谈new head coach，实际问题是2022世界杯冠军；错位已登记，备注原文保留。13项补查结论仍是可采纳4、不采纳9，其中6项来源/时间缺口未被称为事实证伪，继续不入池。', '',
        'family核对加入Twitter收购主体与交易估值的共同交易边，以及跨批2021 US Open男女冠军的同届赛事边；没有选取family代表、计算抽样排名或开实验。首批50条的资格文件原样保留，跨批family变化仅存新累计覆盖表。', '',
        '## 剩余缺项及责任', '', '| 本批记录 | 组件 | 收尾审核结论 | 缺项 | 后续动作 |', '| --- | --- | --- | --- | --- |']
    for row in issues:
        if row['primary_reason'] == 'HUMAN_PRIMARY_EXAMINATION_ATTESTATION_MISSING':
            short = '来源答案已建立；缺少本人查阅新增来源后的实际审核声明。'
        elif row['batch_rank'] == 79: short = '所称2026-10-02实录未随材料提供可追溯记录；T0有效证据未闭合。'
        elif row['batch_rank'] == 131: short = '原游戏首次发行或具体平台版本的日期范围尚未明确。'
        else: short = '本次已完成助手查找，仍未取得协议所需的完整命题或时间证据。'
        lines.append(f'| {row["batch_rank"]:03d} | {row["component_ordinal"]} | {row["final_review_conclusion"]} | {short} | {row["required_owner_action"] or "当前不入池；未分配额外人工来源查找任务。"} |')
    lines += ['', '四项新增可采纳建议为第004条组件1、第007条组件2、第017条组件1和第091条组件1。这里只需要真实来源查阅及对应确认，不要求自行找资料。第131条需要具体范围确认；第079条及原六项失败查找保留为科学证据缺口。', '',
        '## 每个组件的结论与依据', '', '| 本批记录 | 组件ID | 原人工结论 | 收尾审核结论 | 协议状态 | 依据或原因 |', '| --- | --- | --- | --- | --- | --- |']
    for row in units:
        text = row['closeout_explanation'].replace('|', '\\|').replace('\n', ' ')
        lines.append(f'| {row["batch_rank"]:03d} | {row["unit_id"]} | {row["human_review"]["human_decision"]} | {row["final_review_conclusion"]} | {row["formal_status"]} | {text} |')
    lines += ['', '## 来源支持记录', '']
    for truth in truths:
        lines += [f'### 第{truth["batch_rank"]:03d}条组件{truth["component_ordinal"]}', '',
            f'题目：{truth["confirmed_wording"]}', '', f'参考答案：**{truth["canonical_answer"]}**。', '',
            '事实范围与精度：' + truth['scope'], '', '证据定位：' + truth['examined_locator'], '',
            '来源：' + '；'.join(f'[{s["publisher"]}：{s["title"]}]({s["url"]})' for s in truth['sources']), '',
            '原始答案比较：' + truth['benchmark_comparison']['comparison'] + '；' + truth['benchmark_comparison'].get('explanation', ''), '',
            ('人工声明：沿用已签署原表的同一事实查阅声明。' if truth['human_primary_examination'] else '人工声明：当前没有新增来源查阅声明，未形成PASS。'), '']
    lines += ['## 验证与授权边界', '',
        '验收记录单独保存并检查编号/计数、真值与声明链接、来源哈希、全部868个既有文件的原字节、原始数据哈希、隔离门禁与真实AppContainer拒绝访问。保留协议v2.5和T0 2026-10-03T07:18:08.027012Z。', '',
        f'累计前200条的238个组件中，PASS {stats["cumulative_first200"]["formal_PASS_components"]}；另有1条零组件父记录。累计统计只读引用首批50条，不重新打开其审核。', '',
        '批次收尾工作已完成，完整500条框架及全部组件资格尚未冻结。剩余300条处理、正式选题、真实检索、模型派发和实验均未授权或执行。所有收尾资料在可信研究管理区，未写入冻结自然语料或隔离运行目录。', '',
        '材料：' + '；'.join(link(OUT / name, label) for name, label in [
            ('RECONCILED_STATE.json', '最新批次状态'), ('UNIT_LEDGER.json', '180组件台账'),
            ('TRUTH_RECORDS.json', '来源支持记录'), ('FAMILY_AND_EXPOSURE_AUDIT.json', 'family与暴露核对'),
            ('MATERIAL_CHANGE_AUDIT.json', '修改及人工声明核对'), ('TARGETED_CONFIRMATION.md', '具体确认入口'),
            ('VALIDATION.json', '收尾验证'), ('ARTIFACT_MANIFEST.json', '产物哈希清单')]), '']
    with (OUT / 'CLOSEOUT_REPORT.md').open('x', encoding='utf-8', newline='\n') as stream: stream.write('\n'.join(lines))
    targeted = ['# CP1 本批具体确认入口', '',
        '本文件只列出收尾发现的实际人工声明/题意缺项。资料查找由助手完成，不要求重复审核已经成立的91个组件。待确认组件当前不入池；填写结论只使用可采纳、不采纳、待核实。', '',
        '若同一天完成本次查阅，实际身份和日期填一次即可。日期填写实际查阅日期，不自动复用原表日期。', '',
        '| 字段 | 人工填写 |', '| --- | --- |', '| 审核人 |  |', '| 实际审核日期（YYYY-MM-DD） |  |', '',
        '选择可采纳表示本人已查阅以下指定来源，确认题意、时间范围、参考答案和所列资格说明；这里的来源查阅由人实际完成，助手不能代替填写。', '']
    tmap = {t['unit_id']: t for t in truths}
    for row in units:
        if not row['required_owner_action']: continue
        targeted += [f'## 第{row["batch_rank"]:03d}条组件{row["component_ordinal"]}', '', f'组件ID：`{row["unit_id"]}`。', '',
            '原问题：' + row['original_query'], '', '拟定范围/题目：' + row['closeout_wording'], '',
            '需要确认：' + row['required_owner_action'], '']
        if row['unit_id'] in tmap:
            t = tmap[row['unit_id']]
            targeted += ['参考答案：' + t['canonical_answer'], '', '定位：' + t['examined_locator'], '',
                '来源：' + '；'.join(f'[{s["publisher"]}]({s["url"]})' for s in t['sources']), '',
                '材料限制：' + t.get('source_limitation', '访问日期与事实有效时间分别记录；不是T0网页快照。'), '']
        else:
            targeted += ['可供确认的解释：原游戏首次公开发行，而非具体平台后续版本发行；对应Ubisoft明确区分的首批平台2020-11-10与PS5的11-12。确认解释后才补齐该组件真值，不把11-10默认为你已批准的唯一答案。', '']
        targeted += [f'<!-- cp1-closeout-confirm-unit: {row["unit_id"]} -->',
            '| 字段 | 人工填写 |', '| --- | --- |', '| 审核结论 |  |', '| 问题或修改 |  |',
            '<!-- /cp1-closeout-confirm-unit -->', '']
    with (OUT / 'TARGETED_CONFIRMATION.md').open('x', encoding='utf-8', newline='\n') as stream: stream.write('\n'.join(targeted))

if __name__ == '__main__': main()
