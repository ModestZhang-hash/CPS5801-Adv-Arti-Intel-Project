"""Explicit source-derived propositions; never reads the benchmark."""
# rank.ordinal | independent answer | scope/precision | source keys | source locator
FACTS='''
51.1|2021-08-17|Pixel 5a with 5G的公开产品公告日；不等同于8月26日开售。日精度。|PIXEL5A|Google产品公告日期及介绍段。
57.1|Sarah Shahi|2022年电影Black Adam中的Adrianna Tomaz；演员全名。|DC_BLACKADAM|演员／角色介绍：Sarah Shahi as Adrianna。
58.1|Anett Kontaveit|2022年卡塔尔公开赛女子单打决赛对手，不是其他轮次。|WTA_DOHA2022|2022-02-26决赛赛报开头及比分。
60.1|2022-10-25|Rishi Sunak实际开始英国首相任期；日精度。|SUNAK|人物页任期起止日期。
61.1|Asher Angel|2019年Shazam!的少年Billy Batson，区别于成年超级英雄角色。|DC_SHAZAM|Asher Angel as Billy Batson演员／角色段。
62.1|Ralph Lauren|Naomi Biden婚礼仪式礼服的设计品牌／设计师身份；不把晚宴第二套礼服混入。第一手专访与现场试装照片，可核对；品牌自述正文访问失败已保留。|NAOMI_VOGUE|2022-11-22专访的仪式礼服段、现场试装段和照片署名。包含新娘及Ralph Lauren设计团队亲临试装的第一手观察。
62.2|2022-11-19|Peter Neal与Naomi Biden婚礼实际举办日期；日精度。|NAOMI_WH|白宫官方照片P20221119AS-1434的原始图注、拍摄日期与美国政府作品标注。
64.1|2022-07-29|Xenoblade Chronicles 3原始Nintendo Switch发行日；不采用延期前的计划日期。日精度。|XENO3UK|游戏页Release date／29/07/2022。
65.1|Chris Stapleton|第56届／2022年CMA Awards Male Vocalist of the Year。|CMA2022|获奖名单Male Vocalist of the Year。
66.1|Joe Burrow|2019年Maxwell Award得主。|MAXWELL2019|LSU官方2019球员荣誉列表：2019 Maxwell Award Winner。
67.1|Kentucky|2022年1月1日Citrus Bowl，Kentucky 20–Iowa 17；接受University of Kentucky Wildcats全称。|CITRUS|历史表01/01/2022行，比分20–17。
67.2|LSU|2023年1月2日Citrus Bowl，LSU 63–Purdue 7；接受Louisiana State University Tigers全称。|CITRUS|历史表01/02/2023行，比分63–7。
70.1|2023-05-12|The Legend of Zelda: Tears of the Kingdom原始Nintendo Switch发行日；日精度。|ZELDATOTK|游戏页标题和Release date。
73.1|Costco|Yahoo Finance自己公布的2022 Company of the Year；不是其他机构奖项。|YAHOO2022|2022-12-05主办方报道标题及评选结论。
76.1|Daniil Medvedev|2021年US Open男子单打冠军，不是其他组别。|ATP_USOPEN2021|2021-09-12决赛赛报正文首段；6–4、6–4、6–4击败Djokovic。
77.1|Carolyn R. Bertozzi; Morten Meldal; K. Barry Sharpless|2022年诺贝尔化学奖完整三人集合；顺序不限、不能只列一人。接受对应全名及清晰缩写。|NOBEL2022|官方API chemistry／2022对象中的全部laureates。
77.2|Alain Aspect; John F. Clauser; Anton Zeilinger|2022年诺贝尔物理学奖完整三人集合；顺序不限。|NOBEL2022|官方API physics／2022对象中的全部laureates。
79.1|Iga Swiatek|2022年Roland-Garros女子单打冠军；接受Iga Świątek。|RG2022|官方2022完整获奖名单Simple dames。
80.1|2022-07-22|Neal Lemlein死亡日期；区别于2022-08-07讣告刊登日期。日精度。|WEB_NEAL|家属署名讣告正文生卒日期行；网页工具实际读取的lines65–70。
81.1|Gianni Infantino|FIFA主席，冻结截至2026-10-03T07:18:08.027012Z；2026年官方身份材料，不沿用2022旧题年份。访问日期不等于T0快照，近期官方证据及任期信息供人工判断。|FIFA2026,FIFA_AUG2026|2026-05-01大会讲话和2026-08-20官方文章中的FIFA President身份。
82.1|2023-07-21|Pikmin 4原始Nintendo Switch发行日；日精度。|PIKMIN4|游戏页Release date。
82.2|2022-09-09|Splatoon 3原始Nintendo Switch发行日；日精度。|SPLATOON3US|游戏页Release date。
83.1|2022-11-09|The Crown第五季Netflix首发日期，不是预告片日期。|CROWN5|Netflix Tudum第五季发行说明。
85.1|Novak Djokovic|2023年Australian Open男子单打冠军。|AO_MEN|官方Honour roll／Men's singles，2023行。
86.1|Shuntaro Furukawa|2021整个日历年Nintendo最高执行负责人，官方正式职称Representative Director and President；任职自2018年6月持续至2022报告时点，覆盖全年。|NINTENDO2021PDF,NINTENDO2022PDF|2022 Annual Report董事履历：Shuntaro Furukawa／June 2018 appointed Representative Director and President (to present)，并与2021报告交叉核对。
87.1|Asher Angel|2023年Shazam! Fury of the Gods中的Billy Batson；不与超级英雄成年形态混淆。|DC_SHAZAM2|Asher Angel as Billy Batson演员／角色说明。
87.2|Helen Mirren|同一2023电影中的Hespera。|DC_HESPERA|DC官方2021-06-21角色公告Hespera／Helen Mirren。
90.1|Caleb Williams|2022年Maxwell Award得主。|MAXWELL2022|USC官方2022-12-08得奖公告标题及首段。
91.1|Simona Halep|2019年Wimbledon女子单打冠军。官方PDF实际读取；未保存整份PDF，保留响应哈希与定位。|WIMBLEDON2019|2020 Compendium，PDF page55／2019 ladies' singles champions行，及page195赛事回顾。
92.1|Nida Manzoor|电影Polite Society的导演，区别于其他同名作品。|POLITESOCIETY|Focus Features制作公告writer/director段。
93.1|2023-05-18|ChatGPT官方iOS应用首次美国公开上线日期；区别于随后其他国家扩展及Android版。|CHATGPTIOS|OpenAI原始公告日期及starting in the US／rolling out to additional countries段。
94.1|2022-04-23|Orrin Hatch死亡日期；日精度。|HATCH|Hatch Foundation家属悼念公告首段。
97.1|USD 18,756 million|Tesla 2022 Q1合并总收入；美元百万精度。由2022上半年35,690减去Q2 16,934得18,756；不是汽车收入或净利润。|TESLA_Q2|2022 Q2 Form10-Q合并损益表列名Three/Six Months Ended June30及Total revenues行；计算35,690−16,934。
97.2|USD 16,934 million|Tesla 2022 Q2合并总收入；美元百万精度；16.934 billion等价，16.93 billion为明确标注的两位小数舍入。|TESLA_Q2|2022 Q2 Form10-Q同表Three Months Ended June30／2022／Total revenues。
101.1|Elon Musk|Tesla CEO覆盖2021整个日历年；Technoking附加职称不是CEO替换。|TESLA2022PROXY,TESLA2021|2022 Proxy Statement董事履历明确has served as Chief Executive Officer since October 2008，时点2022-06-23；2021 10-K交叉核对。
102.1|Margot Robbie|2023电影Barbie的主演Barbie，原题starring明确主角，而不是所有Barbie角色变体的完整演员集合。|BARBIE_ROLES|Warner Bros.官方2023年电影公告主演as Barbie and Ken段。
102.2|Ryan Gosling|同一电影主演Ken，区别于其他Ken角色变体。|BARBIE_ROLES|同段，主角对应关系。
106.1|Athens|2004年夏季奥运会主办城市雅典；要求城市，不以国家Greece代替。|HOC_HISTORY,HOC_STADIUM|希腊奥委会历史Athens2004条目及雅典奥林匹克中心场馆历史中hosted Athens Olympic Games in2004。
107.1|Silver — women's 30 km freestyle mass start; Bronze — women's individual freestyle sprint|Jessie Diggins北京2022完整两枚奖牌集合，包含颜色及项目对应；不截取其中一枚。|DIGGINS_REUSED,BEIJING_CLOSE|USOPC Order of Ikkos／PDF page1中两行Jessie Diggins，及2022闭幕总结。此前别名refine25已排除，不重开其人工审核。
111.1|Facebook, Inc.|WhatsApp收购完成事件的母公司，2014-10-06完成；Rhodium为实施收购子公司。Meta是后来的公司名称，若使用需标明历史Facebook身份。|WHATSAPP_CLOSE|Facebook SEC Form8-K Item2.01的completed acquisition原始申报。
112.1|2022-03-04|北京2022冬季残奥会开幕日期；与冬奥会分开，日精度。|PARALYMPICS2022|IPC官方比赛页04–13 March及Opening Ceremony段。
117.1|Singapore; Resorts World Convention Centre|EMNLP2023会址，新加坡；场馆是补充定位，不能把另一个会议主会址混入。|EMNLP2023|大会首页Welcome及页首会址。
117.2|2023-12-06 to 2023-12-10|整个EMNLP2023含workshops、tutorials与conference的日期窗口，区别于仅main conference部分。|EMNLP2023|首页Welcome及Important dates／Workshops & Tutorials & Conference。
119.1|Rafael Nadal|2022年Roland-Garros男子单打冠军。|RG2022|官方2022完整获奖名单Simple messieurs。
126.1|London|2012年夏季奥运会主办城市伦敦；城市精度。|HOC_HISTORY,LONDON2012|希腊奥委会London2012条目明确Games took place in London；英国主办国政府2012-07-23原始欢迎公告。
128.1|2022-05-07|第148届Kentucky Derby实际举办日；区别于预告或入围名单公布日。|DERBY2022|Churchill Downs举办方2022-05-07完赛公告首段。
130.1|1,112.4 g (2.45 lb)|初代Surface Laptop SE设备重量；单位转换可接受，不能混用其他Surface型号。|SURFACESE|Microsoft官方规格表Weight行。
131.1|Johnny Manziel|2012年Heisman Trophy得主。|HEISMAN2012|Heisman主办方球员页面及2012-12-08公布票数。
133.1|Elon Musk, through X Holdings I, Inc.|Twitter收购完成的最终买方／控制者，2022-10-27生效；法律母公司X Holdings I为Musk全资所有，不能把宣布意向或收购子公司单独当最终控制者。|TWITTER_CLOSE|纽约证券交易所提交SEC的退市原始通知：X Holdings I wholly owned by Elon R. Musk及effective October27。
137.1|2022-02-04|北京2022冬奥会正式开幕日，区别于提前开始的个别项目。|BEIJING_OPEN|USOPC2022-02-04现场开幕式赛报日期、图注和declared open段。
137.2|2022-02-20|北京2022冬奥会闭幕日，按北京当地日历日期，不把文章显示的美东2月19日误作闭幕日。|BEIJING_CLOSE|USOPC闭幕总结：came to a close on Sunday；URL及北京当地周日2022-02-20；美东发布时间差异已注明。
142.1|2023-06-22|2023 NBA Draft实际选秀日（当地日期）；不以6月30日更新文章日期代替。|NBA_MEDIA|Charlotte Hornets官方2023-24 Media Guide printed page199，HISTORY／KEY DATES，June22,2023 draft picks行。
142.2|2022-06-23|2022 NBA Draft实际选秀日（当地日期）。|NBA_MEDIA,NBA2022NOTES|同一官方Media Guide printed page199，June23,2022 draft picks行；NBA预告交叉核对。
144.1|The Legend of Zelda: Tears of the Kingdom|已完成的Breath of the Wild续作正式作品名称，接受Tears of the Kingdom简称；不是把泛指未来续作改为最新作品。|ZELDATOTK|Nintendo正式游戏名称；来源与rank70发行日属于同一作品事件。
146.1|Francis Ford Coppola|1972年电影The Godfather导演，不是三部曲其他制作岗位。|GODFATHER|Paramount官方电影页About the Crew／Director。
148.1|Mickey Joseph|2022年Nebraska interim head coach，2022-09-11任命；明确的临时任命事件，不与未定事件的new head coach混淆。|NEBRASKA2022|Nebraska2022官方教练履历首段。
150.1|Golden State Warriors; Boston Celtics|2021–22赛季／2022 NBA Finals两支球队完整集合，顺序不限。|NBA2022FINAL|NBA官方Finals schedule标题及完赛说明。
151.1|Olga Tokarczuk|2018奖年诺贝尔文学奖；该奖于2019补发，不能换成2019奖年得主。|NOBEL2018|官方API literature／awardYear2018／laureates。
152.1|Los Angeles, California; JW Marriott Los Angeles L.A. LIVE|2023 CAA World Congress of Sports城市及明确场馆，900 W Olympic Blvd；不是同名2022活动。|CAA2023_MARKETING|组织方2023活动专页页首、2023 Program Venue及地址。
152.2|2023-04-18 to 2023-04-19|2023 CAA World Congress of Sports正式两天会议，4月17日欢迎活动不算主会议日期。|CAA2023_MARKETING|页首April18–19,2023；日程Monday April17 welcome reception单列。
153.1|Netherlands|2022男子世界杯美国队十六强对手；这个具体淘汰赛与总决赛／小组抽签是不同决定性比赛事件。|US_WC_R16|美国足协2022-12-03实际比赛报告标题与首段。
158.1|Adam Sandler|2023年／第24届Mark Twain Prize for American Humor获奖人。|MARKTWAIN_CNN|活动官方播出方CNN与Kennedy Center联合公告的24th prize honoree身份；不把该活动与2026其他表彰混淆。
161.1|USD 6,303 million|Tesla2019 Q3合并总收入；美元百万精度。6.303 billion等价，6.3 billion为标明的一位小数舍入；不是9个月累计17,194million。|TESLA_Q3_2019|Form10-Q Consolidated Statements of Operations／in millions／Three Months Ended September30,2019／Total revenues行。
162.2|2022-07-08|安倍晋三遇害死亡日期，日本当地日历日期；不将国葬日期混入。|ABE_DATE|日本首相官邸2022-07-08发布会：5:03 PM today死亡的医院宣布及暴力事件说明。
168.1|Max Verstappen|2022 F1日本大奖赛实际冠军，按最终官方Race Result。|F1JAPAN|F1官方2022 Japan Race Result第1名。
173.1|Dónde Vives|Chicago P.D. Season10 Episode4标题，保留西班牙语标题；接受无重音Donde Vives。|CHICAGOPD|Peacock官方该集页标题与S10E4标注。
176.1|Hideki Matsuyama|2021 Masters Tournament获胜球员。|MASTERS2021|PGA Tour官方2021赛事最终结果Winner／排名第1。
177.1|Novak Djokovic|2023年Roland-Garros男子单打冠军。|RG2023,RG_HISTORY|2023-06-11法国网协官方决赛赛报与Simple messieurs／2023历史表。
177.2|Iga Swiatek|2023年Roland-Garros女子单打冠军，接受Iga Świątek。|RG_HISTORY|Simple dames／2023历史表完整对应。
179.1|The Metropolitan Museum of Art, New York City|2022 Met Gala举办机构场馆（The Met Fifth Avenue），1000 Fifth Avenue, Manhattan；不是任一纽约艺术馆。|MET2022|Met自己保存的2022 Met Gala活动页、红毯录像和The Met Fifth Avenue地址。人工可核看录像确认现场；纯地址页不单独作为活动证据。
186.1|Joseph R. Biden Jr.|2020美国总统选举认证汇总赢家，常用名Joe Biden；不以新闻预测票代替最终选举人票306对232。|FEC2020|FEC Federal Elections2020汇总Presidential Electoral and Popular Vote／Biden306、Trump232；全名在候选人表。
187.2|Online, with keynotes broadcast from Shoreline Amphitheatre, Mountain View, California|Google I/O2022线上活动加Shoreline现场主旨演讲的混合安排；不能写成公众全部线下参加。|IO2022|Google I/O2022官方回顾首段both live and virtual audiences及Shoreline Amphitheatre。
188.1|Albie Roman|FOX剧Monarch中Trace Adkins饰演角色；角色公告由演员本人站点转载官方FOX制作公告。|WEB_MONARCH|实际网页正文lines6–17，尤其line10 ALBIE ROMAN (Adkins)。
196.1|Abdulrazak Gurnah|2021奖年诺贝尔文学奖获奖人。|NOBEL2021|官方API literature／awardYear2021／laureates。
'''

FACTS+='''
114.1|EVO Entertainment Group|Times Square Grand Slam（Tyler,Texas）的已完成收购买方；2022-09-23成为EVO集团一部分，与Marbella Interests合作，区别于访问时的经营者。|GRANDSLAM|收购方2022-09-26原始press release，September23完成段及Marbella合作说明。
192.1|Frank Marshall|Carole King & James Taylor: Just Call Out My Name纪录片导演，不是制片人或歌手。|CNN_FILM_FULL|CNN Films2021-12-22原始公告导演标题及制作说明。
'''

FACTS+='''
190.1|2022-08-21|House of the Dragon实际首播日期，美国HBO及HBO Max首发，区别于预告／后续地区播出。|HOUSEDRAGON_RECAP,HOUSEDRAGON|HBO2022-10-24首季完结回顾正文明确debuted on Sunday, August21，配合3月计划公告核对2022年份。
'''

FACTS+='''
110.1|2023-05-10|Pixel Fold完整正式产品公告（Google I/O2023）；区别于之前预告短片，日精度。|PIXELFOLD|Google2023-05-10产品公告日期及Today announced first foldable phone段。
166.1|Spain|2010男子FIFA World Cup决赛获胜国家队，西班牙1–0荷兰；不是之后其他世界杯。|US_WC_HISTORY|美国足协官方2022-12-01荷兰赛事历史段明确lost to Spain in extra time in the2010 championship match；保留来源为国家足协历史而非FIFA比赛原始报表的限制。
'''

FACTS+='''
116.1|The Shape of Water|第90届／2018年Academy Awards Best Picture，接受同一作品正式片名。|OSCARS2018|Academy官方90届典礼页Best Picture／Winner／The Shape of Water。
191.1|Tadej Pogacar|2021 Tour de France个人总成绩冠军；接受Tadej Pogačar，区别于末段赛冠军Wout van Aert。|TOUR2021|主办方A.S.O.2021-07-18最终stage21赛报，overall winner段。
'''

# Eligibility concerns requiring neither benchmark nor experimental retrieval.
AMBIG={54:'new head coach没有指定任命事件；不能静默替换为T0现任。',56:'GPT-3 released没有指定论文公开、API测试或其他开放节点，论文日期只能证明其中一种定义。',59:'U.S.首周末票房未指定美国单独或北美合计、估计或最终额，不能任取新闻数字。',68:'收购宣布报价与完成交易对价／估值口径未指定，不能以一个数字恢复缺失范围。',69:'Russia invade Ukraine没有限定2014或2022入侵事件。',71:'女子年终第一未指定单打或双打；官方2020榜单分别列Ashleigh Barty与Hsieh Su-Wei。',74:'stars范围未明确，不能任选主演子集作为完整演员答案。',75:'Maven实体未唯一识别，T0锚定也不能消除实体歧义。',84:'Microsoft新Bing的technology没有唯一的答案粒度，产品名、模型家族和版本并非等价。',88:'Irredeemable项目版本和任命事件未明确；拟议项目导演不等于完成作品导演。',104:'new NCAA president未给任命事件，不能任选历史任命或T0现任。',105:'Sports Star Awards Show主办方及2022是举行年还是表彰年均未唯一确定。',108:'Georgia国家／美国州、年份、选举职位均未明确。',115:'Prima Facie舞台剧有不同制作及演出期，原题没有限定版本。',118:'QS2023排名未限定全球大学综合还是学科等榜单。',121:'Ocarina of Time原始发行日期因地区而异；Nintendo自己的访谈同时记载日本1998-11-21与欧洲1998年12月，不能任选地区。',123:'Riot Games未限定收购事件；官方至少分别记载Hypixel Studios和Wargaming Sydney两次收购。',124:'Emmy animated series winner没有奖项年份／届次。',125:'expanded College Football Playoff未指定方案／生效赛季，不能默选12队方案。',135:'2022 NFL season begins未区分季前赛与常规赛，不能在问题未限定时默选常规赛开幕。',138:'Twitter收购价没有明确总估值／实际对价与每股金额；每股54.20美元的完成记录不能直接替代总交易口径。',139:'Pixel Watch开售未限定市场，不能默选美国销售日期。',149:'Serena最后US Open match未区分单打与双打；不能依据benchmark缩小为单打。',155:'Truth Social iOS released未区分预定日、实际公开上线及地区／阶段。',157:'男女年终第一均未指定单打或双打，不能以benchmark把题目缩成单打。',159:'new CNN CEO没有指定任命事件，不能默选2022新闻或T0现任。',160:'ACC Basketball Tournament未明确男子／女子赛事，不能默选男子。',163:'FF Pixel Remaster Switch日期有地区差异；拉美公告为2023-04-19，日本官方为2023-04-20，原题未限定地区。',172:'未明确国家，通胀另缺指数、同比／环比及季调口径。',174:'new US Soccer Sporting Director未限定任命事件，不能任选新闻年份。',178:'Tiger Woods／Rory McIlroy new venture缺少宣布事件的范围，不能用benchmark补题。',181:'Valhalla发行平台未指定，Ubisoft公告分别列2020-11-10和PS5的11-12，不能从不同初发日期中任取一个。',183:'U.S. August2022 inflation未指定指数与同比／环比、季调口径。',198:'BioShock movie未限定改编版本、筹备状态及导演任命事件。'}
AMBIG[96]='Pixel6 announced未明确首次公开预览还是完整上市公告。Google分别在2021-08-02公布预览、2021-10-19公布完整产品，不默选其中一日。'
SPECIAL_EXCLUDED={(92,2):'Polite Society release date没有指定地区及电影节／院线／流媒体窗口。',(195,1):'Toulouse原题chairman与club president不能直接视为同一职称。官方2025任命同时区分Neil Chugani董事会主席与Olivier Cloarec俱乐部主席；未限定目标职称。'}
PENDING={(57,2):('DC_BLACKADAM','DC官方页确认Marwan Kenzari参演，但取得的正文未直接建立Ishmael Gregor角色对应；不从演员名单或benchmark补推。'),(129,1):('TELEMUNDO2026','2026-05-07官方文章确认Luis Fernández任Chairman；尚无足以覆盖冻结T0的在职／离职或当日有效材料，暂不把5月状态充当10月确定真值。'),(141,1):('CROWN4_PRESS,CROWN4VIDEO','Netflix正文访问为空或跳转、官方视频未取得可核验的日期说明；没有以二手报道的2020-11-15补作独立真值。'),(162,1):('ABE_DATE','日本官邸原始记录可确认死亡日期，不能确认行凶者姓名；未取得警方／法院或直接当事原始材料，不把新闻或benchmark作为姓名真值。'),(164,1):('STOLLINGS2022','大学采购表查到向Linda Marlene Stollings支付600,000美元，但未取得和解协议或解释该款项对应哪些和解组成部分；不把采购金额直接当完整和解款。'),(187,1):('IO_ARCHIVE,IO2022','2022官方网站目前跳转至新的站点；回顾文章可证会址而非完整预定两天日程。未取得原始日程正文，暂不由新闻摘要补作日期真值。'),(190,1):('HOUSEDRAGON','HBO2022-03-30公告明确计划2022-08-21首播；尚未取得实际首播的原始回顾记录，严格区分计划与实际。'),(192,2):('CNN2021','CNN2021-12-22官方公告明确计划翌年1月2日9PM ET/PT播出；原题未限定窗口且实际首映事实未以原始播出回顾闭合，不能自动把计划当实际。'),(195,2):('TOULOUSE2025','俱乐部2025-07-08官方公告确认RedBird Capital Partners所有权；尚未取得覆盖T0的持股／控制有效记录，不能把旧公告自动扩展至T0。')}
SUPPORT={56:['GPT3_PAPER'],71:['WTA_YEAR2020'],96:['PIXEL6_PREVIEW','PIXEL6'],121:['OFTIME'],123:['RIOT_HYPIXEL','RIOT_SYDNEY'],138:['TWITTER_CLOSE'],157:['ATP_YEAR2022','WTA_YEAR2022'],163:['FFPIXEL_ES','FFPIXEL_JP'],181:['VALHALLA'],195:['TOULOUSE2025']}
