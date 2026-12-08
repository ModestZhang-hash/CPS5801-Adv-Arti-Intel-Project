"""Read public primary sources into this authorized trusted follow-up revision only."""
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001/followup_20261014_r001'

class Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.bits = []; self.hidden = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'): self.hidden += 1
        if tag in ('p', 'div', 'li', 'br', 'tr', 'h1', 'h2', 'h3', 'section'): self.bits.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script', 'style'): self.hidden = max(0, self.hidden - 1)
    def handle_data(self, value):
        if not self.hidden: self.bits.append(value)

def fetch(row):
    directory = OUT / 'http'; directory.mkdir(exist_ok=True)
    target = directory / (row['key'] + '.access.json')
    if target.exists(): return json.loads(target.read_text(encoding='utf-8'))
    meta = {**row, 'access_utc': datetime.now(timezone.utc).isoformat(), 'human_access': False,
            'snapshot_limitation': 'Public research text extraction, not a T0 snapshot, pixel capture, copying-permission grant or human examination.'}
    try:
        request = Request(row['url'], headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) source-verification'})
        with urlopen(request, timeout=25) as response:
            body = response.read(); meta.update(http_status=response.status, final_url=response.url,
                                              content_type=response.headers.get('Content-Type'), response_sha256=hashlib.sha256(body).hexdigest(), bytes=len(body))
        if body.startswith(b'%PDF'):
            meta['snapshot_limitation'] = 'PDF response hashed but not copied by this collector; use a separately permitted existing issuer snapshot or web PDF view.'
        else:
            parser = Text(); parser.feed(body.decode('utf-8', errors='replace'))
            text = '\n'.join(s.strip() for s in ''.join(parser.bits).splitlines() if s.strip())
            f = directory / (row['key'] + '.txt'); f.write_text(text, encoding='utf-8')
            meta.update(extracted_text_path=str(f.relative_to(ROOT)), extracted_text_sha256=hashlib.sha256(f.read_bytes()).hexdigest(), extracted_chars=len(text))
    except Exception as exc:
        meta.update(error_type=type(exc).__name__, error=str(exc))
    with target.open('x', encoding='utf-8') as stream: json.dump(meta, stream, ensure_ascii=False, indent=2)
    return meta

if __name__ == '__main__':
    rows = json.loads((OUT / sys.argv[1]).read_text(encoding='utf-8'))
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(fetch, rows):
            print(json.dumps({k: result.get(k) for k in ('key', 'http_status', 'extracted_chars', 'error')}, ensure_ascii=False), flush=True)
