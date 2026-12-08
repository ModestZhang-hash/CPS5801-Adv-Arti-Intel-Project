"""Build an owner-review supplement; preserve every previously received file."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next50_20261014_r001'
OUT = BASE / 'review_followups/targeted_234_238_245_20261015_r001'


def sha(data): return hashlib.sha256(data).hexdigest()


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, ensure_ascii=False, indent=2); f.write('\n')


def main():
    preservation = json.loads((OUT/'PRESERVATION_BEFORE.json').read_text(encoding='utf-8'))
    assessment_path = OUT/'SOURCE_ASSESSMENT_PRE_BENCHMARK.json'
    assessment = json.loads(assessment_path.read_text(encoding='utf-8'))
    seal = json.loads((OUT/'SOURCE_ASSESSMENT_SEAL.json').read_text(encoding='utf-8'))
    assert sha(assessment_path.read_bytes()) == seal['assessment_sha256']
    assert [r['global_rank'] for r in assessment['records']] == [234,238,245]
    raw_path = OUT/'234_RAW_BENCHMARK_PROJECTION.json'
    raw = json.loads(raw_path.read_text(encoding='utf-8'))
    assert raw['source_assessment_sha256'] == seal['assessment_sha256']
    assert raw['projection']['query'] == 'When was Overwatch 2 released?'
    aliases = raw['projection']['answer']
    assert aliases == [['October 4 2022','Oct 4, 2022','Oct. 4, 2022','October 4, 2022',
                       '4 October 2022','4 Oct, 2022','4 Oct., 2022','4 October, 2022']]
    now = datetime.now(timezone.utc).isoformat()
    comparison = {
        'created_utc':now,'unit_id':'rgb:en_refine:82#c001','independent_answer':'2022-10-04',
        'comparison':'BENCHMARK_MATCH','raw_answer_unchanged':aliases,
        'comparison_reason':'All eight raw variants express the same full2022-10-04date as the source-supported first-public-live-game reference. No missing year or inferred benchmark content.',
        'scope_limit':'This is date-value equivalence under the explicitly stated first-public-release scope; matching benchmark does not resolve the original released wording ambiguity or establish eligibility.',
        'source_assessment_sha256':seal['assessment_sha256'],'raw_projection_sha256':sha(raw_path.read_bytes()),
        'benchmark_used_to_choose_truth_scope_or_eligibility':False,'prior_benchmark_comparison_rewritten':False,
        'other_two_units_benchmark_not_newly_read':True,'formal_PASS_created':False}
    save('234_BENCHMARK_COMPARISON.json',comparison)

    access = json.loads((OUT/'SOURCE_ACCESS_INDEX.json').read_text(encoding='utf-8'))
    valid = []
    for source in access:
        key = source['key']
        row = {**source,'supporting_body_accepted':False}
        if key == '238_APPLEMUSIC':
            row.update(rejection_reason='DirectHTTP redirected to music.apple.com/cn/new, not the requested album.',
                       replacement_method='CorrectUSalbum directly examined with web__run; seeWEB_PRIMARY_READS.json, source turn8view0lines12-20.')
        elif key == '234_ACTUAL_LAUNCH':
            row.update(rejection_reason='DirectHTTP403; do not treat error body as issuer evidence.',
                       replacement_method='Issuer page body directly read with web__run; seeWEB_RELEASE_READS.json turn9view1 and preserved earlier receipt source transcript.')
        else:
            assert source.get('http_status') == 200
            row['supporting_body_accepted'] = True
        if key == '238_LABEL_NEWS':
            row['role_limit']='News-list date/description discrepancy only, not a confirmed original-release-date field.'
        if key == '238_APPLE_DATE_GUIDE':
            row['role_limit']='Current general metadata semantics; no claim this exact rule text was captured in2022.'
        if key == '245_NEWEN_PARTNER':
            row['role_limit']='Primary partner release confirms a historical appointment. Heading has no explicit year or exact appointment-effective date; does not certifyT0latest-appointee history.'
        valid.append(row)
    save('SOURCE_CATALOG_SUPPLEMENT.json',valid)
    album=json.loads((OUT/'sources/238_ITUNES.json').read_text(encoding='utf-8'))
    assert album['results'][0]['collectionId']==1632268900
    assert album['results'][0]['wrapperType']=='collection'
    assert album['results'][0]['trackCount']==10
    assert album['results'][0]['releaseDate']=='2022-09-09T07:00:00Z'
    save('238_FIELD_AND_VERSION_CHECK.json',{
        'collection_identity':{k:album['results'][0][k] for k in ('wrapperType','collectionType','collectionId','artistName','collectionName','trackCount','copyright','releaseDate','country')},
        'album_and_tracks_distinguished':True,'song_records':len(album['results'])-1,
        'earlier_track_example':{'name':'River','releaseDate':next(s['releaseDate'] for s in album['results'][1:] if s['trackName']=='River')},
        'date_is_not_access_or_download_time':True,
        'scope_supported':'Album-level2022-09-09inApplecatalog; full10songrecord is not a single or EP.',
        'catalog_field_semantics_limit':'CurrentAppleoriginal-issue rules explain intended metadata semantics but are not a source-specific2022delivery audit trail.',
        'label_site_recovered':'https://www.melodyplace.com/',
        'label_news_listing_date':'2024-09-09','label_listing_date_type':'Not established as original-release event date; publication/migration/reissue/error not resolved.',
        'final_original_release_adjudication':None,'assistant_recommendation':'待核实','human_decision_unchanged':True})
    ledger=json.loads((BASE/'DELIVERED_COMPONENT_LEDGER.json').read_text(encoding='utf-8'))
    register=json.loads((BASE/'FAMILY_AND_EXPOSURE_REGISTER.json').read_text(encoding='utf-8'))
    structural=[]
    for unit in ledger['components']:
        if unit['global_rank'] in (234,238,245):
            structural.append({k:unit[k] for k in ('global_rank','unit_id','stratum','canonical_component_id','family_id','direct_prior_or_reserved_source','prior_or_reserved_family_overlap')})
    assert len(structural)==3 and register['full_500_frame_frozen'] is False
    save('CURRENT_REGISTER_CHECK.json',{'records':structural,'register_sha256':sha((BASE/'FAMILY_AND_EXPOSURE_REGISTER.json').read_bytes()),
        'scope':register['scope'],'full_500_frame_frozen':False,'new_family_grouping_or_ranking_performed':False})
    save('REVIEW_REQUESTS.json',{
        'created_utc':now,'reviewer_previously_supplied':'Xiaoqian Zhang (Joe)',
        'new_human_review_date':None,'new_human_primary_examination':None,
        'requests':[
            {'global_rank':234,'previous_human_decision':'可采纳','new_review_decision':None,
             'review_point':'Read actual-launch issuer paragraph and early-access announcement; confirm scope preservation of first public live-game wording and2022-10-04 answer. Benchmark date MATCH does not decide scope.'},
            {'global_rank':238,'previous_human_decision':'待核实','new_review_decision':None,'assistant_suggestion':'待核实',
             'review_point':'Examine album-levelAppledate/10trackidentity and original-issue rules together with unexplained2024labelnews-list date; no automatic choice of the preferred date.'},
            {'global_rank':245,'previous_human_decision':'待核实','new_review_decision':None,'assistant_suggestion':'待核实',
             'review_point':'Distinguish primary historical appointment fromlatestHeadOfDevelopmentappointment throughT0; do not equateHeadOfFilmAndTV to queried post.'}],
        'formal_closeout_performed':False,'next_batch_processed':False,'formal_PASS_created':False})

    report = '''# CP1 总序234 238 245补充核实与人工复核

本次只处理这三条记录的补充核实。234的首次公开上线事实及benchmark日期比较已补齐，仍需你复核新增措辞与来源；238已确认Apple目录字段和完整专辑身份，但新增厂牌新闻日期疑点尚未解释；245仍缺少原T0时点的最近任命与职衔关系证据。

原审核表保持不变：234为“可采纳”，238和245为“待核实”。以下空白栏用于本次新增材料复核，不表示你已阅读或批准。未执行正式收口、选题、模型调用或下一批记录处理。

原协议v2.5和T0 `2026-10-03T07:18:08.027012Z`继续适用。原审核人登记为Xiaoqian Zhang (Joe)；新增材料的实际复核日期由本人填写，不沿用或补造上一轮阅读时间。

| 本次复核信息 | 本人填写 |
| --- | --- |
| 审核人 |  |
| 实际复核日期 YYYY-MM-DD |  |

## 总序234 Overwatch 2首次公开上线

原题：When was Overwatch 2 released?

请先阅读两份发行商来源：

1. [Activision Blizzard当日上线公告](https://investor.activision.com/news-releases/news-release-details/its-go-time-overwatchr-2-live-now-and-free-play-console-and-pc)：查看2022年10月4日的日期及正文首段，确认游戏当时已经面向公众上线，而非仅宣布未来计划。
2. [Blizzard最初上线公告](https://overwatch.blizzard.com/en-us/news/23814216/)：查看正文前两段，确认首次运营以early access形式开始。另见[后续Steam公告](https://overwatch.blizzard.com/en-us/news/23982127/overwatch-2-coming-to-steam-on-august-10/)，其将Steam描述为新增平台。

建议复核的最终措辞：**On what date was Overwatch 2 first released to the public as a free-to-play live game?**

该范围下的参考答案为 **2022-10-04**，指官方公告记载的首次公开免费运营上线日，发布形态为early access。它不表示结束抢先体验后的发行阶段，也不表示Steam上线日；不从API或公告时间推算其他地区的本地日期。

来源支持这一事件，但原题没有写first。把released解释为首次公开运营上线属于本次明确提出的范围澄清，需要按协议4.1判断是否保留原意。不能用你的既有采纳结论或benchmark反过来证明该解释；若仍认为原题有未解决的阶段歧义，就不能形成正式PASS。

本次在封存来源判断后，才从原始数据第83行抽取本题的id、query、answer，并核对整文件和该行哈希。原benchmark含八种完整的2022年10月4日日期写法，与上述参考答案的日期值相同，登记为 **BENCHMARK_MATCH**。该标签只表示指定范围下的日期等价，不证明原题范围本身合格。

| 本次需要本人复核 | 本人填写 |
| --- | --- |
| 已实际阅读上述一手正文，并确认日期与early access限定 |  |
| “首次公开运营上线”是否是保留原意的澄清 |  |
| 本次复核结论及需修改内容 |  |

如确认，可用说明：**已查阅发行商当日上线公告，确认2022-10-04为首次公开免费运营上线日；保留early access发布形态，并认可拟定措辞保留原题发布关系。**

技术追溯：[来源判断](SOURCE_ASSESSMENT_PRE_BENCHMARK.json)、[benchmark比较](234_BENCHMARK_COMPARISON.json)、[原始答案投影](234_RAW_BENCHMARK_PROJECTION.json)。

## 总序238 Carousel of Time发行日期

原题：What is the release date of Jackie Evancho's album Carousel of Time?

请先阅读以下来源，注意专辑日期与新闻页面日期的区别：

1. [Apple完整专辑目录](https://itunes.apple.com/lookup?id=1632268900&entity=song&country=us)：results中的collection记录，核对collectionId 1632268900、Jackie Evancho、Carousel of Time、trackCount 10及releaseDate。后续song记录是单曲层级，不能代替专辑日期。
2. [Apple Music专辑页](https://music.apple.com/us/album/carousel-of-time/1632268900)：专辑标题下的日期、10首曲目及Melody Place LLC版权行。
3. [Apple原始发行日期规则](https://help.apple.com/itc/musicstyleguide/en.lproj/itcb57e7b635.html)：5.1解释原始发行日期，区分专辑、曲目和版本。这是现行字段规则，不能冒充2022年该专辑提交记录。
4. [Melody Place新闻列表](https://www.melodyplace.com/news/jackie-evancho-lends-velvet-vocals-to-late-dan-seals-track-%22love-is-the-answer%22)：在列表中寻找2024年9月9日及Jackie发行Joni Mitchell完整致敬专辑的相邻消息。该URL当前可读正文是新闻列表，不能仅按URL标题认定为所需详细新闻正文。

**已经核清的部分：**Apple的collection记录确为完整10首专辑，登记日期为 **2022-09-09**，与专辑网页一致。releaseDate位于专辑记录中，不是本次下载时间或网页更新时间。River等曲目另有更早的曲目日期，也说明不能混用单曲与专辑日期。厂牌官网实际可从melodyplace.com访问，之前对另一域名的404不代表厂牌所有官方资料不可访问。

**仍需解释的部分：**厂牌新闻列表给相应描述附了 **2024-09-09**。这并非一个已经确认的“2024首次发行”字段，不能直接与Apple原始发行日期等同；但也没有一手说明可判断它只是发文、重发、迁站日期或误植。本次不擅自把2024改成2022，也不因此把参考答案改成2024。

因此，2022-09-09保留为得到Apple一手分销记录支持的候选日期。**助手建议继续“待核实”**，待日期含义与适用版本解释清楚后再决定能否采纳；本次没有冻结唯一完整参考答案，也没有补看本题benchmark来选择年份。

| 本次需要本人复核 | 本人填写 |
| --- | --- |
| 是否确认Apple记录对应所问完整专辑及专辑层级日期 |  |
| 对厂牌列表日期的判断及能够支持该判断的来源 |  |
| 本次复核结论及需修改内容 |  |

可用待核实说明：**Apple完整专辑记录支持2022-09-09；厂牌新闻列表中2024-09-09的日期含义及对应发行版本尚未解释，继续待核实。**

技术追溯：[字段和版本核对](238_FIELD_AND_VERSION_CHECK.json)、[来源记录](SOURCE_CATALOG_SUPPLEMENT.json)。

## 总序245 Riff Raff Entertainment开发主管

原题：Who is the new head of development at Riff Raff Entertainment?

原有拟定范围：截至T0最近获任命的Head of Development。原T0不随本次补查更新。

请先阅读三份一手来源：

1. [Newen Connect与Riff Raff合作公告PDF](https://groupe-tf1.fr/sites/default/files/communiques/pr_newen_studios_-_newen_connect_partners_with_jude_laws_riff_raff.pdf)：第2页关于Calculus投资后人员任命的段落，明确提到Katie Sinclair获任Head of Development。第1页标题日期只写Tuesday 27th February；本次不据此补造精确任命日期或生效日。
2. [Riff Raff雇主官网](https://riffraffentertainment.com/)：团队部分仍列Katie Sinclair为Head of Development，页面未给明确更新或T0适用日期。
3. [SXSW London 2026官方导师资料](https://www.sxswlondon.com/mentors/katie-sinclair-1858396f)：标题下和简介列为Head of Film and TV，对应2026年6月活动；它是活动方当届简介，不是雇主任命文件。

**新增证据确认了历史任命关系**，但尚不能证明她是截至T0最近获任命的开发主管，也没有说明Head of Development与Head of Film and TV是否继任、更名或兼任。未查到接任者不构成不存在接任者的证明；目前也没有可冻结的T0答案。

**助手建议继续“待核实”。**不能为使用已有资料，把问题改成“2022年获任命的是谁”，或删除new而改问现任。检索还出现了另一家Riff Raff Films的招聘报道；该公司与Jude Law的Riff Raff Entertainment不能按同名合并。

| 本次需要本人复核 | 本人填写 |
| --- | --- |
| 是否确认PDF只能支持历史任命，尚不足以支持T0最近任命关系 |  |
| 是否有雇主任命或接任记录可补足T0和职衔关系 |  |
| 本次复核结论及需修改内容 |  |

可用待核实说明：**一手合作公告支持Katie Sinclair的历史开发主管任命；T0最近任命关系、与Head of Film and TV的职衔关系及后续接任情况尚未闭合。**

## 本次完成范围

完整AppContainer预检及随后门禁已通过，仅适用于筛查边界和合成检查。原协议、T0、已填写审核表和既有来源版本的哈希保持不变。三题在既有登记范围内均未标记重复别名或既往family重叠；500条完整框架尚未冻结，这不构成最终独立family资格结论。

本次不填写你的新增阅读记录，不改变三题原有人工结论，不创建正式PASS或排除状态。你可在本文空白栏记录实际复核意见，或在聊天中按234、238、245分别给出结论和实际复核日期。
'''
    with (OUT/'HUMAN_REVIEW_SUPPLEMENT.md').open('x',encoding='utf-8',newline='\n') as f: f.write(report)
    changes=[]
    for path,accepted in preservation['files'].items():
        current=sha((ROOT/path).read_bytes())
        if current!=accepted: changes.append({'path':path,'expected':accepted,'actual':current})
    assert not changes, changes
    gate=subprocess.run([sys.executable,'-B',str(ROOT/'implementation/cp1_isolation/r001/gate.py')],capture_output=True)
    (OUT/'gate_after.stdout.txt').write_bytes(gate.stdout)
    (OUT/'gate_after.stderr.txt').write_bytes(gate.stderr)
    assert gate.returncode==0
    state=json.loads(gate.stdout.decode('utf-8'))
    assert state['real_dispatch_enabled'] is False and state['screening_boundary_verified'] is True
    boundary=json.loads((ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json').read_text())
    assert boundary['T0_utc']==assessment['T0_utc']
    report_path=OUT/'HUMAN_REVIEW_SUPPLEMENT.md'
    assert report_path.read_text(encoding='utf-8')==report
    import re
    for href in re.findall(r'\]\(([^)]+)\)',report):
        if not href.startswith('https://'): assert (OUT/href).is_file(),href
    save('VALIDATION.json',{
        'passed':True,'created_utc':datetime.now(timezone.utc).isoformat(),
        'only_authorized_global_ranks':[234,238,245], 'new_raw_benchmark_lookup_ranks':[234],
        '234_comparison':'BENCHMARK_MATCH','238_assistant_recommendation':'待核实','245_assistant_recommendation':'待核实',
        'source_assessment_hash_verified_before_benchmark':True,'preserved_existing_file_count':len(preservation['files']),
        'all_existing_batch_files_unchanged':True,'original_human_form_unchanged':True,'new_human_review_fields_unfilled':True,
        'local_report_links_exist':True,'report_sha256':sha(report_path.read_bytes()),
        'gate_after_passed':True,'full_preflight_report':preservation['preflight'],
        'protocol_sha256':boundary['protocol_sha256'],'T0_utc':boundary['T0_utc'],
        'formal_PASS_created':False,'formal_closeout_performed':False,'next_batch_processed':False,
        'selection_or_question_retrieval_performed':False,'model_dispatch_count':0,'real_dispatch_enabled':False})
    manifest={p.relative_to(OUT).as_posix():sha(p.read_bytes()) for p in OUT.rglob('*') if p.is_file()}
    save('ARTIFACT_HASH_MANIFEST.json',{'created_utc':datetime.now(timezone.utc).isoformat(),'files':manifest,'own_hash_field_omitted':True})
    print(json.dumps({'completed':True,'report':str(report_path),'original_files_preserved':len(preservation['files']),
                      'recommendations':{'234':'SCOPED_SOURCE_SUPPORTED_AWAITING_HUMAN_REVIEW','238':'KEEP_PENDING','245':'KEEP_PENDING'},
                      'formal_closeout_performed':False},ensure_ascii=True))


if __name__=='__main__': main()
