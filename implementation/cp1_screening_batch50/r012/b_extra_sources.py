from concurrent.futures import ThreadPoolExecutor
from source_support import fetch
SOURCES=[
('B_222_staff','https://community.openai.com/t/introducing-chatgpt-and-whisper-apis/80485','OpenAI Developer Community issuer announcement','Original staffpost March1 2023'),
('B_228_cnn','https://www.cnn.com/2022/09/08/media/bernard-shaw-obituary/index.html','CNN','CNNanchor deathannouncement'),
('B_228_transcript','https://prod.transcripts.cnn.com/show/sitroom/date/2022-09-08/segment/01','CNN','September8 2022 obituary broadcast'),
('B_228_writer','https://www.nationaltrust.org.uk/visit/essex-bedfordshire-hertfordshire/shaws-corner/visiting-the-house-at-shaws-corner','National Trust','ShawCorner owner playwright GeorgeBernardShaw death1950'),
('B_229_press','https://press.wbd.com/na/synopses/episode-6-princess-and-queen?language_content_entity=en','HBO via WarnerBrosDiscovery Pressroom','Season1 episode6title'),
('B_233_episode','https://www.cbs.com/shows/video/kGirBXHpqTs8cDR1lLP2JPUTsw414PIv/','CBS','Season34 episode1 airdate'),
('B_233_press','https://www.paramountpressexpress.com/cbs-entertainment/shows/the-amazing-race/episodes/?limit=100&page=1','CBS via ParamountPressExpress','Season34 episode1 airdate'),
('B_237_home_us','https://www.microsoft.com/en-us/microsoft-365/explore-microsoft-365-for-home','Microsoft','USBasicpricing'),
('B_237_home_uk','https://www.microsoft.com/en-gb/microsoft-365/explore-microsoft-365-for-home','Microsoft','UKBasicpricing'),
('B_238_artist','https://jackieevancho.com/','JackieEvancho officialartist website','Albumreleaseannouncement attempt'),
('B_238_label','https://www.melodyplacemusic.com/','MelodyPlaceMusic','Albumreleaseannouncement attempt'),
('B_238_itunes','https://itunes.apple.com/lookup?id=1632268900&country=us','Apple iTunes store','Labeldeliveredalbum releaseDate metadata'),
('B_238_music_en','https://music.apple.com/us/album/carousel-of-time/1632268900?l=en-US','AppleMusic distributing MelodyPlaceLLC album','AlbumreleaseDate'),
('B_235_actual','https://www.nascar.com/news-media/2023/02/26/nascar-cup-series-fontana-race-recap-kyle-busch-2023/','NASCAR','Actual2023race with RichardChildressRacing'),
]
def work(s):
    m=fetch(*s)
    print(s[0],m.get('http_status'),m.get('extracted_chars'),m.get('final_url'),m.get('error_type'),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=8) as ex:list(ex.map(work,SOURCES))
