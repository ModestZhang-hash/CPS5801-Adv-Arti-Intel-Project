"""Read official video-page descriptions; do not download video or audio."""
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from fetch_sources import OUT

for key, video_id in [('WB_BLACKADAM_TRAILER', 'X0tOpBuYasI'), ('NETFLIX_CROWN4_TRAILER', 'OiXEpminPms')]:
    url = 'https://www.youtube.com/watch?v=' + video_id
    record = {'key': key, 'url': url, 'access_utc': datetime.now(timezone.utc).isoformat(), 'human_access': False}
    try:
        with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=25) as response:
            body = response.read(); record.update(http_status=response.status, final_url=response.url, response_sha256=hashlib.sha256(body).hexdigest())
        text = body.decode('utf-8')
        match = re.search(r'ytInitialPlayerResponse\s*=\s*', text)
        if not match: raise ValueError('No directly readable player metadata in response')
        player, _ = json.JSONDecoder().raw_decode(text[match.end():])
        details = player.get('videoDetails') or {}
        assert details.get('videoId') == video_id
        record.update(video_title=details.get('title'), channel_author=details.get('author'), channel_id=details.get('channelId'),
                      description=details.get('shortDescription'), microformat=player.get('microformat'),
                      snapshot_limitation='Direct public video-page metadata, not downloaded media, original page bytes, a T0 snapshot or human examination.')
    except Exception as exc:
        record.update(error_type=type(exc).__name__, error=str(exc))
    target = OUT / 'http' / (key + '.metadata.json')
    with target.open('x', encoding='utf-8') as stream: json.dump(record, stream, ensure_ascii=False, indent=2)
    print(json.dumps(record, ensure_ascii=False))
