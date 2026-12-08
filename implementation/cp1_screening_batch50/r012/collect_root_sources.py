from concurrent.futures import ThreadPoolExecutor
import json
from source_support import fetch
JOBS=[
("C_GOOG2021","https://www.sec.gov/Archives/edgar/data/1652044/000130817921000256/lgoog2021_def14a.htm","Alphabet through SEC"),
("C_GOOG2022","https://www.sec.gov/Archives/edgar/data/1652044/000130817922000262/lgoog2022_def14a.htm","Alphabet through SEC"),
("C_BLSAUG","https://www.bls.gov/news.release/archives/empsit_09022022.htm","U.S. Bureau of Labor Statistics"),
("C_BLSSEP","https://www.bls.gov/news.release/archives/empsit_10072022.htm","U.S. Bureau of Labor Statistics"),
("C_SUPERTECH","https://www.prnewswire.com/news-releases/coldquanta-acquires-supertech-and-announces-the-commercial-availability-of-hilbert-the-worlds-first-cold-atom-quantum-computer-301543135.html","ColdQuanta issuer press release through PR Newswire"),
("C_REBRAND","https://infleqtion.com/coldquanta-announces-new-corporate-brand-amp-name-infleqtion/","Infleqtion / ColdQuanta"),
("C_ACLHOME","https://2023.aclweb.org/","ACL2023 organizer"),
("C_ACLVENUE","https://2023.aclweb.org/venue/","ACL2023 organizer"),
("C_ACLPROGRAM","https://2023.aclweb.org/program/","ACL2023 organizer"),
("C_RIFF","https://riffraffentertainment.com/","Riff Raff Entertainment"),
("C_WIMBLEDON","https://www.wtatennis.com/news/2187351/barty-claims-wimbledon-title-with-three-set-defeat-of-pliskova","WTA"),
("C_WIMDRAW","https://assets.wimbledon.com/archive/draws/pdfs/draws/2021_LS_A4.pdf","All England Lawn Tennis Club / Wimbledon"),
("C_BLENDER","https://about.fb.com/news/2022/08/blenderbot-ai-chatbot-improves-through-conversation/","Meta"),
("C_BLENDERPAPER","https://arxiv.org/abs/2208.03188","BlenderBot3 authors through arXiv"),
]
def one(row):
    r=fetch(*row)
    return {k:r.get(k) for k in ("key","http_status","extracted_chars","error_type")}
if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=5) as pool:
        for r in pool.map(one,JOBS):print(json.dumps(r),flush=True)
