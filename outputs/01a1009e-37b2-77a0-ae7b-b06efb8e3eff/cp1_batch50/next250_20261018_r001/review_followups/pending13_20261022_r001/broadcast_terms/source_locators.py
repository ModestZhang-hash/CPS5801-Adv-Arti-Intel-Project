from pathlib import Path
import json,re
root=Path(__file__).resolve().parent
for key in ['NBC_S2_DETAILS','NBC_S2_FINALE','NBC_HOW_TO_WATCH']:
    raw=(root/'sources'/(key+'.response')).read_text(encoding='utf-8')
    print(key)
    for pattern in ['datePublished','dateModified','article:published_time','article:modified_time']:
        vals=re.findall(r'.{0,50}'+pattern+r'.{0,110}',raw)
        print(pattern, vals[:3])
    lines=(root/'sources'/(key+'.txt')).read_text(encoding='utf-8').splitlines()
    for i,line in enumerate(lines,1):
        if any(t in line for t in ['When was the finale','came to an end','finale aired','By  McKenzie','originally published','next day','two episode event']):
            print(i,line)

