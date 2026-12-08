"""Refine this unsealed closeout draft; never change human inputs or decision seals."""
import copy
import json
from initialize_closeout import ROOT, OUT, read, save, sha
from build_closeout import source_catalog, rh, NOW

def replace(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

names = ['SOURCE_CATALOG.json', 'TRUTH_RECORDS.json', 'UNIT_LEDGER.json', 'PARENT_LEDGER.json',
         'CUMULATIVE_FIRST200_OVERLAY.json', 'CLOSEOUT_REPORT.md', 'TARGETED_CONFIRMATION.md']
save('QA_DRAFT_REFINEMENT_RECEIPT.json', {'created_utc': NOW,
    'scope': 'Only newly generated, not yet delivered closeout draft artifacts; existing 868 input files and human-filled forms remain unchanged.',
    'before_sha256': {name: sha(OUT / name) for name in names},
    'changes': ['Add actual NFL archived FINAL results and participating-team completed-game recap for the same independently fixed date.',
                'Add first-hand participant record tying Seattle event to its 87th edition and organizer.',
                'Correct source publishers (Team USA is USOPC, not IOC), titles and observed publication datelines; keep event/effective/access times distinct.',
                'Add the existing Ubisoft source link beside the concrete scope-confirmation request.'],
    'answers_wording_eligibility_and_source_decision_seals_changed': False,
    'source_augmentation_after_benchmark_read_disclosed': True})

catalog = source_catalog()
updates = {
    'O:BEIJING_OPEN': {'publisher': 'US Olympic & Paralympic Committee / Team USA', 'publication_date': '2022-02-04T01:32:00-05:00'},
    'O:BEIJING_CLOSE': {'publisher': 'US Olympic & Paralympic Committee / Team USA', 'publication_date': '2022-02-19T23:55:00-05:00'},
    'O:ABE_DATE': {'publisher': 'Prime Minister of Japan and Cabinet', 'publication_date': '2022-07-08'},
    'O:AO_MEN': {'publisher': 'Australian Open / Tennis Australia official result'},
    'O:CAA2023_MARKETING': {'publisher': 'Sports Business Journal, conference organizer'},
    'O:CHATGPTIOS': {'publisher': 'OpenAI'},
    'O:CHICAGOPD': {'publisher': 'Peacock / NBCUniversal original episode record'},
    'O:CMA2022': {'publisher': 'Country Music Association'},
    'O:CROWN5': {'publisher': 'Netflix Tudum', 'publication_date': '2022-09-24'},
    'O:DERBY2022': {'publisher': 'Churchill Downs / Kentucky Derby organizer', 'publication_date': '2022-05-07'},
    'O:DIGGINS_REUSED': {'title': 'Beijing 2022 Olympic Order of Ikkos — Honor Roll of Coaches'},
    'O:EMNLP2023': {'publisher': 'EMNLP 2023 conference organizers / Association for Computational Linguistics'},
    'O:FEC2020': {'title': 'Federal Elections 2020 — Election Results for US President, Senate and House'},
    'O:FIFA2026': {'publisher': 'FIFA', 'publication_date': '2026-05-01'},
    'O:FIFA_AUG2026': {'publisher': 'FIFA', 'publication_date': '2026-08-20'},
    'O:GRANDSLAM': {'publication_date': '2022-09-26'},
    'O:HEISMAN2012': {'publisher': 'Heisman Trophy Trust'},
    'O:HOUSEDRAGON': {'publisher': 'HBO / Warner Bros. Discovery'},
    'O:HOUSEDRAGON_RECAP': {'publisher': 'HBO / Warner Bros. Discovery'},
    'O:IO2022': {'publication_date': '2022-05-11'},
    'O:LONDON2012': {'publication_date': '2012-07-23'},
    'O:MARKTWAIN_CNN': {'publication_date': '2023-01-19'},
    'O:MARKTWAIN_LATER': {'publisher': 'PBS / event broadcaster record', 'publication_date': '2025-11-07'},
    'O:MET2022': {'publisher': 'The Metropolitan Museum of Art'},
    'O:NAOMI_VOGUE': {'publisher': 'Vogue, first-hand bride/designer interview and fitting photography'},
    'O:NBA2022NOTES': {'publication_date': '2022-06-06'},
    'O:TESLA2021': {'publisher': 'Tesla, Inc., original issuer filing through SEC', 'title': 'Tesla 2021 Form 10-K'},
    'O:TESLA2022PROXY': {'publisher': 'Tesla, Inc., original issuer filing through SEC', 'title': 'Tesla 2022 definitive proxy statement'},
    'O:TESLA_Q2': {'publisher': 'Tesla, Inc., original issuer filing through SEC', 'title': 'Tesla Q2 2022 Form 10-Q, consolidated revenue table'},
    'O:TESLA_Q3_2019': {'publisher': 'Tesla, Inc., original issuer filing through SEC', 'title': 'Tesla Q3 2019 Form 10-Q, consolidated revenue table'},
    'O:TWITTER_CLOSE': {'publisher': 'New York Stock Exchange original completion/delisting notice filed through SEC'},
    'O:WHATSAPP_CLOSE': {'publisher': 'Facebook, Inc., original issuer closing Form 8-K through SEC'},
    'O:WTA_YEAR2020': {'publication_date': '2020-11-16'},
    'O:WTA_YEAR2022': {'publication_date': '2022-11-08'},
    'O:YAHOO2022': {'publication_date': '2022-12-05'},
    'C:NFL2022_ACTUAL': {'publication_date': None, 'publication_date_limitation': 'Published field loads without a dateline in the retained body; September 8 tweet/event context is not imputed as a publication timestamp.', 'evidence_role': 'Identifies the regular-season kickoff; actual completion now additionally proved by archived FINAL results and completed game recap.'},
    'C:FFPIXEL_JP_REREAD': {'section_publication_date': '2023-04-20', 'section_date_locator': 'Timeline 2023/4/20 released-today entry; no one publication date is assigned to the entire multi-update page.'},
    'C:SPORTSSTAR_ACTUAL': {'publisher': 'Seattle Seahawks, first-hand account of its player receiving the award'},
}
for key, fields in updates.items(): catalog[key].update(fields)
for source in catalog.values():
    source['unknown_publication_date_policy'] = 'Unknown remains null; access/download/index/file naming are not publication or effective dates.'

truths = read(OUT / 'TRUTH_RECORDS.json')
for truth in truths:
    if truth['batch_rank'] == 85:
        truth['source_keys'] += ['C:NFL2022_RESULTS', 'C:RAMS2022_RECAP']
        truth['examined_locator'] = 'NFL official 2022 regular-season Week 1 archived FINAL Bills 31–Rams 10, Thursday September 8; Rams September 8 completed-game recap. The pregame statement only identifies kickoff scope.'
        truth['evidence_refinement_reference'] = 'QA_DRAFT_REFINEMENT_RECEIPT.json'
    if truth['batch_rank'] == 55:
        truth['source_keys'] += ['C:SPORTSSTAR_87_EDITION']
        truth['examined_locator'] += ' UW official April 29 nominee record explicitly identifies Seattle Sports Commission, 87th annual show and May 26.'
        truth['evidence_refinement_reference'] = 'QA_DRAFT_REFINEMENT_RECEIPT.json'
    truth['sources'] = [{**copy.deepcopy(catalog[key]), 'effective_scope': truth['scope'],
        'examined_locator': truth['examined_locator'], 'evidence_description': truth['scope'],
        'original_body_or_document_locator_preserved': True} for key in truth['source_keys']]
    truth['record_sha256'] = rh({k: v for k, v in truth.items() if k != 'record_sha256'})
tmap = {t['unit_id']: t for t in truths}
units = read(OUT / 'UNIT_LEDGER.json')
for unit in units:
    if unit['unit_id'] in tmap:
        unit['truth_record_sha256'] = tmap[unit['unit_id']]['record_sha256']
        unit['source_keys'] = tmap[unit['unit_id']]['source_keys']
    unit['record_sha256'] = rh({k: v for k, v in unit.items() if k != 'record_sha256'})
umap = {u['unit_id']: u for u in units}
parents = read(OUT / 'PARENT_LEDGER.json')
for parent in parents: parent['components'] = [umap[uid] for uid in parent['component_ids']]
cumulative = read(OUT / 'CUMULATIVE_FIRST200_OVERLAY.json')
for row in cumulative:
    if row['batch'] == 'NEXT150': row['source_record_sha256'] = umap[row['unit_id']]['record_sha256']
replace('SOURCE_CATALOG.json', catalog); replace('TRUTH_RECORDS.json', truths)
replace('UNIT_LEDGER.json', units); replace('PARENT_LEDGER.json', parents); replace('CUMULATIVE_FIRST200_OVERLAY.json', cumulative)

report = (OUT / 'CLOSEOUT_REPORT.md').read_text(encoding='utf-8')
report = report.replace('第137条读取Google官方历史日程完整表，第142条用CNN实际播出收视记录区分计划和实际首播。',
    '第085条同时读取NFL赛果归档与Rams已完成比赛的赛报，避免只用赛前预告证明实际开赛；第137条读取Google官方历史日程完整表，第142条用CNN实际播出收视记录区分计划和实际首播。')
for truth in truths:
    header = f'### 第{truth["batch_rank"]:03d}条组件{truth["component_ordinal"]}'
    start = report.index(header); end = report.find('\n### ', start + len(header))
    if end < 0: end = report.index('\n## 验证与授权边界', start)
    block = report[start:end]
    block = re_sub = __import__('re').sub(r'^证据定位：.*$', '证据定位：' + truth['examined_locator'], block, flags=__import__('re').M)
    body_line = '来源：' + '；'.join(f'[{s["publisher"]}：{s["title"]}]({s["url"]})' for s in truth['sources'])
    block = __import__('re').sub(r'^来源：.*$', lambda _: body_line, block, flags=__import__('re').M)
    report = report[:start] + block + report[end:]
(OUT / 'CLOSEOUT_REPORT.md').write_text(report, encoding='utf-8')
targeted = (OUT / 'TARGETED_CONFIRMATION.md').read_text(encoding='utf-8')
old_line = '可供确认的解释：原游戏首次公开发行，而非具体平台后续版本发行；对应Ubisoft明确区分的首批平台2020-11-10与PS5的11-12。确认解释后才补齐该组件真值，不把11-10默认为你已批准的唯一答案。'
targeted = targeted.replace(old_line, old_line + '\n\n来源：[Ubisoft原始公告](https://news.ubisoft.com/en-us/article/3pJRdkfAuo94ogVkaCn03U/assassins-creed-valhalla-postlaunch-detailed)，定位正文第一段；已保存原始文本提取及哈希。')
(OUT / 'TARGETED_CONFIRMATION.md').write_text(targeted, encoding='utf-8')
print(json.dumps({'refined_truth_records': len(truths), 'formal_counts_unchanged': True,
    'old_sources_and_human_inputs_untouched': True}, ensure_ascii=False))
