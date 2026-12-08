"""Read-only primary PDF extraction; retain page numbers and table context."""
from workflow import *
import sys,subprocess
from pypdf import PdfReader

patterns={'NINTENDO_FY2018':['Xenoblade Chronicles 2','Splatoon 2','Breath of the Wild'],
'NINTENDO_FY2020':['Animal Crossing','Definitive Edition'],
'NINTENDO_2015Q1':['Xenoblade'],
'NETFLIX_Q32022':['Global Streaming Paid Net Additions','2.41'],
'TESLA2021_10K':['936,222'],
'NTOY2020_PDF':['Tabatha'],
'NINTENDO_FY2018_REAL':['Xenoblade Chronicles 2','Splatoon 2'],
'NINTENDO_FY2017':['Breath of the Wild'],
'WIMBLEDON_COMPENDIUM':['2013. A. Murray','2013 A. Murray','2023. C. Alcaraz','2023 C. Alcaraz','Marketa Vondrousova','2013. Andy Murray'],
'MASTERS2022':['Scottie Scheffler'],
'DIABLO_ACTUAL_REPORT':['May 15, 2012'],
'LEGO2021_PDF':['Niels B. Christiansen'],
'TESLA2021Q1_PDF':['10,389'],
'TESLA2022Q1_PDF':['310,048'],
'FIFA2010_REPORT':['Netherlands','Spain'],
'TESLA2024_HISTORY':['936,222'],
'EMMYS44_NOMS':['ESPN','Nominations by'],
'SM2024_REPORT':['850,769','701,'],
'LACROSSE_WOMEN_ACTUAL_GUIDE':['2023 Schedule','13-8','May 6'],
}
for key in sys.argv[1:]:
    p=OUT/'sources'/f'{key}.pdf'
    if not p.exists():print(json.dumps({'key':key,'missing_pdf':True}));continue
    texts=[];matches=[]
    for i,page in enumerate(PdfReader(p).pages,1):
        text=page.extract_text() or '';texts.append(f'\n=== PDF PAGE {i} ===\n{text}')
        if any(term.casefold() in text.casefold() for term in patterns.get(key,[])):matches.append(i)
    text_path=p.with_suffix('.pdf.txt')
    with text_path.open('x',encoding='utf-8',newline='\n') as f:f.write('\n'.join(texts))
    images=[]
    for i in matches[:4]:
        img=OUT/'sources'/f'{key}_page{i}.png'
        poppler=Path('C:/Users/WIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe')
        subprocess.run([str(poppler),'-f',str(i),'-l',str(i),'-singlefile','-scale-to','1600','-png',str(p),str(img.with_suffix(''))],check=True,capture_output=True)
        images.append(str(img))
    save(OUT/'sources'/f'{key}.pdf_extraction.json',{'created_utc':now(),'pdf_path':str(p),'pdf_sha256':sha(p),'text_path':str(text_path),'text_sha256':sha(text_path),'pages':len(texts),'relevant_pdf_pages':matches,'rendered_pages':images,'human_examination':False})
    print(json.dumps({'key':key,'pages':len(texts),'relevant_pages':matches,'rendered_pages':images},ensure_ascii=True))
    for i in matches[:4]:print(json.dumps({'key':key,'page':i,'body':texts[i-1]},ensure_ascii=True))
