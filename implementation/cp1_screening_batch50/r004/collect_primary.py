"""Archive only public primary records for the already reviewed pending units.

No raw benchmark, retrieval corpus, experimental capsule or model call is read.
HTTP error bodies are retained as failed-access evidence, never as truth.
"""
import argparse
import hashlib
import http.client
import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/assistant_pending_followup_20261004_r001/http'
SOURCES = {
    'meta_proxy': 'https://www.sec.gov/Archives/edgar/data/1326801/000132680122000043/meta2022definitiveproxysta.htm',
    'meta_10k': 'https://www.sec.gov/Archives/edgar/data/1326801/000132680122000018/fb-20211231.htm',
    'diggins_medals_pdf': 'https://assets.contentstack.io/v3/assets/blt9e58afd92a18a0fc/blt409d95c0484d8886/681cf9dec4a37763c01ab0d0/Beijing_2022_Olympic_Order_of_Ikkos_Honor_Roll_of_Coaches_-_For_Web.pdf',
    'usopc_ikkos': 'https://www.usopc.org/programs/order-of-ikkos',
    'voice_official_teaser': 'https://www.youtube.com/watch?v=9MXCitVd1TY',
    'voice_nbc': 'https://www.nbc.com/nbc-insider/the-voice-season-22-coaches-revealed',
    'blacklist_nbc': 'https://www.nbc.com/the-blacklist/episodes/season-10',
    'youtube_country': 'https://support.google.com/youtubekids/answer/6307365?hl=en',
    'netflix_ads_us': 'https://about.netflix.com/en/news/announcing-basic-with-ads-us',
    'netflix_ads_de': 'https://about.netflix.com/de/news/announcing-basic-with-ads-de',
    'amazon_global': 'https://www.aboutamazon.com/news/retail/amazon-prime-day-2023-date',
    'amazon_india': 'https://www.aboutamazon.in/news/amazon-prime/how-indian-small-businesses-and-d2c-brands-are-winning-big-at-prime-day-globally',
    'scream_france': 'https://www.paramountpictures.fr/film/scream-6/',
    'scream_stream': 'https://www.paramountpressexpress.com/paramount-plus/shows/scream-vi/releases/?view=106414-ghostface-returns-in-the-terrifying-thrill-ride-scream-vi-available-to-stream-on-paramount-and-own-on-digital-april-25',
    'criminal_minds_2026': 'https://www.paramountplus.com/sneak-peak/criminal-minds-evolution-season-19-everything-you-need-to-know/',
    'criminal_minds_2027': 'https://www.paramountplus.com/sneak-peak/criminal-minds-evolution-renewed-for-season-20/',
    'apple_2026': 'https://www.apple.com/sg/newsroom/2026/06/apple-intelligence-brings-powerful-ai-capabilities-into-everyday-experiences/',
    'apple_product': 'https://www.apple.com/apple-vision-pro/',
    'tcw_people': 'https://www.tcw.com/en/Our-Firm/Our-People',
    'pinterest_appointment': 'https://investor.pinterestinc.com/news-and-events/press-releases/press-releases-details/2022/Pinterest-Appoints-Bill-Ready-as-CEO-Co-Founder-and-CEO-Ben-Silbermann-Transitions-to-Executive-Chairman/default.aspx',
    'rebel_announce': 'https://about.netflix.com/en/news/zack-snyder-attends-ccxp-for-the-first-time-filmmaker-to-premiere-his-new',
    'rebel_update': 'https://www.netflix.com/tudum/articles/rebel-moon-zack-snyder-geeked-week-interview?inapp=true',
}
SUPPLEMENT = {
    'voice_nbc_correct': 'https://www.nbc.com/nbc-insider/the-voice-season-22-coaches-revealed-see-the-lineup',
    'voice_nbc_performance': 'https://www.nbc.com/nbc-insider/watch-the-voice-coaches-perform-havana-by-camila-cabello',
    'diggins_us_team': 'https://www.usskiandsnowboard.org/news/cochran-siegle-diggins-named-athletes-year',
    'usopc_coaches': 'https://www.usopc.org/coaches-awards',
    'pinterest_profile': 'https://investor.pinterestinc.com/governance/executive-profiles/person-details/default.aspx?ItemId=33f12fa9-7371-4d91-8966-5bb983330dfe',
    'rebel_update_retry': 'https://www.netflix.com/tudum/articles/rebel-moon-zack-snyder-geeked-week-interview?inapp=true',
    'tcw_discovery': 'https://www.whnstv.marketminute.com/article/bizwire-2022-9-6-tcw-appoints-kathryn-koch-as-president-and-chief-executive-officer',
}
FINAL_SOURCES = {
    'tcw_current_people': 'https://www.tcw.com/about/people',
    'tcw_current_newsroom': 'https://www.tcw.com/about/newsroom',
    'tcw_2023_fund_proxy': 'https://www.sec.gov/Archives/edgar/data/809559/000119312523202818/d492767ddef14a.htm',
    'blacklist_nbc_retrospective': 'https://www.nbc.com/nbc-insider/james-spader-the-blacklist-finale-ending-reaction',
    'blacklist_global_schedule': 'https://assets.corusent.com/wp-content/uploads/2022/12/Global-Winter-2023-Lineup-Release_FINAL-1.pdf',
    'twitter_resignation_primary': 'https://twitter.com/lindayaX/status/1942957094811951197',
    'rebel_final_schedule': 'https://www.netflix.com/tudum/articles/rebel-moon-teaser-trailer-easter-eggs?inapp=true',
}
LAST_SOURCES = {
    'tcw_koch_bio': 'https://www.tcw.com/about/people/katie-koch',
    'blacklist_nbc_season10': 'https://www.nbc.com/nbc-insider/the-blacklist-season-10-everything-to-know',
    'blacklist_nbc_final_season': 'https://www.nbc.com/nbc-insider/is-the-blacklist-season-10-final-season',
    'rebel_updated_schedule': 'https://www.netflix.com/tudum/articles/rebel-moon-zack-snyder-geeked-week-interview?inapp=true',
}


def fetch(item):
    key, url = item
    record = {'source_key': key, 'requested_url': url,
              'access_utc': datetime.now(timezone.utc).isoformat()}
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 CP1ResearchSourceVerification/1.0'})
        try:
            response = urllib.request.urlopen(request, timeout=25)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            try:
                data = response.read(8 * 1024 * 1024 + 1)
                record['response_complete'] = True
            except http.client.IncompleteRead as error:
                data = error.partial
                record.update(response_complete=False, transport_warning=str(error))
            if len(data) > 8 * 1024 * 1024:
                raise ValueError('Source exceeds archival size limit')
            record.update(http_status=response.code, final_url=response.url,
                          content_type=response.headers.get('Content-Type'),
                          response_date=response.headers.get('Date'),
                          last_modified=response.headers.get('Last-Modified'))
        suffix = '.pdf' if data.startswith(b'%PDF') else '.html'
        path = OUT / (key + suffix)
        path.write_bytes(data)
        record.update(snapshot_path=path.relative_to(OUT.parent).as_posix(),
                      snapshot_sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                      permission_basis='Public source, local research archival copy; no republication license asserted.')
        if suffix == '.html':
            # Readable text is supplementary; the original response bytes remain authoritative.
            text = data.decode('utf-8', errors='replace')
            text = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', '', text, flags=re.S | re.I)
            text = unescape(re.sub(r'<[^>]+>', ' ', text))
            text = re.sub(r'\s+', ' ', text).strip()
            plain = OUT / (key + '.txt')
            plain.write_text(text + '\n', encoding='utf-8')
            record['readable_text_path'] = plain.relative_to(OUT.parent).as_posix()
        record['truth_examined'] = False
    except Exception as error:
        record.update(error_type=type(error).__name__, error=str(error), truth_examined=False)
    (OUT / (key + '.access.json')).write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return record


def main():
    global OUT
    parser = argparse.ArgumentParser()
    parser.add_argument('--attempt', default='http', choices=('http', 'http_retry', 'http_supplement', 'http_final', 'http_last'))
    args = parser.parse_args()
    OUT = OUT.parent / args.attempt
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / 'ACCESS_MANIFEST.json').exists():
        raise SystemExit('Existing manifest preserved; use a new revision for new attempts.')
    records = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        sources = LAST_SOURCES if args.attempt == 'http_last' else FINAL_SOURCES if args.attempt == 'http_final' else SUPPLEMENT if args.attempt == 'http_supplement' else SOURCES
        for future in as_completed([pool.submit(fetch, item) for item in sources.items()]):
            record = future.result()
            records.append(record)
            print(json.dumps({k: record[k] for k in ('source_key', 'http_status', 'bytes', 'error_type') if k in record}), flush=True)
    records.sort(key=lambda x: x['source_key'])
    (OUT / 'ACCESS_MANIFEST.json').write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
