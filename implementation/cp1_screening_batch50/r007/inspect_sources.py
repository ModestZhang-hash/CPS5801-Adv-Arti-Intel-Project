import sys,re,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
for arg in sys.argv[1:]:
    key,pat=arg.split('=',1);p=OUT/'http'/f'{key}.txt'
    print('\nSOURCE',key)
    if not p.exists():print('NO TEXT');continue
    ls=p.read_text(encoding='utf8').splitlines();hits=[i for i,l in enumerate(ls) if re.search(pat,l,re.I)]
    for i in hits[:5]:
        print('line',i+1,':', ' / '.join(ls[max(0,i-2):i+4])[:1700])
    print('matches',len(hits))
