import sys
from pathlib import Path
from pypdf import PdfReader
p=Path(sys.argv[1]);r=PdfReader(p)
p.with_suffix('.txt').write_text('\n\n'.join(f'=== PDF page {i+1} ===\n'+(page.extract_text() or '') for i,page in enumerate(r.pages)),encoding='utf-8')
print(len(r.pages))
