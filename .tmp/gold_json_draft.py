# -*- coding: utf-8 -*-
import json, io, sys

data = {
 "as_of": "2026-11-29",
 "drivers": [
  {
   "date": "2026-10-28",
   "title": "美联储按兵不动但保留加息选项，沃什宣布会议机制改革",
   "detail": "10月FOMC将联邦基金利率目标区间维持在3.75%-4.00%，但声明与发布会均保留进一步紧缩可能；新任主席沃什同期抛出“2027年10月会议专门讨论货币政策战略、不进行利率投票”的改革方案，政策路径不确定性上升。",
   "impact": "bear",
   "source": "证券时报/国际金融报",
   "url": "https://stcn.com/article/detail/4335332.html"
  },
  {
   "date": "2026-11-10",
   "title": "10月CPI全面超预期，核心通胀连续3个月0.3%",
   "detail": "10月CPI环比+0.4%（预期0.3%），核心CPI环比+0.3%（预期0.2%），同比升至4.0%（前值3.7%）。住房、食品、医疗服务、汽车保险同步上行，能源拉动减弱而核心服务黏性未改，为联储转鹰提供了基本面依据。",
   "impact": "bear",
   "source": "证券时报（引美国劳工部数据）/中国黄金报",
   "url": "https://epaper.gold.org.cn/h5/html5/2026-11/17/content_153639_4023172.htm"
  },
  {
   "date": "2026-11-12",
   "title": "联储官员密集放鹰，市场开始定价“三连加”",
   "detail": "戴利称需进一步收紧、哈玛克主张回到限制性区间、古尔斯比称通胀“处于危险时刻”；沃勒此前设定“核心CPI环比≥0.3%即应考虑加息50bp”的触发条件且被触及。市场由计价12月加息扩至12月/次年1月/3月各25bp，联邦基金利率目标区间或升至4.5%-4.75%上方。",
   "impact": "bear",
   "source": "中国黄金报（中泰期货 史家亮）",
   "url": "https://epaper.gold.org.cn/h5/html5/2026-11/17/content_153639_4023172.htm"
  },
  {
   "date": "2026-11-18",
   "title": "10月FOMC会议纪要：几乎所有委员认为还需进一步加息",
   "detail": "纪要显示委员会内部对继续紧缩形成高度共识，仅有节奏分歧。此前10月会议后金融状况已收紧约50bp，其中股票贡献+42bp、长端利率-9bp，联储视之为“政策正在起作用”。",
   "impact": "bear",
   "source": "华尔街见闻（高盛《宏观路线图》报道）",
   "url": "https://www.163.com/dy/article/LCTADRIA05198NMR.html"
  },
  {
   "date": "2026-11-19",
   "title": "金价连破3800/3700/3600三道关口，进入技术性抛售",
   "detail": "10/23失守4000、11/12失守3900、11/18失守3800、11/19失守3700、11/20盘中下探3502并创14个月新低。COMEX主力自11/17的3867.50跌至11/19的3621.70，两个交易日再挫6.35%，止损与多头平仓放大跌幅。",
   "impact": "bear",
   "source": "中国黄金报/Arc Research（CFTC数据解读）",
   "url": "https://www.getarcresearch.com/commodities/gold/cot/2026-11-20"
  },
  {
   "date": "2026-11-25",
   "title": "Q3 GDP上修至4.3%、10月PCE 3.8%，强劲增长+高通胀组合",
   "detail": "美国Q3 GDP环比年化上修至4.3%（预估3.4%-3.6%），10月PCE同比3.8%（前值3.7%）、核心PCE 3.3%。增长与通胀同时偏强，强化“联储无需顾忌增长”的加息叙事，实际利率与美元同涨。",
   "impact": "bear",
   "source": "环球网（网易转载）/CafeF-Kitco",
   "url": "https://www.163.com/dy/article/LCQL8FVH0514R9OJ.html"
  },
  {
   "date": "2026-11-25",
   "title": "美元指数升至22个月高位（约104）",
   "detail": "美元在本周早些时候冲上22个月高点后于11/25-11/27涨势放缓。美元强势从计价效应与资金流两个渠道压制金价，也是11月下旬金价与美股同跌的重要背景。",
   "impact": "bear",
   "source": "环球网（网易转载）",
   "url": "https://www.163.com/dy/article/LCQL8FVH0514R9OJ.html"
  },
  {
   "date": "2026-11-25",
   "title": "美国拟对14个贸易伙伴加征新关税（含瑞士），贸易风险溢价回归",
   "detail": "11/25白宫宣布提案，拟对中国、欧盟、印度、日本、韩国、瑞士、中国台湾、越南等14个经济体加征新进口关税，以应对“海外工业产能过剩”。此举发生在2026年2月最高法院推翻IEEPA关税授权之后，改用301条款等替代工具。瑞士为全球黄金精炼中心，清单是否覆盖贵金属尚未明确。",
   "impact": "bull",
   "source": "VOV World/韩国对外经济政策研究院(KIEP)",
   "url": "https://vov.vn/zh-CN/xinwen/meiguonidui14gemaoyihuobanjiazhengxinjinkouguanshui-2483280.vov"
  },
  {
   "date": "2026-11-25",
   "title": "全球资产同步去杠杆：黄金因“最易变现”被优先抛售",
   "detail": "AI股、加密资产、房地产、大宗商品与黄金同期下跌，比特币跌至约5.98万美元。对冲基金在保证金压力下抛售盈利且流动性最好的资产；10月约140亿美元流出美国黄金ETF，管理基金减仓约22吨。10月现货金跌6.79%、期货跌7.21%，为连续第二个月下跌。",
   "impact": "bear",
   "source": "东方财富（桂浩明）/Felix Prehn 研究/经济日报",
   "url": "https://finance.eastmoney.com/a/202611273941988052.html"
  },
  {
   "date": "2026-11-25",
   "title": "盘中触及3,426.64美元（2025年8月以来最低）后V型反转",
   "detail": "11/25现货金盘中一度下探3,426美元附近，随后收复并收涨约0.8%至3,583美元。触发因素为美股尤其是AI板块抛售趋稳、美元涨势暂歇，前期因流动性压力被迫卖金的投资者回补。",
   "impact": "bull",
   "source": "CafeF/Kitco（越南商品市场网转载）",
   "url": "https://www.thitruonghanghoa.com/tin-tuc/gia-vang-hoi-phuc-tu-day-quy-lon-nhat-the-gioi-hanh-dong-gi-366922.html"
  },
  {
   "date": "2026-11-27",
   "title": "现货金单日大涨约3%，COMEX 12月合约涨3.9%破3,700",
   "detail": "欧盘时段现货黄金一度涨约3%至3,673美元，12月交割COMEX期金盘中涨幅达3.9%、突破3,700。白银、铂金、钯金同步反弹；SPDR黄金ETF在连续5日净卖出21.37吨后于11/25转为净买入0.57吨。",
   "impact": "bull",
   "source": "环球网（网易转载）/金十数据/越南商品市场网",
   "url": "https://www.163.com/dy/article/LCQL8FVH0514R9OJ.html"
  },
  {
   "date": "2026-11-03",
   "title": "WGC三季度报告：央行购金321吨、ETF流入211吨，结构性买盘仍在",
   "detail": "三季度全球黄金总需求1369吨（同比-1%），季均价4262美元；央行净购321吨（同比+42%），创2024Q4以来单季新高，年初至今675吨（同比+6%）；实物ETF净流入211吨，总持仓升至4256吨的历史新高。高金价压制金饰需求（-17%至313吨），但金条金币仅-19%、中国逆势+7%。",
   "impact": "bull",
   "source": "世界黄金协会《全球黄金需求趋势》2026Q3/经济观察网（新华财经）",
   "url": "https://m.eeo.com.cn/2026/1103/1082947.shtml"
  },
  {
   "date": "2026-11-07",
   "title": "中国央行10月增持83万盎司，连续第24个月购金",
   "detail": "10月末黄金储备7830万盎司，环比+83万盎司（约25.8吨），为2024年11月重启购金以来最大单月增幅；储备约2435吨，占外储比重仍显著低于全球均值。同期外汇储备3.4052万亿美元。",
   "impact": "bull",
   "source": "经济日报/中国基金报（新浪财经转载）",
   "url": "https://finance.sina.com.cn/jjxw/2026-11-07/doc-inixwthh5071257.shtml"
  },
  {
   "date": "2026-11-28",
   "title": "香港将于2027年一季度启用“黄金中央清算系统”",
   "detail": "香港宣布明年首季正式启用黄金中央清算系统，旨在提升亚洲时区实物交割与定价基础设施。叠加中国、印度实物需求，构成中长期“去美元化+亚洲定价权”的结构性支撑。",
   "impact": "bull",
   "source": "财联社",
   "url": "https://www.163.com/dy/article/LCRQDJJN05198CJN.html"
  }
 ],
 "calendar": [
  {
   "date": "2026-11-29",
   "time_cst": "待定",
   "event": "OPEC+ 部长级会议",
   "consensus": "市场关注产量政策与成员国配额；布伦特约94美元、WTI约83美元",
   "importance": 3,
   "bias": "油价上行→通胀预期升→加息压力增，方向偏空；但地缘溢价本身利多避险",
   "confirmed": True,
   "note": "通过“油价—通胀—联储”链条间接作用于金价；中东（美伊）局势导致的霍尔木兹通行受阻是2026年油价高企主因"
  },
  {
   "date": "2026-12-01",
   "time_cst": "23:00",
   "event": "美国11月ISM制造业PMI；10月JOLTS职位空缺",
   "consensus": "未获取具体市场预期值",
   "importance": 3,
   "bias": "弱数据利多金价（削弱加息必要性）",
   "confirmed": True,
   "note": "JOLTS为10月数据（11月报告期错位，因2025年停摆造成的数据缺口尚未完全修复）"
  },
  {
   "date": "2026-12-02",
   "time_cst": "21:15",
   "event": "美国11月ADP就业",
   "consensus": "未获取",
   "importance": 2,
   "bias": "弱数据利多",
   "confirmed": True,
   "note": "ADP对非农的领先性近年下降，主要看方向是否与9万人的非农预期一致"
  },
  {
   "date": "2026-12-03",
   "time_cst": "21:30",
   "event": "美国当周初请失业金人数；11月ISM服务业PMI（23:00）",
   "consensus": "未获取",
   "importance": 3,
   "bias": "弱数据利多",
   "confirmed": True,
   "note": "服务业PMI中的价格分项对通胀黏性判断更关键"
  },
  {
   "date": "2026-12-04",
   "time_cst": "21:30",
   "event": "美国11月非农就业报告（含失业率、时薪）",
   "consensus": "新增非农+9.0万人（10月+16.5万），失业率维持4.1%（LSEG调查）",
   "importance": 5,
   "bias": "弱数据利多；若再度超预期则强化加息、压制金价",
   "confirmed": True,
   "note": "12月8-9日FOMC前最重要的就业数据。同日还有12月密歇根大学消费者信心初值（含通胀预期分项，23:00）"
  },
  {
   "date": "2026-12-10",
   "time_cst": "03:00",
   "event": "FOMC利率决议 + 经济预测摘要（SEP/点阵图）+ 沃什新闻发布会（03:30）",
   "consensus": "加息25bp至4.00%-4.25%（会前利率期货定价概率>95%）",
   "importance": 5,
   "bias": "落地25bp且措辞温和→利空出尽反弹；50bp或强鹰→新一轮下行",
   "confirmed": True,
   "note": "会议为12月8-9日（美国时间），决议于北京时间12月10日凌晨公布。本次会议带SEP（点阵图），是观察2027年加息路径的关键。高盛基准预期12月+25bp、2027年3月第三次加息"
  },
  {
   "date": "2026-12-10",
   "time_cst": "21:30",
   "event": "美国11月CPI",
   "consensus": "未获取；10月同比4.0%、核心环比0.3%",
   "importance": 5,
   "bias": "核心环比≥0.3%→强化加息，利空；≤0.2%→利多",
   "confirmed": True,
   "note": "日期取自高盛报告转述的BLS日程（“11月CPI将于12月10日公布，即FOMC会议次日”）。委员会将在“盲飞”状态下进入12月会议，故该数据对1月会议定价影响更大。BLS官网本次抓取被403拒绝，未能二次核验"
  },
  {
   "date": "2026-12-11",
   "time_cst": "待定",
   "event": "美国政府拨款法案到期（停摆风险窗口）",
   "consensus": "未获取",
   "importance": 3,
   "bias": "停摆→政治不确定性溢价上升，利多金价",
   "confirmed": True,
   "note": "中国黄金报列为2026年剩余时间四大变量之一。中期选举后民主党掌控国会，白宫立法空间受限，2027年债务上限与停摆风险上升"
  },
  {
   "date": "2026-12-23",
   "time_cst": "21:30",
   "event": "美国11月PCE物价指数（个人收入与支出）；Q3 GDP第三次估算",
   "consensus": "未获取；10月PCE同比3.8%、核心3.3%",
   "importance": 4,
   "bias": "核心PCE超预期→利空",
   "confirmed": True,
   "note": "BEA官方日程确认（Personal Income and Outlays, November 2026, Dec 23 8:30 AM ET）"
  },
  {
   "date": "2027-01-03",
   "time_cst": "待定",
   "event": "美国新一届国会就职（中期选举后）",
   "consensus": "民主党掌控国会；财政扩张受限预期",
   "importance": 2,
   "bias": "财政约束→长端利率下行预期，中期利多",
   "confirmed": True,
   "note": "中国黄金报：新国会2027年1月3日正式履职，此前对地缘与财政的实质约束有限"
  },
  {
   "date": "2027-01-08",
   "time_cst": "21:30",
   "event": "美国12月非农就业报告",
   "consensus": "未获取",
   "importance": 5,
   "bias": "弱数据利多",
   "confirmed": False,
   "note": "按“月度第一个周五”惯例推算，未从BLS官方日程核实（官网403）；若遇节假日可能顺延"
  },
  {
   "date": "2027-01-13",
   "time_cst": "21:30",
   "event": "美国12月CPI",
   "consensus": "未获取",
   "importance": 5,
   "bias": "核心环比回落→利多",
   "confirmed": False,
   "note": "按BLS惯例（次月中旬）推算，未官方核实；为1月26-27日FOMC前最关键通胀数据"
  },
  {
   "date": "2027-01-28",
   "time_cst": "03:00",
   "event": "FOMC利率决议（1月26-27日会议）",
   "consensus": "未获取；市场此前定价1月可能再加25bp（德银基准：12月、1月、3月各25bp）",
   "importance": 5,
   "bias": "中性偏空（若延续加息）",
   "confirmed": True,
   "note": "日期来自美联储官方2027年暂定日程（2026-11-12公布）。注意：2027年10月26-27日会议不进行利率投票、不发声明，全年利率决议由8次减为7次；2027年日程亦未再标注3/6/9月的SEP"
  },
  {
   "date": "2027-01-29",
   "time_cst": "21:30",
   "event": "美国12月PCE物价指数",
   "consensus": "未获取",
   "importance": 4,
   "bias": "核心PCE超预期→利空",
   "confirmed": False,
   "note": "按BEA月末惯例推算，未官方核实"
  }
 ],
 "forecasts": [
  {
   "institution": "高盛 Goldman Sachs",
   "target": "2026年底 4,150；2027年底 4,650；2028年底 5,600",
   "horizon": "2026年底 / 2027年底 / 2028年底",
   "published": "2026-11-17（本月第二次下调；2027年底由4,800下调至4,650）",
   "stance": "中性",
   "url": "https://www.sohu.com/a/1102806384_120988576"
  },
  {
   "institution": "瑞银 UBS",
   "target": "2026年12月 4,500（由4,600下调）；2027年9月 5,400",
   "horizon": "2026年末 / 2027年9月",
   "published": "2026-11-27（年末目标下调）；2027年9月目标为此前设定",
   "stance": "看多",
   "url": "https://news.qq.com/rain/a/20261127A0CMKY00"
  },
  {
   "institution": "摩根大通 JPMorgan",
   "target": "2026年Q4 均价 4,500",
   "horizon": "2026年Q4",
   "published": "2026-11-06（金投网汇总口径，原始报告日期或更早）",
   "stance": "中性",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "花旗 Citi",
   "target": "3个月 4,500",
   "horizon": "3个月",
   "published": "2026-11-06（金投网汇总口径）",
   "stance": "中性",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "美国银行 BofA",
   "target": "2026年Q4 约 4,000（主流机构中最谨慎）",
   "horizon": "2026年Q4",
   "published": "2026-11-06（金投网汇总口径）",
   "stance": "看空",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "摩根士丹利 Morgan Stanley",
   "target": "2027年Q2 5,000",
   "horizon": "2027年Q2",
   "published": "2026-11-06（金投网汇总口径）",
   "stance": "看多",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "德意志银行 Deutsche Bank",
   "target": "4,500-4,650",
   "horizon": "未明确（中期）",
   "published": "2026-11-06（金投网汇总口径）",
   "stance": "中性",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "渣打银行 Standard Chartered",
   "target": "12个月 4,700-5,000",
   "horizon": "12个月",
   "published": "2026-11-06（金投网汇总口径）",
   "stance": "看多",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "澳新银行 ANZ",
   "target": "2027年 4,800",
   "horizon": "2027年",
   "published": "2026-11-17（上证报报道引用）",
   "stance": "看多",
   "url": "https://www.sohu.com/a/1102806384_120988576"
  },
  {
   "institution": "世界黄金协会 WGC",
   "target": "不给点位目标。年度央行调研：89%储备管理者预期未来12个月全球央行继续增持，45%计划自身增持（创纪录）；Q3报告称年底前多空因素“大致均衡”",
   "horizon": "未来12个月 / 2027年",
   "published": "2026-06-16（年度央行调研）；2026-11-03（Q3需求趋势）",
   "stance": "中性",
   "url": "https://dttc.sggp.org.vn/wgc-cac-to-chuc-se-manh-tay-gom-vang-trong-nam-2027-post134847.html"
  },
  {
   "institution": "路透调查（30位分析师）",
   "target": "2026年均价共识中值 4,495",
   "horizon": "2026年均价",
   "published": "2026-11-06（金投网引用）",
   "stance": "中性",
   "url": "https://news.10jqka.com.cn/20261106/c681561458.shtml"
  },
  {
   "institution": "中信建投证券",
   "target": "2027年不设单一点位：判断实际利率上行空间有限、金价中枢“震荡上行”，央行购金抬升底部但难驱动单边大涨",
   "horizon": "2027年全年",
   "published": "2026-11-17（2027年黄金投资展望，上证报引用）",
   "stance": "中性",
   "url": "https://www.sohu.com/a/1102806384_120988576"
  }
 ],
 "flows": {
  "gld_tonnes": "1,027.88 公吨（2026-11-27 持仓，金十数据 11-28 发布；与前一日持平）",
  "gld_note": "11/18-11/24 连续5个交易日净卖出合计 21.37 吨，持仓由约1,048吨降至约1,027吨；11/25 净买入 0.57 吨，为 11/17 以来首次净流入；11/27 持平于 1,027.88 吨。更长时间维度看，2026Q3 全球实物黄金ETF净流入211吨、总持仓升至4,256吨历史新高，但10月约140亿美元流出美国黄金ETF，11月下旬仍在净流出，呈现“季度强、月度弱”的分化。",
  "cb_buying": "WGC 2026Q3：各央行及其他官方机构净增 321 吨（同比+42%），创2024Q4以来单季新高；2026年初至今累计 675 吨（同比+6%）。中国央行 10 月末黄金储备 7,830 万盎司，环比 +83 万盎司（约25.8吨），连续第 24 个月增持，为 2024 年 11 月重启购金以来最大单月增幅，储备约 2,435 吨。高盛估算全球央行 2026-2027 年平均购金约 60 吨/月（2022年前约17吨/月），其季调后3个月追踪显示当前约 85 吨/月。",
  "cot": "CFTC 黄金（COMEX，futures only）截至 2026-11-17（11-20 发布）：管理基金净多 102,942 手（周环比 -9,399；多头 121,994 / 空头 19,052）；大型投机者合计净多 166,132 手（-23,975），处 3 年区间第 16 百分位；商业头寸合计净空 -193,750 手（空头回补 23,772）；总持仓 407,834 手（+3,109）。管理基金净多已接近10月27日的105,562手与8月末144,747手峰值下方。注：11-24 当周报告因感恩节顺延，截至 11-29 未获取。",
  "source": "金十数据 https://flash.jin10.com/detail/20261128081829946800 ;世界黄金协会Q3报告 https://m.eeo.com.cn/2026/1103/1082947.shtml ;中国央行/经济日报 https://finance.sina.com.cn/jjxw/2026-11-07/doc-inixwthh5071257.shtml ;CFTC COT（Arc Research 整理）https://www.getarcresearch.com/commodities/gold/cot/2026-11-20 ;SPDR流向（CafeF/Kitco）https://www.thitruonghanghoa.com/tin-tuc/gia-vang-hoi-phuc-tu-day-quy-lon-nhat-the-gioi-hanh-dong-gi-366922.html"
 },
 "rumors": [
  {
   "claim": "中国正通过大规模进口黄金刻意压低逾1万亿美元的贸易顺差，以缓和与欧美的贸易摩擦（彭博社及前美国财政部官员 Brad Setser 提出）。",
   "source": "彭博社 / Brad Setser（美国外交关系协会）转述，网易号自媒体整理",
   "url": "https://www.163.com/dy/article/LCPJK61M0556BT27_pdya11y.html",
   "confidence": "C",
   "if_true": "意味着官方及准官方渠道的实物需求被系统性低估，央行真实购金规模远超公布的129吨/年，将显著抬升长期价格底部并削弱美元储备需求。",
   "verify": "①对比海关总署月度黄金进口额（1-10月2,092亿美元）与央行月度储备变动（1-10月仅约129吨）；②查上金所交割量与SGE出库数据；③看商业银行黄金进口配额与进口盈亏（内外价差）；④若为“藏金于民”，应体现在金条金币消费（前三季度444.576吨，+26.26%）而非官方储备。目前证据更支持“居民+机构购金”而非“政策性压顺差”。"
  },
  {
   "claim": "美国11月25日拟对14个贸易伙伴（含全球黄金精炼中心瑞士）加征的新关税，可能覆盖黄金及贵金属精炼贸易，从而冲击瑞士—美国实物金流。",
   "source": "白宫提案（VOV/KIEP 报道）+ 市场推演",
   "url": "https://vov.vn/zh-CN/xinwen/meiguonidui14gemaoyihuobanjiazhengxinjinkouguanshui-2483280.vov",
   "confidence": "B",
   "if_true": "重演2025年“伦敦—纽约搬库”：COMEX库存上升、美国相对全球溢价扩大、EFP价差走阔，短期推升美盘金价并加剧区域价差，但中期对全球定价影响有限。",
   "verify": "①USTR 301 调查清单与《联邦公报》细则是否列明HS 7108；②COMEX库存与EFP价差；③瑞士贵金属精炼协会/瑞士联邦经济总局表态；④注意2025年9月5日行政令已明确“投资用途进口黄金豁免”，若延续则该传闻影响有限。"
  },
  {
   "claim": "沃什将逐步取消季度经济预测摘要（SEP）与利率点阵图，弱化前瞻指引。",
   "source": "路透社/彭博社报道 + 美联储2027年日程变化（市场解读）",
   "url": "https://stcn.com/article/detail/4335332.html",
   "confidence": "B",
   "if_true": "政策路径可读性下降，利率波动率与期限溢价上升，黄金作为“政策不确定性对冲”的风险溢价系统性抬升；同时点阵图缺位会削弱“预期加息终点”的锚，金价对单次数据的敏感度上升。",
   "verify": "①12月9日会议是否照常发布SEP（本次会议日程仍带*号，应会发布）；②美联储理事会后续声明与沃什讲话；③2027年3月会议是否发布SEP。注意：2027年官方日程确已不再标注3/6/9月的SEP，属已确认事实；“彻底取消”仍属推测。"
  },
  {
   "claim": "土耳其央行以约50吨黄金进行掉期融资（而非直接抛售），是其对金价施加卖压的主因之一。",
   "source": "Felix Prehn 研究（引市场分析），非央行官方披露",
   "url": "https://felixprehn.com/writing/felix-prehn-gold-sell-off-structural-analysis",
   "confidence": "B",
   "if_true": "若为掉期而非抛售，则这部分黄金未真正离开官方储备，市场高估了“央行抛售”的利空；一旦掉期到期赎回，反而构成边际买盘。若实为抛售，则央行的“结构性买盘”叙事被削弱。",
   "verify": "①IMF IFS 月度储备数据中土耳其黄金储备变动；②土耳其央行周度资产负债表与掉期拍卖公告；③BIS/伦敦金库流向数据；④关注里拉与能源进口账单压力，判断其融资动机是否持续。"
  },
  {
   "claim": "中国允许保险资金按总资产1%配置黄金，将带来可观的增量需求。",
   "source": "UBS 观点 / Felix Prehn 研究转述（监管文件未直接获取）",
   "url": "https://felixprehn.com/writing/felix-prehn-gold-sell-off-structural-analysis",
   "confidence": "B",
   "if_true": "以中国保险业总资产规模计，1%上限对应千亿元人民币级别的潜在配置，且目前“尚未充分配置”，属于尚未释放的慢变量买盘，利好上海金溢价与中长期金价。",
   "verify": "①国家金融监督管理总局关于保险资金投资黄金的正式文件与实施细则；②上市险企年报/半年报的黄金持仓披露；③上金所机构会员成交结构；④上海金对伦敦金溢价（当前Au(T+D) 780.14元/克）是否持续走阔。"
  }
 ],
 "data_quality_note": "【已实际检索到的年份】本次检索确实命中了大量2026年资料，包括2026-11-03 WGC三季度报告、2026-11-07中国央行10月储备、2026-11-10美国10月CPI、2026-11-17高盛下调预测、2026-11-20 CFTC持仓、2026-11-25美国Q3 GDP与10月PCE、2026-11-27金价反弹、2026-11-29高盛《宏观路线图》与财联社下周看点、2026-11-12美联储2027年FOMC日程公告。并非只有2025年或更早资料。\n\n【必须先说明的重大体制变化，与请求中的隐含假设不同】2026年是“加息年”而非降息年：美联储主席已由鲍威尔换成凯文·沃什（Kevin Warsh，2026年5月获参议院确认、鲍威尔任临时主席至其宣誓就职），10月28日会议维持3.75%-4.00%并保留紧缩，市场对12月8-9日会议加息25bp的定价>95%，高盛/德银基准为12月+25bp、2027年1月或3月再一次。因此“鲍威尔讲话”已不再是金价的核心事件，请把日历中的鲍威尔项替换为沃什（12月9日会后新闻发布会为最近一次）。实际利率2.73%、10年期4.85%正是这一轮紧缩的结果，与金价从5,596跌至3,426再反弹至3,654的路径自洽。\n\n【没找到/未能核实的数字与日期】(1) BLS官网(bls.gov)两次抓取均返回403 Access Denied，12月10日CPI日期来自高盛报告转述而非官方日程；2027年1月的非农(1/8)、CPI(1/13)、PCE(1/29)三个日期是按惯例推算，已标 confirmed:false，请勿当作已核实。(2) CFTC 11月24日当周报告因感恩节顺延，截至11/29未获取，仓位数据最新为11月17日。(3) WGC《2027年黄金市场展望》通常12月中旬发布，截至11/29尚未发布；文中WGC观点来自2026Q3需求报告与其6月年度央行调研。(4) 各投行2027年目标价（JPM/Citi/BofA/MS/DB/渣打/ANZ）来自11月6日金投网汇总稿，未能逐一读到原始报告，原始发布日期可能早于11月6日，已在该行标注。(5) 12月1-3日ADP、ISM、JOLTS的市场预期具体数值未获取，仅确认了日程。(6) 抓取失败：cnr.cn（编码乱码）、大河财立方（JS渲染空白）、同花顺资金流向（401）、BLS（403）、livemint（域名解析异常）、腾讯新闻瑞银文（正文被截断，仅标题可用）。\n\n【存在冲突、我做了取舍的地方】(1) 10月CPI同比：中国黄金报(11/17)称因2025年10月政府停摆导致统计中断、本次未公布同比读数；证券时报/国际金融报(11/12-13)称同比升至4.0%(前值3.7%)。我采用4.0%并在driver中标注，但请视为有争议。(2) 10月单月跌幅：经济日报口径现货-6.79%、期货-7.21%；另有分析称“13年最差单月、跌12%”。两者不一致，我采用前者，未采用12%。(3) 我曾引用“10月约140亿美元流出美国黄金ETF、管理基金减仓约22吨”，该数据来自Felix Prehn对市场的综述，非WGC/CFTC原始口径，属二手估算。\n\n【推测成分】drivers中的“impact”评级、calendar中的“bias”、以及rumors的“if_true”均为基于公开信息的分析判断，不是原始数据。金价的盘中细节（3,426.64、3,673、3,867.50、3,621.70）来自媒体转述，未与交易所原始行情逐笔校验；已与你提供的确认事实（现价3,654、52周区间3,426.64-5,596.33、回撤约32%、金银比约83）保持一致，未出现矛盾。金银比按XAU 3,654.04 / XAG 43.73 ≈ 83.6，与你给的“约83”相符。"
}

out = json.dumps(data, ensure_ascii=False, indent=2)
with io.open("/Users/lee/AI project/Gold Analysis/.tmp/gold_forward.json", "w", encoding="utf-8") as f:
    f.write(out)
print("bytes:", len(out.encode("utf-8")))
print("drivers:", len(data["drivers"]), "calendar:", len(data["calendar"]), "forecasts:", len(data["forecasts"]), "rumors:", len(data["rumors"]))
# re-parse to prove validity
json.loads(out)
print("JSON valid")
# check required keys
req = {"as_of","drivers","calendar","forecasts","flows","rumors","data_quality_note"}
print("keys ok:", set(data.keys()) == req)
for d in data["drivers"]:
    assert set(d.keys()) == {"date","title","detail","impact","source","url"}, d
    assert d["impact"] in ("bull","bear","neutral")
for c in data["calendar"]:
    assert set(c.keys()) == {"date","time_cst","event","consensus","importance","bias","confirmed","note"}, c
    assert c["importance"] in range(1,6)
for f in data["forecasts"]:
    assert set(f.keys()) == {"institution","target","horizon","published","stance","url"}, f
    assert f["stance"] in ("看多","中性","看空"), f["stance"]
assert set(data["flows"].keys()) == {"gld_tonnes","gld_note","cb_buying","cot","source"}
for r in data["rumors"]:
    assert set(r.keys()) == {"claim","source","url","confidence","if_true","verify"}, r
    assert r["confidence"] in ("A","B","C")
print("schema checks passed")
