import pathlib, json, hashlib, re
from pypdf import PdfReader
base=pathlib.Path(__file__).resolve().parent
out=[]
for key in ("COMPANIES_HOUSE_ACCOUNTS_2023","COMPANIES_HOUSE_ACCOUNTS_2022"):
    pages=PdfReader(base/(key+".pdf")).pages
    text="\n\n".join(f"=== PDF page {i+1} ===\n{p.extract_text()}" for i,p in enumerate(pages))
    f=base/(key+".txt")
    f.write_text(text,encoding="utf-8")
    matches=[]
    for i,p in enumerate(pages):
        s=p.extract_text() or ""
        if re.search(r"ultimate|parent|inc\.|found|incorporat",s,re.I):
            matches.append({"pdf_page":i+1,"text":s})
    out.append({"key":key,"pages":len(pages),"text_path":str(f),"text_sha256":hashlib.sha256(f.read_bytes()).hexdigest(),"matches":matches})
(base/"PDF_EXTRACTION_RESULTS.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(out,ensure_ascii=False,indent=2))

