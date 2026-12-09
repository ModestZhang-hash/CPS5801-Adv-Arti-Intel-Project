"""Trusted source-screening controller for registered ranks245 and249 only."""
import datetime
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
import requests

BASE=Path(__file__).resolve().parent
SOURCES=BASE/"sources"
SOURCES.mkdir(exist_ok=True)
T0="2026-10-03T07:18:08.027012Z"

class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0
        self.out=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","noscript"):
            self.skip+=1
        if not self.skip and tag in ("p","div","h1","h2","h3","h4","li","section","article","br","table","tr"):
            self.out.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript"):
            self.skip=max(0,self.skip-1)
        if not self.skip and tag in ("p","div","h1","h2","h3","h4","li","section","article","table","tr"):
            self.out.append("\n")
    def handle_data(self,data):
        if not self.skip: self.out.append(data)
    def text(self):
        return "\n".join(" ".join(line.split()) for line in "".join(self.out).splitlines() if line.strip())+"\n"

definitions=[
 dict(key="D_RIFF_HOME",url="https://riffraffentertainment.com/",publisher="Riff Raff Entertainment",title="Riff Raff Entertainment — company and team",publication_date=None,effective_date=None,
      source_role="Employer primary team listing, undated current capture; insufficient historical T0/appointment proof",locator="Team section: Katie Sinclair / Head of Development"),
 dict(key="D_NFTS_2023",url="https://nfts.co.uk/article/inside-pictures-celebrates-20-years-and-announces-participants-2023-cornerstone-films",publisher="National Film and Television School",title="Inside Pictures Celebrates 20 Years And Announces Participants For 2023",publication_date="2023-05-10",effective_date="2023 programme participant registration",
      source_role="Training-programme organizer primary participant register, not employer appointment instrument",locator="Introducing Inside Pictures 2023 Participants, row9 Katie Sinclair"),
 dict(key="D_SXSW_2026",url="https://www.sxswlondon.com/mentors/katie-sinclair-1858396f",publisher="SXSW London",title="Katie Sinclair | SXSW London 2026 Mentors",publication_date=None,effective_date="2026-06-02 mentor sessions",
      source_role="Event organizer primary speaker biography, not employer appointment instrument",locator="Katie Sinclair heading, job title and biography; session datesJune2,2026"),
 dict(key="D_APPLE_VISION_2025_US",url="https://www.apple.com/newsroom/2025/10/apple-vision-pro-upgraded-with-the-m5-chip-and-dual-knit-band/",publisher="Apple",title="Apple Vision Pro upgraded with the powerful M5 chip and comfortable Dual Knit Band",publication_date="2025-10-15",effective_date="2025-10-15 announcement; 2025-10-22 retail release",
      source_role="Manufacturer primary price announcement, USmarket/model/configurations; demonstrates scope dimensions, not proven price continuity toT0",locator="Pricing and Availability, firstbullet (U.S. starting price and256GB/512GB/1TB)"),
 dict(key="D_APPLE_VISION_2025_CN",url="https://www.apple.com.cn/newsroom/2025/10/apple-vision-pro-upgraded-with-the-powerful-m5-chip-and-comfortable-dual-knit-band/",publisher="Apple 中国大陆",title="Apple Vision Pro 迎来升级，搭载性能强劲的 M5 芯片，配备舒适的双圈编织头带",publication_date="2025-10-15",effective_date="2025-10-15 announcement; 2025-10-22 retail release",
      source_role="Manufacturer primary mainlandChina price announcement; independent market scope demonstration",locator="价格与上市时间，第一项（RMB29999起，256GB/512GB/1TB）"),
]
metadata=[]
for definition in definitions:
    stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
    response=requests.get(definition["url"],timeout=35,headers={"User-Agent":"Mozilla/5.0"})
    response.raise_for_status()
    body=response.content
    html_file=SOURCES/(definition["key"]+".html")
    text_file=SOURCES/(definition["key"]+".txt")
    html_file.write_bytes(body)
    parser=TextParser()
    parser.feed(body.decode("utf-8",errors="replace"))
    text=parser.text()
    text_file.write_text(text,encoding="utf-8")
    row={**definition,"accessed_utc":stamp,"final_url":response.url,"http_status":response.status_code,
         "content_type":response.headers.get("Content-Type"),"last_modified_http":response.headers.get("Last-Modified"),
         "html_snapshot":str(html_file),"html_sha256":hashlib.sha256(body).hexdigest(),
         "text_snapshot":str(text_file),"text_sha256":hashlib.sha256(text_file.read_bytes()).hexdigest(),
         "full_response_preserved":True,"full_text_extraction_preserved":True,
         "extraction":"Standard HTMLParser text with script/style/noscript ignored, preserving all other supplied body text; no truncation."}
    metadata.append(row)
    print(json.dumps({"key":definition["key"],"http":response.status_code,"bytes":len(body),"text_chars":len(text)},ensure_ascii=False),flush=True)
(BASE/"D_SOURCE_METADATA.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

verified=datetime.datetime.now(datetime.timezone.utc).isoformat()
units=[
 dict(unit_id="rgb:en_refine:113#c001",global_rank=245,batch_rank=45,assistant_disposition="SOURCE_UNRESOLVED",independent_answer=None,
      scope="Most recently appointed Head of Development at Riff Raff Entertainment asof"+T0,
      proposed_wording="As of "+T0+", who was Riff Raff Entertainment's most recently appointed Head of Development?",stratum="U",
      source_metadata=metadata[:3],examined_locator=[m["locator"] for m in metadata[:3]],
      reason="未取得能证明T0时点‘最近获任命开发主管’完整任职/接任链的一手记录。雇主官网未注明更新时间，仍列KatieSinclair为HeadOfDevelopment；NFTS2023同期名单只能证明当时职衔；SXSW2026官方导师资料则列HeadOfFilmAndTV。不能从旧职衔、同名人物或官网当前页面推定T0最近任命关系，亦不能直接删除new改问现任人。",
      primary_reason="NO_AUTHORITATIVE_TRUTH",additional_scope_reason="Temporal applicability and appointment-versus-current-role unresolved",
      reference_observations=["NFTS2023-05-10 participantrow listsKatieSinclair asHeadOfDevelopment atRiffRaffEntertainment.","SXSWLondonJune2026 officialbio listsKatieSinclair asHeadOfFilmAndTV.","Employer current undated team page still listsHeadOfDevelopment, without appointment date orT0effective claim."],
      discovery_not_used_as_primary=[{"url":"https://nz.news.yahoo.com/katie-sinclair-promoted-head-film-134129446.html","date":"2025-11-12","limitation":"Syndicated trade reporting discovery says promotion; not employer instrument and not used to approveT0answer."}],
      benchmark_read=False,verified_utc=verified,human_primary_examination=False,formal_status="PENDING_SCREEN",formal_closeout_executed=False),
 dict(unit_id="rgb:en_refine:294#c001",global_rank=249,batch_rank=49,assistant_disposition="AMBIGUOUS_SCOPE",independent_answer=None,
      scope="AppleVisionProprice asof"+T0+", original lacks country/currency/generation/storage/base-versus-configured-price",
      proposed_wording=None,stratum="U",source_metadata=metadata[3:],examined_locator=[m["locator"] for m in metadata[3:]],
      reason="原题未指定销售市场、币种、代际/配置及起售价还是实际配置价格。Apple同期一手发布明确区分美国和中国大陆市场，并提供三种存储配置；它们只说明2025发布价格，不能替代T0时点价格证据。把问题自动定为美国基础配置或2025M5型号会选择一个未获原题指定的事实范围，因此不给单一参考答案。",
      primary_reason="AMBIGUOUS_SCOPE",additional_scope_reason="2025announcement price continuity toT0also unproven",
      reference_observations=["Apple2025-10-15 USpressrelease givesstartingpriceUS$3499 and256GB/512GB/1TBstorage.","Apple2025-10-15 mainlandChina release givesstartingpriceRMB29999 andsame storagecapacity options.","These are dated announcement observations only, not an asof2026-10-03 current-price answer."],
      benchmark_read=False,verified_utc=verified,human_primary_examination=False,formal_status="PENDING_SCREEN",formal_closeout_executed=False),
]
(BASE/"AGENT_D_INDEPENDENT.json").write_text(json.dumps(units,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("AGENT_D_INDEPENDENT.json saved;2units;benchmark_read=false;noPASS;noformalcloseout",flush=True)
