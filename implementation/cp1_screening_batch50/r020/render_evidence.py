from session import *
import pypdfium2 as pdfium
jobs={'ATT_2023_CATALOG':[0,1],'DELAWARE_HODES_2026':[1,2],'MICHIGAN_MOTOR12':[0]}
folder=OUT/'sources'/'pdf_previews';folder.mkdir(exist_ok=True)
for key,pages in jobs.items():
    doc=pdfium.PdfDocument(str(OUT/'sources'/f'{key}.pdf'))
    for ix in pages:
        p=folder/f'{key}_p{ix+1}.png'
        if not p.exists():doc[ix].render(scale=1.5).to_pil().save(p)
        print(str(p))
