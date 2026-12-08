"""Acquire only234/238/245 public sources into the new trusted follow-up version."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next50_20261014_r001/review_followups/targeted_234_238_245_20261015_r001'
SOURCES = [
 ('238_ITUNES', 'https://itunes.apple.com/lookup?id=1632268900&entity=song&country=us', 'Apple iTunes', 'Collection identity, releaseDate, copyright and full10track album; song dates remain separate.'),
 ('238_APPLEMUSIC', 'https://music.apple.com/us/album/carousel-of-time/1632268900', 'Apple Music', 'Album heading and date/copyright row; reject any redirect to unrelated homepage.'),
 ('238_APPLE_DATE_GUIDE', 'https://help.apple.com/itc/musicstyleguide/en.lproj/itcb57e7b635.html', 'Apple Music Provider Support', '5.1 original issue dates and version rules; interpret current metadata semantics without claiming2022 policy snapshot.'),
 ('238_LABEL_NEWS', 'https://www.melodyplace.com/news/jackie-evancho-lends-velvet-vocals-to-late-dan-seals-track-%22love-is-the-answer%22', 'Melody Place LLC', 'NEWS AT MELODY PLACE listing; September9,2024 beside Jackie Evancho JoniMitchell tribute description; date type unresolved.'),
 ('238_LABEL_ARTIST', 'https://www.melodyplace.com/jackie-evancho', 'Melody Place LLC', 'Official roster artist identity; does not establish album release date.'),
 ('245_NEWEN_PARTNER', 'https://groupe-tf1.fr/sites/default/files/communiques/pr_newen_studios_-_newen_connect_partners_with_jude_laws_riff_raff.pdf', 'TF1 / Newen Connect', 'Page2 appointment paragraph; page1 Tuesday27February, body mentions2023 productions, no explicit publication year in heading.'),
 ('245_EMPLOYER', 'https://riffraffentertainment.com/', 'Riff Raff Entertainment', 'Undated team listing; surrounding project prose appears old and does not certifyT0 tenure.'),
 ('245_SXSW', 'https://www.sxswlondon.com/mentors/katie-sinclair-1858396f', 'SXSW London', '2026 mentor title and biography; eventJune1-6, sessionsJune2; not employer appointment instrument.'),
 ('234_ACTUAL_LAUNCH', 'https://investor.activision.com/news-releases/news-release-details/its-go-time-overwatchr-2-live-now-and-free-play-console-and-pc', 'Activision Blizzard', 'Dated2022-10-04 issuer confirmation of actual global launch; web-tool read retained if directHTTP fails.'),
 ('234_EARLY_ACCESS', 'https://overwatch.blizzard.com/en-us/news/23814216/', 'Blizzard Entertainment', 'Initial public release described as beginning inearlyaccess.'),
 ('234_STEAM', 'https://overwatch.blizzard.com/en-us/news/23982127/overwatch-2-coming-to-steam-on-august-10/', 'Blizzard Entertainment', 'Steam as an additional platform, distinct from first public release.')]


class Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.bits=[]; self.hidden=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript'): self.hidden+=1
        if tag in ('p','div','li','br','tr','h1','h2','h3','h4','h5','h6','section'): self.bits.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript'): self.hidden=max(0,self.hidden-1)
    def handle_data(self, data):
        if not self.hidden: self.bits.append(data)


def digest(data): return hashlib.sha256(data).hexdigest()


def fetch(spec):
    key,url,publisher,locator=spec
    folder=OUT/'sources'; folder.mkdir(exist_ok=True)
    meta_path=folder/(key+'.access.json')
    if meta_path.exists(): return json.loads(meta_path.read_text(encoding='utf-8'))
    meta={'key':key,'requested_url':url,'publisher':publisher,'locator':locator,
          'access_utc':datetime.now(timezone.utc).isoformat(), 'human_examination':False,
          'limitation':'Current public-source research copy; not aT0 snapshot or proof of human examination. HTTP200 alone does not establish correct content.'}
    try:
        r=requests.get(url,headers={'User-Agent':'Mozilla/5.0','Accept-Language':'en-US,en;q=0.9'},timeout=25)
        content_type=r.headers.get('Content-Type','')
        suffix='.pdf' if r.content.startswith(b'%PDF') else '.json' if key=='238_ITUNES' and r.ok else '.html' if 'html' in content_type else '.bin'
        raw=folder/(key+suffix)
        with raw.open('xb') as f: f.write(r.content)
        meta.update(http_status=r.status_code,final_url=r.url,content_type=content_type,
                    http_last_modified=r.headers.get('Last-Modified'),response_path=raw.relative_to(ROOT).as_posix(),
                    response_sha256=digest(r.content),response_bytes=len(r.content),transport_ok=r.ok)
        if r.ok and 'html' in content_type:
            parser=Text();parser.feed(r.content.decode('utf-8',errors='replace'))
            body='\n'.join(s.strip() for s in ''.join(parser.bits).splitlines() if s.strip())
            text_path=folder/(key+'.txt')
            text_path.write_text(body,encoding='utf-8')
            meta.update(text_path=text_path.relative_to(ROOT).as_posix(),text_sha256=digest(text_path.read_bytes()))
    except Exception as error:
        meta.update(error_type=type(error).__name__,error=str(error))
    with meta_path.open('x',encoding='utf-8') as f: json.dump(meta,f,ensure_ascii=False,indent=2);f.write('\n')
    return meta


if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(fetch,SOURCES))
    index=OUT/'SOURCE_ACCESS_INDEX.json'
    assert not index.exists()
    index.write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for r in records:
        print(json.dumps({k:r.get(k) for k in ('key','http_status','final_url','error_type')},ensure_ascii=True))
