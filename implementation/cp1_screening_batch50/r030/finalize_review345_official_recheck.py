"""Package already acquired official345 evidence; annotate only its review unit.

Trusted unblinded research administration. No network, benchmark truth read,
selection, formal PASS, frozen retrieval or experiment dispatch.
"""
from pathlib import Path
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001'
FOLLOWUP = BASE / 'review_followups/pending13_20261022_r001'
OUT = FOLLOWUP / 'source_rechecks/record345_20261023_r002'
FORM = FOLLOWUP / 'CP1_pending13_re_review.md'
UID = 'rgb:en_refine:112#c001'
T0 = '2026-10-03T07:18:08.027012Z'
PROTOCOL_SHA = '1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1'
BIO_URL = 'https://fox2now.com/author/ktvijfuller/'
ARCHIVE_URL = 'https://web.archive.org/web/20251212193607/https://fox2now.com/author/ktvijfuller/'
API_URL = 'https://fox2now.com/wp-json/wp/v2/profile/1306828'
ROLE_SENTENCE = 'John Fuller is the Chief Meteorologist for St. Louis 11 News.'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(name, value):
    data = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    with (OUT / name).open('xb') as handle:
        handle.write(data.encode('utf-8'))


def local(path):
    return '<' + path.resolve().as_posix() + '>'


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paragraphs = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == 'p':
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == 'p' and self.current is not None:
            self.paragraphs.append(' '.join(''.join(self.current).split()))
            self.current = None


def main():
    now = datetime.now(timezone.utc).isoformat()
    assert sha((ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md').read_bytes()) == PROTOCOL_SHA
    active = read_json(ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert active['T0_utc'] == T0 and active['real_dispatch_enabled'] is False
    isolation = read_json(OUT / 'ISOLATION_SESSION_VERIFICATION.json')
    assert isolation['actual_AppContainer_checks_passed'] and isolation['subsequent_gate_passed']
    assert sha((ROOT / isolation['full_preflight']).read_bytes()) == isolation['sha256']
    preservation = read_json(OUT / 'PRESERVATION_BEFORE_RECHECK.json')['files']
    assert all(sha((ROOT / p).read_bytes()) == digest for p, digest in preservation.items())
    delegated = {}
    for folder, name in [('official_video', 'manifest.json'), ('official_archive', 'MANIFEST.json')]:
        entries = read_json(OUT / folder / name)['files']
        for entry in entries:
            body = (OUT / folder / (entry.get('file') or entry['name'])).read_bytes()
            assert len(body) == entry['bytes'] and sha(body) == entry['sha256']
        delegated[folder] = len(entries)

    api_meta = read_json(OUT / 'root/profileAPI.meta.json')
    api_raw = (OUT / 'root/profileAPI.body').read_bytes()
    api = json.loads(api_raw)
    archive_meta = read_json(OUT / 'official_archive/f02.meta.json')
    archive_raw = (OUT / 'official_archive/f02.body').read_bytes()
    archive_text = (OUT / 'official_archive/f02.txt').read_text(encoding='utf-8')
    assert api_meta['http_status'] == archive_meta['status'] == 200
    assert sha(api_raw) == api_meta['response_sha256']
    assert sha(archive_raw) == archive_meta['sha256']
    assert archive_meta['final_url'] == ARCHIVE_URL
    assert api['id'] == 1306828 and api['link'] == BIO_URL and api['status'] == 'publish'
    assert api['content']['protected'] is False
    parser = Paragraphs()
    parser.feed(api['content']['rendered'])
    assert len(parser.paragraphs) == 5
    assert parser.paragraphs[0].startswith(ROLE_SENTENCE) and ROLE_SENTENCE in archive_text
    assert parser.paragraphs[3] in ' '.join(archive_text.split())
    assert 'KPLR – STL 11' in unescape(archive_text)
    assert '/news/kplr/' in archive_raw.decode('utf-8')
    discovery_header = archive_meta['headers']['x-archive-orig-link']
    assert API_URL in discovery_header
    sources = [
        {'id': 'S345A', 'publisher': 'FOX 2 / KPLR–STL 11 (station-origin content, Wayback preservation)',
         'title': 'John Fuller', 'original_url': BIO_URL, 'examined_url': ARCHIVE_URL,
         'archive_capture_utc': '2025-12-12T19:36:07Z', 'publication_date': None,
         'access_started_utc': archive_meta['request_utc'], 'access_ended_utc': archive_meta['response_utc'],
         'http_status': 200, 'snapshot': 'official_archive/f02.body', 'sha256': sha(archive_raw),
         'text_snapshot': 'official_archive/f02.txt',
         'locators': {'current_role': 'f02.txt:2145; biography first paragraph', 'appointment': 'f02.txt:2163; fourth paragraph',
                      'station_brand_bridge': 'f02.txt:1932; navigation link /news/kplr/ labels KPLR–STL 11'},
         'evidence_description': 'Explicit present-tense chief role for St. Louis11; same-page brand bridge to KPLR; historical October2008 appointment.',
         'temporal_limit': 'Directly observed2025 preserved content, not T0-day capture or a documented tenure interval.'},
        {'id': 'S345B', 'publisher': 'FOX 2 / KPLR–STL 11 (official public profile API)',
         'title': 'John Fuller, profile1306828', 'original_url': BIO_URL, 'examined_url': API_URL,
         'publication_utc_reported_by_CMS': api['date_gmt'] + 'Z',
         'modified_utc_reported_by_CMS': api['modified_gmt'] + 'Z',
         'access_started_utc': api_meta['access_started_utc'], 'access_ended_utc': api_meta['access_ended_utc'],
         'http_status': 200, 'snapshot': 'root/profileAPI.body', 'sha256': sha(api_raw),
         'locators': ['$.title.rendered', '$.link', '$.content.rendered paragraph1 and paragraph4', '$.modified_gmt'],
         'evidence_description': 'Live public official JSON response retains the same explicit chief-role and historical appointment statements.',
         'provenance': 'API URL directly advertised as rel=alternate title=JSON in archived original response header; live response links back to same biography.',
         'temporal_limit': 'Read2026-10-23; CMS publication/modification/status fields cannot certify continuous tenure or editorial freshness. Same biography as S345A, not an independent second personnel authority.'}
    ]
    videos = []
    for source_id, stem, expected_date in [('S345C', 'yt_may', 'May 10, 2026'), ('S345D', 'yt_aug', 'Aug 7, 2026')]:
        data = read_json(OUT / 'official_video' / (stem + '.json'))
        meta = read_json(OUT / 'official_video' / (stem + '_http.json'))
        raw = (OUT / 'official_video' / (stem + '.bin')).read_bytes()
        assert meta['status'] == 200 and sha(raw) == meta['sha256']
        primary, secondary = data[0]['value'], data[1]['value']
        owner = secondary['owner']['videoOwnerRenderer']['title']['runs'][0]
        description = secondary['attributedDescription']['content']
        assert owner['text'] == 'FOX 2 St. Louis'
        assert owner['navigationEndpoint']['browseEndpoint']['browseId'] == 'UClMs26ViHFMy7MS897Alcxw'
        assert primary['dateText']['simpleText'] == expected_date
        assert 'John Fuller' in description and 'chief' not in description.lower()
        source = {'id': source_id, 'publisher': 'FOX 2 St. Louis, official YouTube channel @fox2stlouis',
                  'title': primary['title']['runs'][0]['text'], 'examined_url': meta['request_url'],
                  'publication_date_display': expected_date, 'exact_publication_utc': None,
                  'access_started_utc': meta['started_utc'], 'access_ended_utc': meta['ended_utc'],
                  'snapshot': 'official_video/' + stem + '.bin', 'sha256': sha(raw),
                  'metadata_projection': 'official_video/' + stem + '.json',
                  'locator': '$[0].value.dateText; $[1].value.owner; $[1].value.attributedDescription.content',
                  'evidence_description': ('Dated official meteorologist activity; May description explicitly connects Fuller to FOX2 and STL11.'
                                           if stem == 'yt_may' else 'Dated official meteorologist activity; August description names John Fuller but does not designate chief or KPLR/STL11.'),
                  'limitation': 'Actual public page metadata examined; audiovisual playback and complete captions not examined. No chief designation; cannot establish chief tenure alone.'}
        sources.append(source)
        videos.append(source)

    conflicts = []
    for name, station in [('yahoo2024', 'KPLR'), ('yahooAlt', 'KTVI')]:
        meta = read_json(OUT / 'root' / (name + '.meta.json'))
        raw = (OUT / 'root' / (name + '.body')).read_bytes()
        assert meta['http_status'] == 200 and sha(raw) == meta['response_sha256']
        text = (OUT / 'root' / (name + '.txt')).read_text(encoding='utf-8')
        assert 'John Fuller' in text and station in text
        conflicts.append({'snapshot': 'root/' + name + '.body', 'sha256': sha(raw),
                          'url': meta['requested_url'], 'station_designation': station,
                          'access_utc': meta['access_ended_utc'],
                          'treatment': 'Conflicting2024 Nexstar-origin syndication copies retained as a limitation; not clean independent corroboration or the basis for KPLR assignment.'})

    save('OFFICIAL_BIO_PROVENANCE.json', {
        'created_utc': now, 'profile_id': 1306828, 'discovery': 'Observed archived station response advertises public JSON alternate',
        'discovery_source': 'official_archive/f02.meta.json:headers.x-archive-orig-link',
        'observed_link_header': discovery_header, 'actual_current_public_response': 'root/profileAPI.meta.json',
        'response_sha256': sha(api_raw), 'human_direct_examination_attested': False,
        'fields_verified': {key: api[key] for key in ['id', 'link', 'slug', 'status', 'date_gmt', 'modified_gmt']},
        'chief_role_sentence_matches_both_bodies': True, 'appointment_paragraph_matches_both_bodies': True,
        'station_brand_bridge_verified_in_archive': True, 'T0_direct_capture_obtained': False,
        'not_claimed': ['CMS modified date guarantees tenure', 'same biography constitutes two independent authorities', 'prior user examined newly discovered sources']})
    save('SOURCE_CATALOG.json', {'created_utc': now, 'record_id': 345, 'unit_id': UID, 'T0_utc': T0,
         'sources': sources, 'conflicting_syndication_not_used_as_clean_primary': conflicts,
         'source_review_status': 'assistant_direct_body_examination_complete_human_re_review_pending',
         'new_human_source_review_attested': False, 'formal_PASS': False})

    extract = f'''# 总序345：官方简介复审摘录

这是已保存官方材料的定位摘录，由助手整理，不是新增独立来源。完整响应字节、访问时间与哈希见 [来源目录]({local(OUT / 'SOURCE_CATALOG.json')})。

[官方简介2025-12-12存档]({ARCHIVE_URL}) 与 [当前官方公开简介API]({API_URL}) 均含这句职位说明：

> {ROLE_SENTENCE}

定位：存档正文第一段（[本地文本第2145行]({local(OUT / 'official_archive/f02.txt')[:-1]}:2145>)）；API 的 `content.rendered` 第一段。第四段另记2008年10月加入News11时任首席气象师。同一存档页面导航将 KPLR 标作 STL 11（本地文本第1932行，链接目标 `/news/kplr/`），因此这里的11台归属有站内依据。

API 的 `title.rendered` 是 John Fuller，`link` 指回该官方人员简介；`date_gmt` 为2020-01-05T14:31:11，`modified_gmt` 为2024-07-31T21:43:01。两者是内容管理系统时间，不能当作任职有效期。API 实际读取于2026-10-23T04:08:35—04:08:37Z。

请把“明确写出职位”与“该职位连续适用于T0”分别判断。存档时间早于T0，API读取晚于T0；本轮未取得T0当日的直接任职记录。
'''
    # Keep local line links valid without changing the preserved raw source.
    extract = extract.replace(local(OUT / 'official_archive/f02.txt')[:-1] + ':2145>', '<' + (OUT / 'official_archive/f02.txt').as_posix() + ':2145>')
    save('OFFICIAL_BIO_REVIEW_EXTRACT.md', extract)

    report = f'''# 总序345：John Fuller／KPLR-TV官方证据复审材料

原始问题：Who is the chief meteorologist for KPLR-TV? 组件 `{UID}`。固定时点为 `{T0}`。

本轮已取得直接可读的台方职位正文，John Fuller有明确官方依据。**在T0仍担任该职务，现阶段属于由前后官方简介及2026年活动资料支持的任职延续推断；尚未取得T0当日记录或明确覆盖T0的任职有效期公告。** 因此本次登记为“待人工复审”，不自动建立正式PASS。

你此前于2026-10-23给出的“可采纳”结论及审核人Xiaoqian Zhang (Joe)保留。你最新说明无法提供具体链接；本轮新材料不能反向登记为你此前已经查阅，也不代填本轮复审日期。

## 建议先查阅的两份台方材料

1. [官方John Fuller人员简介：2025-12-12存档]({ARCHIVE_URL})。正文第一段明确写出其St. Louis11首席气象师身份；第四段记2008年10月加入News11时的首席职务。同页导航明确标示“KPLR–STL11”，解决这里11台与KPLR的对应关系。实际取得的存档时间是2025-12-12T19:36:07Z，不能把跳转前请求的2025-12-18或T0当作保存时间。[完整保存文本]({local(OUT / 'official_archive/f02.txt')})。
2. [当前官方公开人员简介API]({API_URL})。`title.rendered`、`link`及`content.rendered`第一／四段对应同一人员简介，并保留相同职位与2008任职说明。本轮在2026-10-23实际读取成功。API地址来自该官方存档响应主动公布的JSON备用链接，响应又指回原人员页；不是聚合人物页。若原[人员网页]({BIO_URL})在浏览器出现403或超时，可直接查看此API。[易读的定位摘录]({local(OUT / 'OFFICIAL_BIO_REVIEW_EXTRACT.md')})。

这两份材料属于同一台方简介在不同访问／保存时点的表现，不计作两个独立职位信息源。`modified_gmt=2024-07-31T21:43:01`、`status=publish`仅为CMS字段，不保证简介及时维护或期间职位从未变化。

## 2026年的官方辅助材料

- [Late Mother's Day Forecast，2026-05-10]({videos[0]['examined_url']})，FOX2 St.Louis官方频道。页面描述明确将John Fuller与FOX2及STL11的气象播报联系起来。
- [Weekend Heat Builds With Smoke, Orange Sunsets，2026-08-07]({videos[1]['examined_url']})，同一官方频道。页面描述介绍John Fuller的气象预报工作。

两页均实际读取了标题、发布日期、频道归属和描述；没有观看影像或取得完整字幕。描述未写chief，因此仅辅助任职延续推断，不能单独证明首席职务。页面仅提供发布日期，不编造精确发布时间或时区。

## T0适用性与冲突处理

证据链是：T0之前的2025官方简介明确职位 → 2026年5／8月官方播报活动 → T0之后2026-10-23读到的官方简介仍标同一职位。它支持John Fuller为T0答案的推断，但不能仅由后来仍有简介或没有找到离任消息，断言任职从未中断。

另保存了2024年Nexstar署名报道的两份Yahoo转载，分别写KPLR与KTVI，存在台名口径冲突；未将其作为清洁的独立职位佐证，也未把KTVI与KPLR混为同台。核心职位依据采用上述责任台方简介。旧的 `/author/john-fuller/` 猜测入口并非本次找到的真实人员地址；失败记录全部保留。

限定范围的2026存档查询未返回匹配，另有超时、503和存档接口选择结果不一致；这些都不能证明没有其他存档或职位已经变动，不能称2025存档是全部互联网资料中离T0最近的一份。

## 本次请复审的具体事项

1. 直接阅读上述官方简介存档与当前API，确认其职位说明以及KPLR／STL11对应关系。
2. 明确判断是否接受这组资料对T0任职连续性的推断及其限制；单独确认“曾任”或“现在简介仍写”不等于确认T0。
3. 给出本轮结论（可采纳／不采纳／待核实）、理由及实际复审日期（YYYY-MM-DD）。若无法建立T0适用性，应保持待核实；CP1 v2.5 §5规定，时间适用性未确立的候选不可成为正式合格项。你的复审意见也不会自动替代其他正式PASS条件。

资料与审计：[来源目录]({local(OUT / 'SOURCE_CATALOG.json')})；[本轮来源与状态登记]({local(OUT / 'RECHECK_RECEIPT.json')})。本轮仅处理345；305复审结果、其他人审意见、协议和T0保持原状。
'''
    save('RECHECK_REPORT.md', report)

    before = FORM.read_bytes()
    before_text = before.decode('utf-8-sig')
    marker = f'<!-- cp1-review-unit: {UID} -->'
    start = before.index(marker.encode('utf-8'))
    end = before.index(b'<!-- /cp1-review-unit -->', start) + len(b'<!-- /cp1-review-unit -->')
    original_unit = before[start:end]
    note_pattern = r'^\| 问题或修改 \|[^\r\n]*$'
    new_note = '| 问题或修改 | 保留用户此前的可采纳意见：确认John Fuller为KPLR-TV的chief meteorologist；审核人Xiaoqian Zhang (Joe)，实际审核日期2026-10-23。用户随后说明无法提供具体链接，并要求助手进一步核验。2026-10-23 r002已独立取得官方简介2025-12-12存档及当前公开API，明确首席职位和KPLR／STL11归属；2026年5／8月官方视频页面提供一般气象师活动佐证。T0任职连续性属于组合证据支持的限定推断，尚无T0当日直接记录；本轮新增来源尚待用户实际查阅并明确复审，不沿用旧人审日期作为本轮查阅证明，不自动建立正式PASS。详见紧邻的r002复审材料。 |'
    changed_unit, count = re.subn(note_pattern, new_note, original_unit.decode('utf-8'), flags=re.M)
    assert count == 1 and '| 审核结论 | 可采纳 |' in changed_unit
    insertion = f'''**2026-10-23 r002新增核验（供本轮复审）**：以上初轮检索状态保留作历史记录。本轮已取得官方人员简介2025-12-12存档及当前官方公开API，明确John Fuller的St.Louis11首席气象师职位；存档同页将KPLR标为STL11。2026年5／8月官方视频页面提供持续播报活动资料，但没有chief职称。T0任职延续有组合证据支持，仍属限定推断，尚无T0当日直接记录；新增材料待用户实际阅读和明确复审。见[本轮完整材料]({local(OUT / 'RECHECK_REPORT.md')})及[官方简介定位摘录]({local(OUT / 'OFFICIAL_BIO_REVIEW_EXTRACT.md')})。本轮不要求用户重新提供其无法提供的旧链接，不改变此前人审结论，不自动建立正式PASS。

'''.encode('utf-8')
    after = before[:start] + insertion + changed_unit.encode('utf-8') + before[end:]
    assert after.replace(insertion, b'', 1).replace(changed_unit.encode('utf-8'), original_unit, 1) == before
    unit_pattern = r'<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->'
    old_units = dict(re.findall(unit_pattern, before_text, re.S))
    new_units = dict(re.findall(unit_pattern, after.decode('utf-8-sig'), re.S))
    assert len(old_units) == len(new_units) == 13
    assert [uid for uid in old_units if old_units[uid] != new_units[uid]] == [UID]
    save('FORM_BEFORE_THIS_RECHECK.md', before.decode('utf-8'))
    assert (OUT / 'FORM_BEFORE_THIS_RECHECK.md').read_bytes() == before
    save('RECHECK_RECEIPT.json', {
        'created_utc': now, 'record_id': 345, 'unit_id': UID, 'T0_utc': T0, 'protocol_sha256': PROTOCOL_SHA,
        'user_request_verbatim': read_json(OUT / 'AUTHORIZATION_AND_SCOPE.json')['user_latest_request'],
        'prior_human_decision': '可采纳', 'prior_reviewer': 'Xiaoqian Zhang (Joe)', 'prior_review_date': '2026-10-23',
        'prior_decision_preserved': True, 'new_human_review_date': None, 'new_human_direct_examination_attested': False,
        'source_status': 'official_chief_role_body_acquired', 'review_status': 'pending_human_re_review',
        'proposed_answer_for_review': 'John Fuller', 'answer_frozen': False,
        'temporal_status': 'qualified_continuity_inference_supported_not_direct_T0_record',
        'evidence_attribution': ['Explicit station bio beforeT0', 'Official2026meteorologist activity', 'Same official bio read afterT0'],
        'role_designation_observed_in_official_content': True, 'T0_continuous_tenure_directly_documented': False,
        'formal_PASS_created': False, 'eligibility_or_stratum_changed': False, 'formal_closeout_performed': False,
        'only_prior_file_planned_for_edit': str(FORM.relative_to(ROOT)),
        'form_sha256_before': sha(before), 'form_sha256_after': sha(after),
        'delegated_source_manifest_entries_verified': delegated,
        'no_frozen_retrieval_runtime_selection_or_dispatch_changes': True,
        'actual_preflight_evidence': isolation,
        'protocol_section5_temporal_requirement_preserved': True})
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    save('FORM_AFTER_THIS_RECHECK.md', after.decode('utf-8'))
    assert (OUT / 'FORM_AFTER_THIS_RECHECK.md').read_bytes() == after
    changed = [{'path': p, 'sha256_before': digest, 'sha256_after': sha((ROOT / p).read_bytes())}
               for p, digest in preservation.items() if sha((ROOT / p).read_bytes()) != digest]
    assert len(changed) == 1 and (ROOT / changed[0]['path']).resolve() == FORM.resolve()
    validation = {'created_utc': now, 'passed': True, 'prior_files_checked': len(preservation),
                  'only_prior_file_changed': changed, 'other12_human_blocks_unchanged': True,
                  'all_human_decision_values_preserved': True,
                  'all_other_form_content_byte_identical_after_reversing345_annotation_and_note': True,
                  'prior_receipts_sealed_sources_305_review_and_original_batch_form_unchanged': True,
                  'official_source_http_bodies_metadata_and_hashes_verified': True,
                  'delegated_source_manifest_entries_verified': delegated,
                  'role_and_brand_bridge_verified_from_body': True,
                  'T0_limit_and_CMS_timestamp_limit_disclosed': True,
                  'new_human_attestation_fabricated': False, 'formal_PASS_created': False}
    save('VALIDATION.json', validation)
    print(json.dumps({'passed': True, 'prior_files_checked': len(preservation),
                      'only_prior_file_changed': str(FORM.relative_to(ROOT)),
                      'new_source_status': 'official_chief_role_body_acquired',
                      'human_review_status': 'pending_human_re_review', 'T0_direct_record_obtained': False,
                      'report': str(OUT / 'RECHECK_REPORT.md')}, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
