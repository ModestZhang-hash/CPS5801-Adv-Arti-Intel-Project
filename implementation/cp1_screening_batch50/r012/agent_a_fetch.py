import concurrent.futures
import json
from source_support import fetch, OUT

SOURCES=[
('A_201_nba','https://www.nba.com/news/13-international-players-selected-at-draft','NBA','Body first paragraph; actual event retrospective'),
('A_202_swiatek','https://www.wtatennis.com/news/2898840/by-the-numbers-the-2022-year-end-rankings','WTA','About the Year-End Top 10 / No.1 Iga Swiatek'),
('A_202_djokovic','https://www.atptour.com/en/news/nitto-atp-finals-2022-djokovic-ruud-final','ATP Tour','Final match report; fifth title of2022'),
('A_202_djokovic_history','https://novakdjokovic.com/en/novak/2022-2/','Novak Djokovic official website','2022 season retrospective / final paragraph'),
('A_203_announced','https://www.googlecloudpresscorner.com/2022-03-08-mgc','Google Cloud','Opening paragraph / announced valuation and net cash'),
('A_203_completed','https://cloud.google.com/blog/products/identity-security/google-completes-acquisition-of-mandiant','Google Cloud','Opening paragraph / completed acquisition'),
('A_203_10k','https://abc.xyz/assets/investor/static/pdf/20230203_alphabet_10K.pdf','Alphabet Inc.','Note8 Acquisitions / Mandiant Acquisition printed page72'),
('A_204_najafi','https://www.prnewswire.com/news-releases/the-najafi-companies-closes-deal-to-acquire-hollywood-studio-stx-entertainment-301531329.html','STX Entertainment issuer release via PRNewswire','April22,2022 release / sale closure'),
('A_204_eros','https://www.sec.gov/Archives/edgar/data/1532981/000117152020000334/ex99-1.htm','Eros International Plc issuer release on SEC','July30,2020 opening / merger completed'),
('A_206_instagram','https://about.fb.com/news/2012/09/welcoming-instagram-to-facebook/','Facebook / Meta newsroom','Mike Schroepfer welcome announcement'),
('A_206_10k','https://www.sec.gov/Archives/edgar/data/1326801/000132680113000003/fb-12312012x10k.htm','Facebook Inc. Form10-K on SEC','Note2 Acquisitions / August2012 completed Instagram acquisition'),
('A_207_sunak','https://www.gov.uk/government/speeches/prime-minister-rishi-sunaks-statement-25-october-2022','Prime Ministers Office10DowningStreet','Delivered25October2022 / accepted invitation paragraph'),
('A_207_truss','https://www.gov.uk/government/people/elizabeth-truss','UK Government','Biography / first sentence tenure start'),
('A_210_gotham','https://dcgamessupport.wbgames.com/hc/en-us/articles/6098350523539-Gotham-Knights-FAQ','Warner Bros. Games','When does Gotham Knights release? / platforms question'),
('A_210_dc','https://www.dc.com/games/gotham-knights-2022','DC / Warner Bros.','Release Date field'),
('A_213_uefa','https://www.uefa.com/uefachampionsleague/news/0282-1839b24603ef-36e94e63621d-1000--report-man-city-win-champions-league/','UEFA','Title, opening, and June10,2023 match report'),
('A_214_iwga','https://www.theworldgames.org/editions/Chengdu-CHN-2025-14','International World Games Association','A New Chapter in the History of TWG'),
('A_215_release','https://learn.microsoft.com/en-us/microsoft-365/copilot/release-notes','Microsoft','September23,2026 release notes / product branding, Word, Excel'),
('A_215_redesign','https://www.microsoft.com/en-us/copilot/blog/2026/05/28/introducing-a-new-design-for-microsoft-365-copilot/','Microsoft','May28,2026 AIatWork post / Microsoft365Copilot in Office apps'),
('A_216_fifa','https://www.fifa.com/en/tournaments/mens/worldcup/articles/world-cup-champions-1982-2026-italy-argentina-germany-brazil-france-spain','FIFA','2018WorldCup / Runners-up'),
('A_217_columbia','https://www.topuniversities.com/universities/columbia-university','QS / TopUniversities','QS World University Rankings /2023'),
('A_217_cmu','https://www.topuniversities.com/universities/carnegie-mellon-university','QS / TopUniversities','QS World University Rankings /2023'),
('A_217_qs2023','https://www.topuniversities.com/world-university-rankings/2023','QS / TopUniversities','Columbia22 and CarnegieMellon52 records; ranking series title'),
('A_219_medalbook','https://library.olympics.com/digitalCollection/DigitalCollectionAttachmentDownloadHandler.ashx?documentId=1568654&parentDocumentId=1568639&skipCopyright=true&skipWatermark=true','Beijing2022 organising committee / official results via IOC OlympicWorldLibrary','SpeedSkating Womens500m Medallists report SSKW500M_92A'),
('A_203_10q','https://www.sec.gov/Archives/edgar/data/1652044/000165204422000090/goog-20220930.htm','Alphabet Inc. Form10-Q on SEC','Note7 Acquisitions / Mandiant Acquisition printedpage25'),
('A_204_eros_pdf','https://erosmediaworld.com/wp-content/uploads/2023/08/Announcement-of-the-Completion-of-the-combination-of-STX-Filmworks-Inc-and-Eros-International-Plc.pdf','Eros International Media Limited','July30,2020 regulator notification'),
('A_205_wapo','https://www.washingtonpost.com/technology/2023/04/23/dating-ai-automated-online/','Taylor Lorenz / The Washington Post original interviews','Opening CoyneLloyd testimony; later paragraphs distinguishing two Rizz apps'),
('A_209_tiktok_japan','https://note.com/tiktok/n/nd31a4f09ac99','TikTok Japan official account','October7,2022 title and opening listing multiple voices'),
('A_209_kat','https://linktr.ee/voiceofkat','Kat Callaghan official linked profile','Profile description'),
('A_216_archive','https://inside.fifa.com/tournaments/mens/worldcup/2018russia/news/worldcupathome-france-croatia-russia-2018-3072767','FIFA','The summary / France4-2Croatia final July15,2018'),
('A_216_technical','https://img.fifa.com/image/upload/evdvpfdkueqrdlbbrrus.pdf','FIFA','2018WorldCup TechnicalReport printed139 finalmatch64'),
('A_219_teamusa','https://www.teamusa.com/profiles/erin-jackson','United States Olympic and Paralympic Committee','OlympicExperience / Beijing2022 gold500mWomen'),
('A_219_annual','https://teamusa-org-migration.s3.amazonaws.com/US%20Speedskating/Migration/Documents/2021-2022%20Annual%20Report%20V2.pdf','USSpeedskating','2021-2022AnnualReport / OlympicsResults'),
]

def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        result=list(pool.map(lambda args:fetch(*args),SOURCES))
    for r in result:
        print(json.dumps({k:r.get(k) for k in ['key','http_status','extracted_chars','snapshot_path','error']},ensure_ascii=False))
    (OUT/'A_SOURCE_FETCH_INDEX.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
