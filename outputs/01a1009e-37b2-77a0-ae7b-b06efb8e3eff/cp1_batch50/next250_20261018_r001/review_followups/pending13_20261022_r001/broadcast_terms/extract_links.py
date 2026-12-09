from pathlib import Path
from html.parser import HTMLParser
class Links(HTMLParser):
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k=='href' and v and 'grand-crew' in v: print(v)
Links().feed(Path('sources/NBC_INSIDER.response').read_text(encoding='utf-8'))

