from session import *
from pypdf import PdfReader
for p in (OUT/'sources').glob('*.pdf'):
    r=PdfReader(p); dest=p.with_suffix('.extracted.txt')
    if not dest.exists():
        with dest.open('x',encoding='utf8') as f:
            for i,page in enumerate(r.pages):f.write(f'\n=== PDF PAGE {i+1} ===\n'+(page.extract_text() or '')+'\n')
    print(p.name,len(r.pages),str(dest))
    for i,page in enumerate(r.pages):
        txt=page.extract_text() or ''
        for term in ['14 Plus','co-founder','11 18','MotorCity','Motorcity']:
            j=txt.find(term)
            if j>=0:print('PAGE',i+1,repr(txt[max(0,j-150):j+700]))
