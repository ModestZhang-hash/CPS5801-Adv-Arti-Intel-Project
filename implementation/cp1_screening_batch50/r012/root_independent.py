import json
import re
import requests
from source_support import ROOT,OUT,now,sha,save_agent

def src(key,locator,publication=None):
    path=OUT/"sources"/(key+".access.json")
    data=json.loads(path.read_text(encoding="utf-8"))
    data.update(access_metadata=path.relative_to(ROOT).as_posix(),access_metadata_sha256=sha(path),
        examined_locator=locator,publication_date=publication)
    return data

def web_source(key,url,title,publisher,publication,locator,excerpt,tool_references):
    folder=OUT/"web_evidence";folder.mkdir(exist_ok=True)
    path=folder/(key+".json")
    assert not path.exists()
    trace={"captured_utc":now(),"url":url,"title":title,"publisher":publisher,
        "tool_open_and_find_references":tool_references,"actual_primary_body_read":True,
        "examined_locator":locator,"short_actual_passage":excerpt,
        "limitation":"Saved record of actual web-tool primary-body reading; not publisher HTML bytes, a pixel snapshot or human examination."}
    path.write_text(json.dumps(trace,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    base=src(key,locator,publication)
    base.update(title=title,publisher=publisher,url=url,body_examined_through_web_despite_http_failure=True,
        web_trace=path.relative_to(ROOT).as_posix(),web_trace_sha256=sha(path),
        snapshot_limitation=trace["limitation"])
    return base

def main():
    rows=json.loads((OUT/"COMPONENTS_PRELOOKUP.json").read_text(encoding="utf-8"))["components"]
    registry={c["unit_id"]:c for c in rows}
    structural=json.loads((OUT/"STRUCTURE_AUDIT_AGENT.json").read_text(encoding="utf-8"))
    audit={c["unit_id"]:c for c in structural["units"]}
    goog1=web_source("C_GOOG2021",
        "https://www.sec.gov/Archives/edgar/data/1652044/000130817921000256/lgoog2021_def14a.htm",
        "Alphabet2021 Proxy Statement","Alphabet through SEC","2021-04-23",
        "SundarPichai director biography, page18; parsed body line594.",
        "Chief Executive Officer of Alphabet since December 2019 and Google since October 2015",
        ["turn13view0","turn16view0"])
    goog2=web_source("C_GOOG2022",
        "https://www.sec.gov/Archives/edgar/data/1652044/000130817922000262/lgoog2022_def14a.htm",
        "Alphabet2022 Proxy Statement","Alphabet through SEC","2022-04-22",
        "SundarPichai director biography, page22; parsed body lines690-694.",
        "Chief Executive Officer of Alphabet since December 2019 and of Google since October 2015",
        ["turn22view0","turn30view2"])
    blsa=web_source("C_BLSAUG","https://www.bls.gov/news.release/archives/empsit_09022022.htm",
        "The Employment Situation August2022","U.S. Bureau of Labor Statistics","2022-09-02",
        "Headline and household survey paragraph; TableA-1 distinguishes seasonal adjustment; body196-209.",
        "rose to 3.7 percent",["turn30view0","turn41view0"])
    blss=web_source("C_BLSSEP","https://www.bls.gov/news.release/archives/empsit_10072022.htm",
        "The Employment Situation September2022","U.S. Bureau of Labor Statistics","2022-10-07",
        "Headline and household survey paragraph; TableA-1; body196-222.",
        "rate edged down to 3.5 percent",["turn30view1","turn41view1"])
    article="https://about.fb.com/news/2022/08/blenderbot-ai-chatbot-improves-through-conversation/"
    response=requests.get(article,timeout=35)
    assert response.ok
    dates={key:re.findall(r'"'+key+r'"\s*:\s*"([^"]+)"',response.text) for key in ["datePublished","dateModified"]}
    dates["article_published_time"]=re.findall(r'property=["\']article:published_time["\'][^>]*content=["\']([^"\']+)',response.text)
    datepath=OUT/"sources/C_BLENDER_DATE_METADATA.json"
    datepath.write_text(json.dumps({"url":article,"access_utc":now(),
        "actual_response_sha256":__import__("hashlib").sha256(response.content).hexdigest(),
        "publication_metadata":dates,"limitation":"Extracted publisher metadata, not whole originalHTML."},
        ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    blender=src("C_BLENDER","Article release paragraphs; datePublished machine metadata separately retained.","2022-08-05")
    blender["date_metadata_path"]=datepath.relative_to(ROOT).as_posix()
    blender["date_metadata_sha256"]=sha(datepath)
    if not any("2022-08-05" in v for values in dates.values() for v in values):
        blender["publication_date_source_limit"]="Displayed date pair is ambiguous; arXivv1 contemporaneous primary report supplies August5 cross-check."
    paper=src("C_BLENDERPAPER","Abstract release/deployment statement and v1 submission history2022-08-05 14:20:46UTC.","2022-08-05")
    supertech=src("C_SUPERTECH","Issuer pressrelease dated2022-05-10, acquisition paragraph1 and Super.tech team paragraph.","2022-05-10")
    rebrand=src("C_REBRAND","Issuer name/brand-change announcement dated2022-11-30; parentbrand paragraph.","2022-11-30")
    wim=src("C_WIMDRAW","Page1 heading Winner:A.Barty and first-round entrant1 full nameAshleighBarty; same page shows final.")
    wta=src("C_WIMBLEDON","Completed final report opening and stated score,2021-07-10.","2021-07-10")
    aclhome=src("C_ACLHOME","Heading and full-event dates; schedule distinguishes tutorialsJuly9, mainconferenceJuly10-12, workshopsJuly13-14.")
    aclprog=src("C_ACLPROGRAM","Complete organizer schedule, SundayJuly9 throughFridayJuly14.")
    aclvenue=src("C_ACLVENUE","Organizer venue page:WestinHarbourCastle,Toronto.")
    records=[]
    def add(uid,disp,answer,scope,reason,sources,wording=None,stratum=None,conditional=None):
        c=registry[uid]
        records.append({"unit_id":uid,"global_rank":c["global_rank"],"batch_rank":c["batch_rank"],
            "assistant_disposition":disp,"independent_answer":answer,"scope":scope,
            "proposed_wording":wording or c["proposed_wording"],"stratum":stratum or c["stratum"],
            "source_metadata":sources,"examined_locator":"；".join(s["examined_locator"] for s in sources),
            "reason":reason,"conditional_source_values_not_final_truth":conditional,
            "benchmark_read":False,"verified_utc":now()})
    add("rgb:en_fact:94#c001","FACT_VERIFIED","Sundar Pichai",
        "Google LLC CEO covering calendar2021; distinguish Google fromAlphabet. Both2021 and2022 issuer biographies state continuous tenure sinceOctober2015.",
        "2021在年内的发行方履历与2022持续任职履历共同覆盖2021；保留原历史年份，不以T0或当前状态替代。",
        [goog1,goog2],"Who was the CEO of Google throughout 2021?","U")
    for k,month,source,value in [(1,"August",blsa,"3.7%"),(2,"September",blss,"3.5%")]:
        add(f"rgb:en_int:33#c{k:03d}","AMBIGUOUS_SCOPE",None,
            f"U.S.{month}2022 unemployment rate; original does not specify adjustment or publication vintage.",
            "原始来源分别提供最初发布的官方季调U-3值；表A-1还列未季调值。原题未指明季调/未季调与首次发布/修订数据版本，不能默默把某次发布定义作为唯一题意。当前保留范围不明的建议，不以benchmark选择口径。",
            [source],f"What was the U.S. unemployment rate in {month} 2022?","U",
            {"first_published_seasonally_adjusted_U3":value,"not_a_final_reference_answer":True})
    add("rgb:en_refine:207#c001","PRIOR_FAMILY_OVERLAP",None,"2022FIFAWorldCupgroupdraw",
        "与已执行的法国/德国分组事实同属2022世界杯分组抽签family；球队不同不形成新的独立family。",[])
    add("rgb:en_refine:104#c001","FACT_VERIFIED","ColdQuanta",
        "Direct acquisition of Super.tech announced completed byColdQuanta on2022-05-10; buyer name at the transaction. LaterInfleqtion rebranding is not a different originalbuyer.",
        "发行方通过PRNewswire分发的原始收购公告明确买方及被收购对象；同年更名公告区分原交易名称与后来的品牌。recent仅保留原收购关系，未改问当前母公司。",
        [supertech,rebrand],"Which company acquired Super.tech?","H")
    add("rgb:en_fact:6#c001","FACT_VERIFIED","Ashleigh Barty",
        "Completed2021Wimbledonladies'singles title; complete named2021edition.",
        "主办方赛签PDF第1页冠军栏A.Barty与参赛者全名对应；WTA实际决赛赛报交叉确认。",
        [wim,wta],"Who won the women's singles title at Wimbledon in 2021?","H")
    add("rgb:en_int:39#c001","FACT_VERIFIED","2023-07-09 to 2023-07-14",
        "Whole61stAnnualMeetingACL2023 including tutorials, mainconference andworkshops; mainconference aloneJuly10-12 is distinguished.",
        "主办方首页完整活动窗口与完整日程一致；明示主体会议仅7月10-12日，不把首日或主体会议日期当全活动窗口。",
        [aclhome,aclprog],"When did the full ACL 2023 annual meeting take place?","H")
    add("rgb:en_int:39#c002","FACT_VERIFIED","Toronto, Canada",
        "Whole61stAnnualMeetingACL2023 location; in-personvenueWestinHarbourCastle,Toronto; hybridparticipation preserved.",
        "主办方首页地点与场地页一致，不借其他年份的ACL举办地补题意。",
        [aclhome,aclvenue],"Where did ACL 2023 take place?","H")
    add("rgb:en_refine:13#c001","PRIOR_FAMILY_OVERLAP",None,"SuperBowl2022 episode",
        "广告价格与2022SuperBowl同属事件family；既有en_int66父记录将该family连接到已执行PeachBowl2022，按整个连接family排除。",[])
    add("rgb:en_refine:91#c001","FACT_VERIFIED","2022-08-05",
        "Meta's initial publicBlenderBot3 researchproject/demo/model-code release, not later3xupdate or paperrevision.",
        "发行方当日释放项目、演示及模型的正文与研究者arXiv首次提交日交叉确认；保留页面同时显示8月4日/5日的元数据限制，不以下载日代替发行日。",
        [blender,paper],"When was BlenderBot 3 initially publicly released?","H")
    save_agent("ROOT_INDEPENDENT.json",records,
        ["All source propositions and scope decisions fixed before raw benchmark comparison.",
         "No humanPASS claimed; humanreview remains blank; no finalclosure authorized."])
    print(json.dumps({"records":len(records),"publication_metadata":dates},ensure_ascii=False))
if __name__=="__main__":main()
