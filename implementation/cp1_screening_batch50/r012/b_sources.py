from concurrent.futures import ThreadPoolExecutor
from source_support import fetch

SOURCES=[
('B_221_ps','https://www.playstation.com/en-us/games/god-of-war/','Sony Interactive Entertainment','PS4 release date'),
('B_221_release','https://blog.playstation.com/2018/05/03/god-of-war-sells-over-3-1-million-units-in-3-days-becomes-fastest-selling-ps4-exclusive/','Sony Interactive Entertainment','launch sales first three days'),
('B_222_ios','https://openai.com/index/introducing-the-chatgpt-app-for-ios/','OpenAI','May 18 2023 and first US rollout'),
('B_222_api','https://openai.com/index/introducing-chatgpt-and-whisper-apis/','OpenAI','Original publication date; API model name clarification; release today'),
('B_223_mlb','https://www.mlb.com/news/press-release-mlb-returns-to-iowa-on-august-11-with-second-installment-of-mlb-at','Major League Baseball','2022 event ballpark next to movie site in Dyersville Iowa'),
('B_223_actual','https://www.mlb.com/news/cubs-beat-reds-at-2022-field-of-dreams-game','Major League Baseball','August 11 2022 game recap location'),
('B_225_county','https://www.douglasco.gov/the-countdown-is-on-to-the-2023-douglas-county-fair-rodeo/','Douglas County Colorado government','2023 fair runs July 28 to August 6'),
('B_226_brand','https://learn.microsoft.com/en-us/hololens/','Microsoft','HoloLens device family and HoloLens2'),
('B_226_model','https://learn.microsoft.com/en-us/hololens/hololens2-purchase','Microsoft','Model editions, discontinuation and geography'),
('B_229_s1','https://www.hbo.com/house-of-the-dragon/season-1/6-episode-6','HBO','Season1 episode6 title'),
('B_229_s2','https://www.hbo.com/house-of-the-dragon/season-2/6-episode-6','HBO','Season2 episode6 title'),
('B_230_gt','https://ramblinwreck.com/georgia-tech-opens-homestand-with-furman-georgia-state/','Georgia Tech Athletics','2022 SOFTBALL TICKETS section'),
('B_231_proxy','https://d18rn0p25nwr6d.cloudfront.net/CIK-0000320193/c8037f43-9fcc-4ff6-83b1-d1cf0c657de2.html','Apple Inc. investor disclosure','2022 proxy: TimCook CEO sinceAugust2011 and2021 tenthanniversary'),
('B_232_econ','https://www.nobelprize.org/prizes/economic-sciences/2022/press-release/','Royal Swedish Academy of Sciences via NobelPrize.org','10October2022 threeeconomicslaureates'),
('B_232_lit','https://www.nobelprize.org/prizes/literature/2022/press-release/','Swedish Academy via NobelPrize.org','6October2022 literaturelaureate'),
('B_233_cbs','https://www.cbsnews.com/news/the-amazing-race-season-34/','CBS','September2022 launchannouncement'),
('B_234_early','https://overwatch.blizzard.com/en-us/news/23814216/','Blizzard Entertainment','October4 launch inearlyaccess'),
('B_235_nascar','https://www.nascar.com/news-media/2022/09/13/kyle-busch-joins-rcr-for-2023-ending-tenure-with-joe-gibbs-racing/','NASCAR','September13 2022 teamjoiningannouncement'),
('B_236_apple','https://www.apple.com/newsroom/2019/09/apple-introduces-dual-camera-iphone-11/','Apple','PricingandAvailability firstretailreleasedate'),
('B_236_actual','https://www.apple.com/newsroom/2019/09/iphone-11-pro-iphone-11-pro-max-iphone-11-and-apple-watch-series-5-arrive-in-stores/','Apple','September20 2019 actualretailarrival'),
('B_237_us','https://www.microsoft.com/en-us/microsoft-365/p/microsoft-365-basic/cfq7ttc0ktxs','Microsoft','US monthlyannual subscriptionprices'),
('B_237_uk','https://www.microsoft.com/en-gb/microsoft-365/p/microsoft-365-basic/cfq7ttc0ktxs','Microsoft','UK monthlyannual subscriptionprices'),
('B_238_music','https://music.apple.com/us/album/carousel-of-time/1632268900','AppleMusic distributing MelodyPlaceLLC album','release date andphonogramcopyright'),
('B_240_vsu','https://vstateblazers.com/sports/football/roster/coaches/jason-semore/829','Valdosta State Athletics','Title andopening2021biography'),
('B_240_gt','https://ramblinwreck.com/news/2022/09/29/inside-the-chart-on-the-map','Georgia Tech Athletics','2021defensivecoordinator;2022returncoachcaption'),
]

def work(s):
    m=fetch(*s)
    print(s[0],m.get('http_status'),m.get('extracted_chars'),m.get('error_type'),flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=8) as ex:list(ex.map(work,SOURCES))
