"""倍迪瑞 B 端热点分析：双轨、行业×气味场景、反差角度与标题三审。

口径依据：2026-12-25/26 Antigravity 会话及当前 bdr 运营规则。
- A 轨热点：政策 / 管理 / 新规、监管行动 / 检查通报 / 突发事件、行业经营场景。
- B 轨时令：当前季节、天气、温度、节日、假日里的 B 端经营刚需观察题；只作方向，
  不是新闻事实，不替代搜一搜 / 问一问验证和原文核验。
- 每一条都先问“常规切法是什么”，再找“情理之中、预料之外”的反差。
- 标题三审：业态对象明晰、有实质信息增量、自带转发动力；标题是全文第一句，开头第二句
  直接进入现场，不铺背景。B 端专业审慎：不编数据、不承诺根治、不报产品用量。

本模块所有判断都是编辑辅助初判，不冒充官方评分，也不把搜索标题当事实。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    SH = ZoneInfo("Asia/Shanghai")
except Exception:  # pragma: no cover
    SH = timezone(timedelta(hours=8))


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I)


# 行业按“命中标题优先、越具体越前”排列；generic 只作兜底。
INDUSTRIES: list[dict] = [
    {
        "key": "school",
        "label": "学校 / 托育",
        "re": _rx(r"学校|校园|幼儿园|托育|培训机构|教室|宿舍|学院|中小学|小学|中学|大学"),
        "scene": "教室、宿舍、食堂与卫生间",
        "conventional": "开学季或检查季，提醒学校多通风、做好清洁消毒。",
        "contrast": "教室有异味，问题不一定在课桌：长期封闭后的空调滤网、卫生间地漏与食堂排烟，才是更该先查的位置。",
        "title_move": "把“校园卫生检查”写成具体教室、宿舍或食堂的场景，别泛泛谈师生健康。",
        "verify": "先分清适用的是学校卫生标准 / 抽查要求，还是公共场所卫生规范；两套不能混写。",
    },
    {
        "key": "care",
        "label": "医院 / 养老与托育机构",
        "re": _rx(r"医院|卫生院|诊所|养老院|敬老院|福利院|月子中心|护理院|康复中心|医疗卫生机构|卫生院|托育"),
        "scene": "病房、诊室、走廊、卫生间与公共区域",
        "conventional": "医院、养老院要重视环境卫生，勤消毒、勤打扫。",
        "contrast": "消毒水也压不住的味道，可能来自卫生间地漏水封、布草潮气或空调回风；消毒只解决其中一层。",
        "title_move": "用“换了消毒剂仍有味”的具体现场，切到排水、回风与保洁流程，别写成泛健康提醒。",
        "verify": "医疗与养老场景专业审慎：不写医疗功效、不做疗效保证；核处罚 / 检查依据与适用规范。",
    },
    {
        "key": "factory",
        "label": "食品厂 / 车间仓储",
        "re": _rx(r"食品厂|食品加工|食品生产|工厂|车间|生产车间|仓库|仓储|冷库|中央厨房"),
        "scene": "车间、仓库、冷库、更衣室与排水沟",
        "conventional": "食品厂要做好车间卫生与消毒，防止细菌滋生。",
        "contrast": "车间霉味反复，不一定是清洁不到位：冷库结露、地漏返味和更衣室潮气，可能才是味源。",
        "title_move": "写成食品厂“气味异常=管理信号”的现场题，别只讲除味，也别夸大食品安全风险。",
        "verify": "核车间通风 / 排水形式、监管抽检或处罚事实；不编检测值，不把个别车间写成全行业。",
    },
    {
        "key": "hotel",
        "label": "酒店 / 宾馆客房",
        "re": _rx(r"酒店|宾馆|旅馆|招待所|客栈|住宿业|住宿场所|度假村|民宿|客房"),
        "scene": "客房、走廊、卫生间与布草间",
        "conventional": "酒店卫生不到位，客人闻到异味，提醒加强清洁和巡查。",
        "contrast": "客人闻到霉味，根子常在空调回风、卫生间地漏水封或地毯潮气；不是阿姨少擦了一遍。",
        "title_move": "别先写“酒店被罚”，先写客人闻到的那个味道从哪来，再把后果落到 B 端经营。",
        "verify": "核被处罚 / 被投诉主体、具体违法事实与适用条款；区分个别客房体验与系统性通风卫生问题。",
    },
    {
        "key": "ktv",
        "label": "KTV / 棋牌 / 娱乐场所",
        "re": _rx(r"KTV|ktv|歌厅|歌舞厅|棋牌室|棋牌房|茶楼|网吧|酒吧|夜总会|娱乐场所|足浴|洗浴"),
        "scene": "包间、棋牌房、走廊与卫生间",
        "conventional": "包间烟味重，呼吁大家少抽烟、开窗通风。",
        "contrast": "包间不是没开排气扇，而是补风不够、回风把烟味带回；贴了禁烟标识，不等于空气达标。",
        "title_move": "把“包间烟味散不掉”写成空气组织与禁烟管理问题，不写成对顾客的素质批评。",
        "verify": "核场所类型、包间通风形式、控烟规定与检查 / 处罚依据；不自行推算换气次数。",
    },
    {
        "key": "restaurant",
        "label": "餐饮 / 后厨",
        "re": _rx(r"餐饮|餐厅|饭店|餐馆|酒楼|食堂|后厨|厨房|烧烤|火锅|大排档|小吃店|油烟"),
        "scene": "后厨、前厅、排烟管道与隔油设施",
        "conventional": "餐饮油烟扰民，要求定期清洗油烟净化器、责令整改。",
        "contrast": "前厅能闻到油烟，不一定是净化器没开：补风不足、止回阀失效、管道积油，都会让烟味倒灌。",
        "title_move": "少写“油烟扰民”，多写“关了厨房门，前厅为什么还是一股味”。",
        "verify": "核油烟净化设施、清洗记录、排放标准与当地要求；油烟净化与室内补风分开谈。",
    },
    {
        "key": "beauty",
        "label": "美容美发 / 洗浴",
        "re": _rx(r"美容院|美容店|美发|理发店|桑拿|SPA|美甲|按摩店|艾灸"),
        "scene": "操作间、洗头区、足浴区与毛巾间",
        "conventional": "美容美发场所要做好毛巾、器具的清洁消毒。",
        "contrast": "洗头区一股潮味，未必是毛巾没洗：地漏返味、吊顶潮气与排风不足，会让“消毒了还是有味”。",
        "title_move": "从“客人闻到潮味”切到排风、排水与保洁流程，别把用品用具保洁硬写成空气稿。",
        "verify": "区分用品用具保洁与空间空气 / 异味问题；没有空气或异味事实就不要硬写。",
    },
    {
        "key": "office",
        "label": "写字楼 / 办公园区",
        "re": _rx(r"写字楼|办公楼|商务楼|园区|办公室|会议室|工位|企业总部|创业园"),
        "scene": "会议室、开放办公区与楼层卫生间",
        "conventional": "写字楼空气闷，建议多开窗、放绿植。",
        "contrast": "下午会议室犯困，不只是人多：CO₂ 累积、新风不足、地毯与卫生间返味叠加，才会让整层都不舒服。",
        "title_move": "从“员工嫌闷”这个可感知的现场，切到楼宇新风与分区排风。",
        "verify": "不把 CO₂ 浓度经验值直接当标准结论；核新风形式、人员密度与检测条件，不编实测数据。",
    },
    {
        "key": "venue",
        "label": "商场场馆 / 交通枢纽 / 旅游景区",
        "re": _rx(r"商场|购物中心|超市|影院|电影院|剧院|体育馆|游泳馆|场馆|地铁|车站|机场|服务区|政务大厅|公共厕所|公厕|会展中心|图书馆|博物馆|景区"),
        "scene": "厅堂、卫生间、候车区与服务区",
        "conventional": "假期客流大，提醒加强保洁和消毒。",
        "contrast": "客流一上来，先扛不住的往往不是保洁，而是卫生间排风与新风：味道排不出去，再勤拖地也压不住。",
        "title_move": "把“假期保障”落到一个具体空间（卫生间 / 候车厅 / 服务区）的气流组织。",
        "verify": "核客流、通风系统、卫生间异味 / 消毒记录与通报依据；不把游客吐槽当监管事实。",
    },
    {
        "key": "generic",
        "label": "公共场所（综合）",
        "re": _rx(r"公共场所|重点场所|人员密集场所|经营场所|服务场所|卫生监督"),
        "scene": "住宿、沐浴、游泳、文化娱乐等公共场所",
        "conventional": "公共场所卫生监督力度加大，经营者要重视卫生管理。",
        "contrast": "看到“卫生监督”别只想到查证照：通风、空气质量、控烟与公共用品用具，才是现场最容易被追问的部分。",
        "title_move": "综合政策必须找一个具体业态落地，否则只是政策搬运，不写。",
        "verify": "先确认文件具体适用哪几类场所、执行日期与条款，再选一个业态切；不能把综合通报写成所有场所都被查。",
    },
]

INDUSTRY_BY_KEY = {x["key"]: x for x in INDUSTRIES}


PAIN_THEMES: list[dict] = [
    {"key": "smoke", "label": "烟味 / 控烟", "re": _rx(r"烟味|二手烟|三手烟|控烟|禁烟|吸烟|烟具|电子烟|烟头|无烟")},
    {"key": "oilfume", "label": "油烟 / 排烟", "re": _rx(r"油烟|排烟|油烟净化|后厨排烟|串味")},
    {"key": "odor", "label": "异味 / 霉味 / 闷味", "re": _rx(r"异味|臭味|恶臭|返味|反味|霉味|潮味|闷味|哈味|怪味|氨味|臭气|地漏|回南天|发霉")},
    {"key": "air", "label": "空气质量 / 甲醛 / CO₂", "re": _rx(r"空气质量|甲醛|TVOC|CO2|二氧化碳|PM2\.5|颗粒物|菌落总数|新风量|可吸入|空气检测")},
    {"key": "ventilation", "label": "通风 / 空调 / 新风", "re": _rx(r"通风|新风|排风|换气|空调|风管|回风|净化|过滤网|冷却塔")},
    {"key": "hygiene", "label": "公共场所卫生 / 消毒", "re": _rx(r"卫生监督|卫生检测|卫生抽检|卫生检查|卫生管理|卫生质量|卫生许可|卫生处罚|卫生整治|卫生专项|公共卫生|消毒|保洁|清洁")},
]
PAIN_BY_KEY = {x["key"]: x for x in PAIN_THEMES}
STRONG_PAINS = {"smoke", "oilfume", "odor", "air"}


BD_SENSITIVE_RE = _rx(
    r"HIV|艾滋|试纸|敲诈|勒索|谣言|造谣|不雅|色情|强奸|猥亵|凶杀|命案|坠楼|跳楼|"
    r"身亡|死亡|遇难|失联|恐怖|袭击|爆炸|火灾|燃气爆炸|中毒|车祸|战争|冲突|总统|选举|"
    r"诺如|猴痘|新冠|疫情暴发"
)
BD_B2C_RE = _rx(
    r"家用|车载|租房|租客|房客|游客|住客|顾客|消费者|食客|情侣|亲子|带娃|网红|打卡|"
    r"住酒店|去酒店|酒店里|民宿里|测评|种草|体验|推荐|哪家好|价格|贵不贵|多少钱|值不值|团购|优惠|榜单|排行|必住|必吃|"
    r"空气净化器|家用空调|车载净化"
)
BD_NOISE_RE = _rx(
    r"招聘|招考|考试|招生|报名|培训课程|加盟|代理|招商|旺铺|店铺转让|"
    r"招标|投标|中标|采购|询价|磋商|比选|成交公告|项目公告|结果公告|需求公示|采购意向|项目公告|"
    r"攻略|指南针|旅游攻略|必去|必玩|好玩|打卡|探店|种草|测评|榜单|排行|"
    r"许可证|许可年审|办证|代办|报告办理|检测报告办理|第三方检测|"
    r"小妙招|窍门|技巧|方法|"
    r"卫生城市|卫生县城|卫生乡镇|卫生村|卫生创建|大扫除|爱卫|爱国卫生|环卫|保洁员|垃圾分类|文明城市|文明单位|健康城市|"
    r"世界无烟日|无烟日|控烟宣传|宣传周|宣传月|主题活动|志愿服务|义诊|讲座|进校园|进社区|"
    r"烟草专卖|卷烟|香烟销售|电子烟销售|戒烟门诊|戒烟方法|"
    r"调度会|推进会|部署会|工作会|专题会|座谈会|培训班|培训会|以会代训|实训|实景考核|应急演练|演练|宣传活动|宣传周|启动仪式|动员部署|主持并讲话|出席会议|调研督导|观摩会|现场会|"
    r"^\s*问[:：]|^\s*答[:：]|一问一答|政策问答|热点问答"
)
BD_HOLLOW_WORK_RE = _rx(r"护航|保障|筑牢|织密|守护|抓实|抓好|提升|加强|推进|联动")
BD_HARD_NEWS_RE = _rx(r"处罚|罚款|立案|查处|通报|曝光|约谈|责令|整改|关停|取缔|抽检|抽查|不合格|检出|超标|被罚|被查|新规|新标准|实施|施行|修订|印发|公布|范围|目录|清单|投诉|举报|检查|整治|行动")
BD_HEALTH_NOISE_RE = _rx(r"养生|保健|科普|疾病|预防|流感|疫苗|个人防护|食疗|健康知识|就医|就诊|传染病|疫情|病毒")
BD_PUBLIC_HEALTH_OK_RE = _rx(r"卫生监督|公共场所卫生|卫生检测|卫生抽检|卫生检查|卫生管理|卫生整治|卫生专项|防控联动|联防联控")

BD_SIGNAL_POLICY_RE = _rx(r"新规|新标准|规定|办法|条例|标准|规范|指南|通知|方案|意见|规划|细则|范围|目录|发布|出台|实施|修订|印发|公布|施行|量化分级|监督范围")
BD_SIGNAL_ENFORCE_RE = _rx(r"处罚|罚款|立案|查处|通报|曝光|约谈|责令|整改|关停|取缔|检查|抽检|抽查|督查|专项整治|专项行动|执法|双随机|投诉|举报|不合格|检出|超标|被罚|被查|整治|治理|督导|巡查|排查|监督")
BD_SIGNAL_ENFORCE_HARD_RE = _rx(r"处罚|罚款|立案|查处|责令|关停|取缔|整改|约谈|被罚|被查|抽检|抽查|不合格|检出|超标|通报|曝光|检查|整治|执法|巡查|排查")
BD_SIGNAL_INCIDENT_RE = _rx(r"突发|事件|被曝|曝出|调查|回应|舆情|引发关注")
BD_SIGNAL_INDUSTRY_RE = _rx(r"开业|关店|闭店|升级|改造|装修|新开|旺季|淡季|客流|涨价|降价|经营|营收|扩张|转型|生意|订单")
BD_SIGNAL_RE = _rx(
    r"新规|新标准|规定|办法|条例|标准|规范|指南|通知|方案|意见|规划|细则|范围|目录|发布|出台|实施|修订|印发|公布|施行|"
    r"量化分级|监督范围|处罚|罚款|立案|查处|通报|曝光|约谈|责令|整改|关停|取缔|检查|抽检|抽查|督查|专项整治|专项行动|执法|双随机|"
    r"投诉|举报|不合格|检出|超标|被罚|被查|整治|治理|督导|巡查|排查|监督|突发|事件|被曝|曝出|调查|回应|舆情|引发关注|"
    r"开业|关店|闭店|升级|改造|装修|新开|旺季|淡季|客流|涨价|降价|营收|扩张|转型|联动|护航|加强|推进|部署|启动"
)

TITLE_NEW_RE = _rx(r"\d|新规|新标准|实施|发布|修订|公布|施行|处罚|罚款|查处|立案|通报|曝光|抽检|抽查|检查|整治|不合格|范围|指南|办法|规范|标准|通知|方案|整改")
TITLE_CONTRAST_RE = _rx(r"为什么|竟然|反过来|未必|不一定|别再|先别|不是|只是|还有|竟|却|还|居然|其实|根子")

TITLE_AUDIT_NOTE = {
    "pass": "通过初判",
    "check": "需改写后复核",
    "risk": "有缺口，先别直接用",
}

SENSITIVE_TERMS: list[tuple[re.Pattern[str], str]] = [
    (_rx(r"最佳|最好|最强|最低价|最高级|第一品牌|全国第一|行业第一|排名第一|唯一|顶级|国家级|世界级"),
     "绝对化 / 排名用语：品牌文案不要照搬；引报道原话必须标来源，不能变成自家承诺。"),
    (_rx(r"根治|彻底解决|永久有效|100%|百分百|零风险|保证有效|永不复发"),
     "效果承诺：不能写；只写有依据的适用范围、条件与边界。"),
    (_rx(r"无毒|无害|无残留|无刺激|医用级|食品级"),
     "安全性断言：需检测报告与条件支撑，不能凭常识写。"),
    (_rx(r"杀菌率|抗菌率|除醛率|去除率|消毒率|灭活率"),
     "功效数据：必须核对检测机构、方法、工况与报告原文，不编数字、不类推。"),
    (_rx(r"治愈|疗效|预防疾病|增强免疫|治疗"),
     "医疗功效：禁用；医疗 / 养老场景尤其要守住边界。"),
]


def _hits(rows: list[dict], title: str, text: str) -> list[dict]:
    in_title = [r for r in rows if r["re"].search(title)]
    return in_title or [r for r in rows if r["re"].search(text)]


def pick_industry(title: str, text: str = "") -> tuple[dict, bool]:
    """返回行业与是否在标题点名。标题命中优先，其次摘要，最后兜底综合场所。"""
    for row in INDUSTRIES:
        if row["re"].search(title):
            return row, True
    for row in INDUSTRIES:
        if row["re"].search(text):
            return row, False
    return INDUSTRY_BY_KEY["generic"], False


def pick_pain(title: str, text: str = "") -> tuple[dict, list[dict]]:
    hits = _hits(PAIN_THEMES, title, text)
    if not hits:
        return PAIN_BY_KEY["hygiene"], []
    return hits[0], hits


def _default_signal(probe: dict | None) -> str:
    sig = (probe or {}).get("signal") or ""
    if sig in ("policy", "enforcement", "industry", "incident"):
        return sig
    group = (probe or {}).get("sourceGroup") or ""
    if "政策" in group:
        return "policy"
    if "监管" in group:
        return "enforcement"
    if "行业" in group:
        return "industry"
    return "policy"


def pick_signal(title: str, text: str = "", probe: dict | None = None) -> str:
    # 先看硬执法 / 检查动作；只有“卫生监督范围”“公布投诉电话”的标题归政策管理，
    # 不因出现“监督 / 投诉 / 举报”就被算成执法通报。
    if BD_SIGNAL_ENFORCE_HARD_RE.search(title):
        return "enforcement"
    if BD_SIGNAL_POLICY_RE.search(title):
        return "policy"
    if BD_SIGNAL_INCIDENT_RE.search(title):
        return "incident"
    if BD_SIGNAL_INDUSTRY_RE.search(title):
        return "industry"
    if BD_SIGNAL_ENFORCE_RE.search(title):
        return "enforcement"
    return _default_signal(probe)


SIGNAL_LABEL = {
    "policy": "政策 / 管理 / 新规",
    "enforcement": "监管行动 / 检查通报",
    "incident": "突发事件 / 舆情回应",
    "industry": "行业动态 / 经营场景",
    "seasonal": "时令 / 节点观察",
}


def _is_specific(industry: dict) -> bool:
    return industry.get("key") != "generic"


def _title_audit(title: str, industry: dict, title_has_industry: bool, signal: str) -> list[dict]:
    """B 端标题三审（Antigravity 2026-12-25 口径）：业态对象明晰、有实质信息增量、自带转发动力。

    只做可解释的初判；状态用 pass / check / risk，不冒充人工终审。
    """
    specific = _is_specific(industry)
    match = industry["re"].search(title)
    early = bool(match and match.start() <= 10)
    if title_has_industry and specific and early:
        a_state, a_note = "pass", f"标题前 10 字内点名具体业态「{industry['label']}」，目标读者能一眼对号入座。"
    elif title_has_industry and specific:
        a_state, a_note = "check", f"标题点名了具体业态「{industry['label']}」，但不在前 6–10 字；按 B 端三审应把业态主体前置，别只写“场所 / 包间”。"
    elif title_has_industry and not specific:
        a_state, a_note = "check", "标题停在“公共场所”综合层面；落地时必须选一个具体业态切，否则只是政策搬运。"
    else:
        a_state, a_note = "risk", "标题没点名具体业态；读者不知道这事和哪类场所、哪类经营者有关。"

    has_new = bool(TITLE_NEW_RE.search(title))
    if has_new and signal in ("policy", "enforcement", "incident"):
        b_state, b_note = "pass", "标题有具体新动作 / 数字或政策后果（实施、查处、抽检、处罚等），有实质信息增量；仍要核是否把旧闻包装成新事、是否夸大后果。"
    elif has_new:
        b_state, b_note = "check", "标题给了具体动作 / 数字，但还要补清楚对 B 端经营者意味着什么，避免停在行业动态表面。"
    else:
        b_state, b_note = "risk", "标题缺少新动作、新数字或明确变化，信息量不足；不能只靠“卫生监督 / 加强管理”这类泛词撑标题。"

    transfer_cue = _rx(r"罚款|处罚|被罚|降级|关停|停业|责令|整改|查处|新规|新标准|实施|施行|抽检|抽查|检查|通报|曝光|验收|旺季|翻房|客诉|投诉|成本|工期|截止|范围|名单").search(title)
    contrast = bool(TITLE_CONTRAST_RE.search(title))
    if transfer_cue and (contrast or re.search(r"\d", title)):
        c_state, c_note = "pass", "标题带具体代价 / 后果或可马上用的动作，老板有理由转给店长、合伙人或保洁主管；核对别夸大、别猎奇。"
    elif transfer_cue:
        c_state, c_note = "check", "标题已有代价或动作信息；再问一句：老板会不会随手转给店长 / 合伙人？缺“怕踩雷”或“马上能用”的明确理由就继续改。"
    elif contrast:
        c_state, c_note = "check", "标题有反差 / 疑问钩子，但还没落到 B 端经营者的具体代价或动作；转发动力仍偏弱。"
    else:
        c_state, c_note = "risk", "目前更像工作通知 / 通报；要让目标老板看到具体代价或马上能用的动作，否则他没理由点开或转发。"
    return [
        {"key": "clarity", "label": "业态对象明晰", "state": a_state, "note": a_note},
        {"key": "increment", "label": "有实质信息增量", "state": b_state, "note": b_note},
        {"key": "transfer", "label": "自带转发动力", "state": c_state, "note": c_note},
    ]


def _sensitive_hits(text: str) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for rx, advice in SENSITIVE_TERMS:
        for m in rx.finditer(text):
            term = m.group(0)
            if term in seen:
                continue
            seen.add(term)
            out.append({"term": term, "advice": advice})
    return out


def _must_verify(classification: dict) -> list[str]:
    signal = classification.get("signal")
    industry = classification.get("industryLabel") or "具体业态"
    if signal == "policy":
        first = "核原文：发布机关、文号、施行日期、适用范围与条款原文；不要把“公布范围 / 指南 / 监督重点”写成已经开展执法。"
    elif signal == "enforcement":
        first = "核处罚决定书 / 通报原文：被处罚主体、违法事实、依据条款、日期与金额；区分证照公示、用品用具保洁与空气 / 异味问题。"
    elif signal == "incident":
        first = "核一手通报与完整时间线：区分个别事件、监管回应与网络传言；不碰灾难伤痛，不把偶发事件写成行业普遍现象。"
    elif signal == "industry":
        first = "核经营动态的一手来源与数据口径：行业变化只作切入，不能替代监管事实、标准条款或检测依据。"
    else:
        first = "核原文与发布机关：确认是不是新闻事实；时令观察题没有新闻由头时，不能写成“已经发生”。"
    return [
        first,
        f"选一个具体业态落地（当前初判：{industry}）：读者是谁、他昨天在哪个位置闻到 / 查到什么、眼下要做什么动作。",
        classification.get("industryVerify") or "核适用标准、检测 / 验收口径与行业差异；学校、医院、养老、托育等场景先确认对应规范，别混用。",
        "原文、数据与标准齐了再写；不编检测数据、不承诺根治、不报产品用量，引用产品检测只提有报告且写清条件。",
    ]


def _next_actions(classification: dict) -> list[str]:
    return [
        classification["mustVerify"][0],
        "过 B 端标题三审：业态对象明晰（前 6–10 字点名具体行业 / 场景）→ 有实质信息增量（具体后果 / 反常识病根 / 硬动作）→ 自带转发动力（怕踩雷降级或拿去马上能用）；标题是全文第一句，开头第二句直接进现场，不先铺背景。",
        f"定反差角度：常规切法是“{classification.get('conventional', '')}”，不要照这个写；改写方向：{classification.get('contrast', '')}",
        f"改题方向（不是成稿标题）：{classification.get('titleDirection', '')}",
        "按 B 端专业审慎复核：先事实后判断，给动作和边界；不写 C 端测评 / 攻略，不碰灾难伤痛与敏感，不做弱者视角。",
    ]


def match_bd(title: str, summary: str = "") -> tuple[bool, str]:
    """倍迪瑞入口初筛：B 端业态 × 空间气味 / 空气 / 卫生问题 × 明确新动作。"""
    text = title + " " + summary
    if BD_SENSITIVE_RE.search(title):
        return False, "命中敏感 / 灾难伤痛 / 谣言类词，倍迪瑞不碰"
    if BD_NOISE_RE.search(title):
        return False, "命中招标采购 / C 端攻略 / 科普方法 / 证照代办 / 宣传通稿等非目标内容"
    if BD_B2C_RE.search(title) and not re.search(r"监管|处罚|罚款|立案|查处|通报|曝光|整治|检查|抽检|新规|标准|办法|通知|规定|公示|公布", title):
        return False, "C 端消费 / 体验 / 攻略视角，倍迪瑞只做 B 端"
    if BD_HEALTH_NOISE_RE.search(title) and not BD_PUBLIC_HEALTH_OK_RE.search(title):
        return False, "健康科普 / 个人防护类内容，不是 B 端空间空气卫生"
    if BD_HOLLOW_WORK_RE.search(title) and not BD_HARD_NEWS_RE.search(title):
        return False, "工作成效 / 护航保障类通稿，缺少具体监管动作、后果或 B 端可执行信息"
    industry, title_has_industry = pick_industry(title, text)
    pain, _pains = pick_pain(title, text)
    # 综合“公共场所”只在卫生监督 / 卫生管理语境下成立，避免泛政务新闻混入。
    if industry["key"] == "generic":
        if not re.search(r"公共场所|公共卫生|卫生监督|重点场所|人员密集场所", title):
            return False, "标题未落到具体 B 端业态，也不是公共场所卫生管理"
        if pain["key"] not in ("hygiene", "smoke", "air", "odor", "ventilation"):
            return False, "综合场所缺空间卫生 / 气味问题，不硬写"
    elif not title_has_industry and not industry["re"].search(text):
        return False, "未识别到 B 端场所或业态"
    if not re.search(r"卫生|消毒|净化|异味|臭味|恶臭|返味|反味|霉味|潮味|闷味|哈味|怪味|氨味|臭气|空气|甲醛|TVOC|CO2|二氧化碳|PM2\.5|油烟|排烟|烟味|二手烟|三手烟|控烟|禁烟|吸烟|电子烟|通风|新风|排风|换气|空调|风管|回风|过滤网|冷却塔|地漏", title):
        return False, "标题没有空间空气 / 异味 / 烟味 / 油烟 / 通风 / 卫生问题，不能硬写"
    if not BD_SIGNAL_RE.search(title):
        return False, "标题没有明确的政策 / 监管 / 事件 / 行业变化动作，只是旧闻或泛泛描述"
    if pain["key"] == "hygiene" and not re.search(r"卫生监督|公共场所卫生|卫生检测|卫生抽检|卫生检查|卫生管理|卫生质量|卫生处罚|卫生整治|卫生专项|消毒|保洁|清洁", title):
        return False, "未命中空间卫生 / 消毒问题"
    return True, f"命中 {industry['label']} × {pain['label']}，且有明确新动作"


def classify_bd(title: str, summary: str = "", probe: dict | None = None, now: datetime | None = None) -> dict:
    """倍迪瑞 A 轨线索的编辑辅助分析（行业×痛点、反差、标题三审、核验清单）。"""
    text = title + " " + summary
    industry, title_has_industry = pick_industry(title, text)
    pain, pain_hits = pick_pain(title, text)
    probe = probe or {}
    signal = pick_signal(title, text, probe)
    audit = _title_audit(title, industry, title_has_industry, signal)
    sensitive = _sensitive_hits(text)
    scene_clarity = "specific" if _is_specific(industry) and title_has_industry else ("generic" if industry["key"] == "generic" else "summary")
    contrast = industry["contrast"]
    if pain["key"] == "smoke" and industry["key"] not in ("ktv", "restaurant", "hotel"):
        contrast = f"公共场所烟味散不掉，不一定是没有贴禁烟标识：{industry['scene']}里的补风、排风与回风路径更该先查。"
    elif pain["key"] == "oilfume" and industry["key"] != "restaurant":
        contrast = f"闻到油烟，不一定只是后厨没开净化器：{industry['scene']}的补风与排烟路径也会把味带回来。"
    elif pain["key"] == "hygiene" and industry["key"] in ("generic", "venue"):
        contrast = f"看到卫生检查 / 通报别只想到查证照：{industry['scene']}的通风、气味、控烟与公共用品用具，才是现场更容易被追问的部分。"

    conventional = industry["conventional"]
    if signal == "policy":
        conventional = f"政策发布，转一段原文，提醒 {industry['label']} 重视卫生管理。"
    elif signal == "industry":
        conventional = f"{industry['label']}有新动态，顺着写行业回暖或经营变化。"

    title_direction = industry["title_move"]
    if signal == "policy":
        title_direction = f"不写“某文件发布”；写这份文件让{industry['label']}的哪一个具体动作变了 / 哪类现场会被追问。"
    elif signal == "industry":
        title_direction = f"不写“行业回暖 / 新店开业”；写{industry['scene']}里随之出现、老板不得不处理的那个气味 / 空气问题。"

    classification = {
        "track": "A",
        "trackLabel": "A 轨 · 政策 / 管理 / 事件",
        "trackTag": "A轨·热点",
        "signal": signal,
        "signalLabel": SIGNAL_LABEL.get(signal, SIGNAL_LABEL["policy"]),
        "industry": industry["key"],
        "industryLabel": industry["label"],
        "industryScene": industry["scene"],
        "industryVerify": industry["verify"],
        "titleHasIndustry": title_has_industry,
        "sceneClarity": scene_clarity,
        "pain": pain["key"],
        "painLabel": pain["label"],
        "pains": [p["key"] for p in pain_hits],
        "conventional": conventional,
        "contrast": contrast,
        "titleDirection": title_direction,
        "titleAudit": audit,
        "sensitiveHits": sensitive,
        "angleLead": "先定一个具体现场，再找“情理之中、预料之外”的反差：常规切法不讲，改写大家没看到的那一层。",
        "opening": f"标题是全文第一句，开头第二句直接进入{industry['scene']}的现场：谁、在什么位置、闻到 / 查到了什么；不先铺行业背景。",
        "riskNotes": [
            "B 端专业审慎：先事实后判断，不写成恐慌文、也不写成论文；不要弱者视角，不煽动对立。",
            "自动扫描只见标题 / 摘要：未打开原文、未核标准与检测数据，不能把初判当事实直接写稿。",
            f"标题三审初判：{audit[0]['label']}={audit[0]['state']} / {audit[1]['label']}={audit[1]['state']} / {audit[2]['label']}={audit[2]['state']}；最终以编辑改题复核为准。",
        ],
        "rulesVersion": "2026-12-30",
    }
    classification["mustVerify"] = _must_verify(classification)
    classification["nextActions"] = _next_actions(classification)
    return classification


# B 轨：时令 / 节点 / 经营刚需观察题。它们是选题方向，不是新闻事实。
SEASONAL_TEMPLATES: list[dict] = [
    {
        "key": "winter-hotel",
        "months": {11, 12, 1, 2, 3},
        "window": "11–3 月 · 供暖 / 寒潮季",
        "industry": "hotel",
        "pain": "odor",
        "title": "暖气一开，酒店客房的闷味为什么更明显？",
        "why_now": "供暖、寒潮与门窗紧闭叠加，客房回风、地毯潮气与卫生间地漏水封更容易被放大。",
        "conventional": "冬天酒店房间有味道，提醒加强通风和清洁。",
        "contrast": "开暖气后更闷，不一定是清洁没做好：滤网积尘、地毯潮气与地漏水封，在门窗紧闭时一起把味道留在房里。",
        "title_move": "从“暖气一开味道就回来了”切到客房空气与潮气管理，别只写酒店卫生差。",
        "search_hints": ["酒店 房间 霉味", "酒店 空调 异味", "暖气 房间 闷"],
        "verify": "先验证“酒店房间霉味 / 空调异味”是否是真刚需；核客房通风形式、卫生间地漏与布草潮湿情况，不能编检测数据。",
    },
    {
        "key": "yearend-ktv",
        "months": {12, 1, 2},
        "window": "12–2 月 · 年末聚会 / 春节档",
        "industry": "ktv",
        "pain": "smoke",
        "title": "年末聚会季，KTV 包间开窗还有烟味？",
        "why_now": "年会、同学会与春节聚会集中，包间使用时长、酒水与吸烟行为叠加；冬季门窗关闭，烟味更难散。",
        "conventional": "包间烟味重，劝大家少抽烟、多开窗通风。",
        "contrast": "包间不是没开排气扇：补风不够、回风把烟味带回；贴着禁烟标识，空气却未必达标。",
        "title_move": "把“开窗还有烟味”写成包间补风与禁烟管理问题，不写成对客人的素质批评。",
        "search_hints": ["KTV 包间 烟味", "棋牌室 烟味", "包间 通风 二手烟"],
        "verify": "先验证 KTV / 棋牌包间烟味是否被搜；核营业场所控烟规定、包间通风形式与检查依据，不自行推算换气次数。",
    },
    {
        "key": "winter-restaurant",
        "months": {11, 12, 1, 2},
        "window": "11–2 月 · 冬季 / 年夜饭预订季",
        "industry": "restaurant",
        "pain": "oilfume",
        "title": "天冷门窗一关，餐厅前厅为什么能闻到后厨油烟？",
        "why_now": "冬季开窗少、聚餐多，后厨排烟与大厅补风的矛盾更突出；春节年夜饭前后是餐饮经营高峰。",
        "conventional": "餐厅油烟大，提醒定期清洗油烟净化器并加强排风。",
        "contrast": "关了厨房门，前厅还是一股油烟：不一定是净化器没开，补风不足、止回阀失效与管道积油都会让烟味倒灌。",
        "title_move": "不写“油烟扰民”，写“门都关了，味从哪来”，再落到后厨与前厅的气流组织。",
        "search_hints": ["餐厅 油烟 串味", "饭店 前厅 油烟", "餐饮 油烟净化 清洗"],
        "verify": "先验证餐饮前厅串味 / 油烟净化清洗刚需；核油烟净化设施、补风与止回阀、当地排放要求，不编排放数据。",
    },
    {
        "key": "newyear-office",
        "months": {12, 1, 2},
        "window": "12–2 月 · 年会 / 年底加班季",
        "industry": "office",
        "pain": "air",
        "title": "年会散场后，会议室那股闷味从哪来？",
        "why_now": "年底会议与年会密集、人员长时间聚集，冬季窗户关闭；会议室 CO₂、地毯与卫生间返味更容易叠加。",
        "conventional": "会议室空气闷，建议多开窗、注意通风。",
        "contrast": "不是人一多就“缺氧”：会议室新风量、回风路径与地毯潮气，才决定散场后味道能留多久。",
        "title_move": "从“散场后还有味”这个现场，切到楼宇新风与分区排风，而不是泛泛谈办公健康。",
        "search_hints": ["会议室 闷", "办公室 异味", "写字楼 新风不足"],
        "verify": "先验证会议室闷 / CO₂ 刚需；不把经验阈值当标准，核新风形式、人员密度与检测条件，不编实测数据。",
    },
    {
        "key": "winter-school",
        "months": {12, 1, 2, 8, 9},
        "window": "12–2 月 / 8–9 月 · 寒假与开学季",
        "industry": "school",
        "pain": "ventilation",
        "title": "寒假前的教室，门窗紧闭后为什么容易发闷？",
        "why_now": "期末与寒假前教室门窗关闭时间长；开学前若空调、新风与卫生间长期停用，返味和积尘问题也会集中出现。",
        "conventional": "学校教室空气不好，提醒多开窗、做好清洁消毒。",
        "contrast": "教室发闷，不一定是窗开得少：长期停用的新风、空调滤网与卫生间地漏，可能是开学后异味的真正来源。",
        "title_move": "把“开学前卫生检查”落到教室、宿舍或食堂的一个具体位置，别只写校园健康。",
        "search_hints": ["教室 异味", "学校 空调 霉味", "开学 教室 通风"],
        "verify": "先验证教室发闷 / 开学异味是否被搜；核学校卫生标准 / 抽查要求与公共场所规范的区别，不夸大空气检测结论。",
    },
    {
        "key": "spring-hotel",
        "months": {3, 4, 5, 6},
        "window": "3–6 月 · 回南天 / 梅雨季",
        "industry": "hotel",
        "pain": "odor",
        "title": "回南天一到，酒店客房的潮味为什么总清不干净？",
        "why_now": "华南回南天、江南梅雨季湿度上升，地毯、布草、卫生间与空调回风更容易返潮发霉。",
        "conventional": "酒店房间潮湿有霉味，提醒除湿、晾晒和清洁。",
        "contrast": "潮味反复，不一定是阿姨没换床品：地毯、空调回风与卫生间地漏是三个不同的潮气入口，只做表面清洁压不住。",
        "title_move": "从“回南天 / 梅雨季房间潮味”切到客房湿度管理与回风排查，别写成除湿机广告。",
        "search_hints": ["酒店 房间 潮味", "酒店 霉味 回南天", "客房 潮湿 异味"],
        "verify": "先验证酒店潮味 / 霉味刚需；核客房通风、除湿与布草管理，不编菌落或湿度数据。",
    },
    {
        "key": "spring-restaurant",
        "months": {3, 4, 5, 6},
        "window": "3–6 月 · 春季餐饮旺季",
        "industry": "restaurant",
        "pain": "oilfume",
        "title": "春天开窗做生意，餐厅后厨油烟为什么反而更显眼？",
        "why_now": "春季气温回升、开窗与户外座位增多，餐厅前厅与周边住户对油烟、串味更敏感。",
        "conventional": "油烟扰民，餐厅要清洗净化器、减少排放。",
        "contrast": "开窗后味更明显，未必是净化器不行：前厅补风与后厨排风失衡，窗口反而成了油烟回流的通道。",
        "title_move": "从“开窗后味更重”写气流方向与经营时段，而不是只说油烟扰民。",
        "search_hints": ["餐厅 开窗 油烟", "饭店 串味", "餐饮 排烟 倒灌"],
        "verify": "先验证开窗串味 / 排烟倒灌刚需；核净化设施与当地排放要求，别把设备问题直接说成违法结论。",
    },
    {
        "key": "rainy-office",
        "months": {3, 4, 5, 6},
        "window": "3–6 月 · 雨季 / 回南天",
        "industry": "office",
        "pain": "odor",
        "title": "梅雨季一进写字楼，大堂那股潮味从哪来？",
        "why_now": "持续降雨与高湿下，写字楼大堂、地毯、卫生间与空调回风容易积潮返味，上班族体感明显。",
        "conventional": "写字楼潮湿有味道，建议多开新风、加强保洁。",
        "contrast": "大堂有味，不一定是保洁没拖干净：地毯底、空调回风与卫生间地漏，在梅雨季会一起变成味源。",
        "title_move": "用“一进门就闻到”的现场，切到楼宇公共区域除湿与回风管理。",
        "search_hints": ["写字楼 大堂 异味", "办公室 梅雨 潮味", "大厦 空调 霉味"],
        "verify": "先验证写字楼潮味刚需；核新风与除湿运行、清洁记录，不编空气质量或菌落数据。",
    },
    {
        "key": "summer-ktv",
        "months": {7, 8, 9},
        "window": "7–9 月 · 暑期 / 高温空调季",
        "industry": "ktv",
        "pain": "smoke",
        "title": "高温天空调房包间，烟味为什么比冬天更难散？",
        "why_now": "暑期聚会与空调长时间运行叠加，包间门窗紧闭、回风循环，烟味与闷味更容易在室内累积。",
        "conventional": "夏天空调房烟味重，提醒开窗通风、少抽烟。",
        "contrast": "空调越开烟味越重：回风把味道带回每个包间，只靠排气扇或开窗，补风不够仍然散不掉。",
        "title_move": "把“空调一开烟味更重”写成回风与补风问题，别只写禁烟提醒。",
        "search_hints": ["KTV 空调 烟味", "棋牌室 空调 烟味", "包间 回风 烟味"],
        "verify": "先验证空调房烟味刚需；核包间通风与控烟规定，不编换气次数或空气检测值。",
    },
    {
        "key": "summer-factory",
        "months": {7, 8, 9},
        "window": "7–9 月 · 高温生产季",
        "industry": "factory",
        "pain": "odor",
        "title": "高温天车间霉味反复，食品厂该先查哪里？",
        "why_now": "高温高湿下冷库结露、排水沟返味与更衣室潮气更突出，车间气味直接影响品控与员工体感。",
        "conventional": "食品厂车间有异味，提醒加强清洁消毒与通风。",
        "contrast": "霉味反复，不一定是清洁不到位：冷库结露、地漏返味与更衣室潮气，可能在清洁之后又重新出现。",
        "title_move": "把“霉味反复”写成食品厂环境管理信号，别夸大成食品安全事件。",
        "search_hints": ["食品厂 车间 霉味", "工厂 车间 异味", "冷库 潮味 异味"],
        "verify": "先验证车间霉味 / 冷库异味刚需；核车间通风排水、抽检事实与适用规范，不编检测值。",
    },
    {
        "key": "summer-school",
        "months": {7, 8, 9},
        "window": "7–9 月 · 暑期施工 / 开学准备",
        "industry": "school",
        "pain": "air",
        "title": "暑假教室刚装修完，开学前那股味该散到哪一步？",
        "why_now": "暑期是学校装修、换桌椅与设备检修的窗口；开学前门窗关闭、空调启用，气味与空气问题容易集中暴露。",
        "conventional": "开学前学校做好通风、除甲醛，保障师生健康。",
        "contrast": "新桌椅不一定就是唯一味源：墙面涂料、塑胶地面、窗帘布艺与空调回风，可能各自在贡献味道；只靠摆绿植或短时开窗不解决。",
        "title_move": "把“开学前空气检测”写成一份可执行的排查顺序，别制造甲醛焦虑。",
        "search_hints": ["开学 教室 气味", "学校 暑假 装修 空气", "新教室 异味"],
        "verify": "先验证开学空气 / 教室异味刚需；引用标准与检测条件要核原文，不编甲醛数据、不推荐无依据的偏方。",
    },
    {
        "key": "autumn-school",
        "months": {10},
        "window": "10 月 · 秋季开学后",
        "industry": "school",
        "pain": "ventilation",
        "title": "秋季开学一个月，教室里的闷味为什么还没散？",
        "why_now": "天气转凉，门窗开得少了，教室人员密集；暑期遗留的潮气与新风不足开始显现。",
        "conventional": "秋季教室空气闷，提醒多通风、注意保暖。",
        "contrast": "天凉后不敢开窗，不是只能忍：教室人员密度、新风换气与卫生间返味，是比“多穿一件”更该先处理的事。",
        "title_move": "从“凉了以后教室更闷”切到换气与保温的矛盾，别只写添衣提醒。",
        "search_hints": ["教室 闷 秋天", "学校 教室 异味", "教室 通风 不足"],
        "verify": "先验证教室闷 / 新学期异味刚需；核新风与人员密度，不拿经验值当标准。",
    },
    {
        "key": "autumn-office",
        "months": {10, 11},
        "window": "10–11 月 · 秋冬季交替 / 长假后",
        "industry": "office",
        "pain": "ventilation",
        "title": "长假回来一进办公室，为什么整层楼都闷闷的？",
        "why_now": "长假期间新风、空调与办公区长期低负荷运行，复工后人员集中；换季门窗关闭，闷味与潮气更容易被感知。",
        "conventional": "假期后办公室有味道，建议开窗通风、做一次保洁。",
        "contrast": "闷味不是假期积灰这么简单：新风停用、空调滤网与卫生间地漏，可能在复工第一天一起“复工”。",
        "title_move": "从“长假后上班第一天的味道”切到楼宇新风与排风的复工检查。",
        "search_hints": ["假期 办公室 异味", "写字楼 长假 闷", "办公室 空调 霉味"],
        "verify": "先验证节后办公室异味刚需；核新风运行与清洁记录，不编空气指标。",
    },
    {
        "key": "autumn-hotel",
        "months": {10, 11},
        "window": "10–11 月 · 秋季展会 / 出行季",
        "industry": "hotel",
        "pain": "hygiene",
        "title": "秋季展会旺季，酒店客房为什么更需要盯紧这处卫生？",
        "why_now": "秋季展会与出行旺季客房周转快，布草、卫生间与空调回风的交接检查更容易被速度掩盖。",
        "conventional": "展会旺季酒店客流量大，提醒加强客房卫生管理。",
        "contrast": "旺季问题不一定是人手不够：查房只看床单是否平整，容易漏掉卫生间地漏、空调回风与杯具保洁这些气味和卫生真正容易出问题的位置。",
        "title_move": "把“旺季保障”落到查房路线与交接节点，别写成酒店营销稿。",
        "search_hints": ["酒店 查房 卫生", "酒店 客房 异味 旺季", "酒店 卫生间 返味"],
        "verify": "先验证酒店查房 / 客房卫生刚需；核卫生规范与酒店公开信息，不编入住率或投诉数据。",
    },
    {
        "key": "winter-venue",
        "months": {12, 1, 2},
        "window": "12–2 月 · 元旦 / 春节客流",
        "industry": "venue",
        "pain": "odor",
        "title": "节假日商场客流一上来，卫生间那股味为什么先失守？",
        "why_now": "元旦、春节等节假日客流集中，商场、景区与服务区卫生间高频使用、门窗关闭，排风与新风不足时异味最容易暴露。",
        "conventional": "假期客流量大，提醒商场加强保洁和消毒。",
        "contrast": "客流一来先失守的往往不是保洁，而是排风：味道排不出去，拖得再勤也压不住。",
        "title_move": "把“假期保障”落到卫生间这一个具体空间，别写泛泛的商场服务升级。",
        "search_hints": ["商场 卫生间 异味", "景区 厕所 臭味", "服务区 卫生间 异味"],
        "verify": "先验证商场 / 景区卫生间异味刚需；核排风形式与人流管理，不把个别点评当监管事实。",
    },
]


def seasonal_angles(now: datetime | None = None, limit: int = 3) -> list[dict]:
    """生成当天的 B 轨时令 / 节点观察题（不是新闻事实）。"""
    now = (now or datetime.now(SH)).astimezone(SH)
    month = now.month
    picked: list[dict] = []
    industries_used: set[str] = set()
    for tpl in SEASONAL_TEMPLATES:
        if month not in tpl["months"] or tpl["industry"] in industries_used:
            continue
        ind = INDUSTRY_BY_KEY[tpl["industry"]]
        pain = PAIN_BY_KEY[tpl["pain"]]
        cards = {
            "id": "seasonal-" + tpl["key"],
            "title": tpl["title"],
            "isNews": False,
            "track": "B",
            "trackLabel": "B 轨 · 时令 / 节点观察",
            "trackTag": "B轨·时令",
            "signal": "seasonal",
            "signalLabel": SIGNAL_LABEL["seasonal"],
            "label": "时令观察 · 非新闻",
            "window": tpl["window"],
            "month": month,
            "industry": ind["key"],
            "industryLabel": ind["label"],
            "industryScene": ind["scene"],
            "pain": pain["key"],
            "painLabel": pain["label"],
            "whyNow": tpl["why_now"],
            "conventional": tpl["conventional"],
            "contrast": tpl["contrast"],
            "titleDirection": tpl["title_move"],
            "opening": f"标题先给这个时令里的具体场景；开头第二句直接进现场，不先讲节气与行业背景。",
            "verify": tpl["verify"],
            "searchHints": tpl.get("search_hints", []),
            "titleAudit": [
                {"label": "业态对象明晰", "state": "pass", "note": "题面已把具体业态放在开头；落地时仍要核这个业态是否真在经历该问题。"},
                {"label": "有实质信息增量", "state": "check", "note": "时令题没有新闻由头，需先验证真实刚需，再补一个具体后果 / 病根 / 硬动作，避免写成节气鸡汤。"},
                {"label": "自带转发动力", "state": "check", "note": "用“情理之中、预料之外”的反差改题，让老板觉得怕踩雷或马上能用；不要做成科普腔。"},
            ],
            "evidenceNote": "时令观察题不是新闻事实，也没有默认时效由头；只作选题方向，需用微信搜一搜 / 问一问验证刚需词，再从公开资料或采访找依据。",
            "nextActions": [
                "先用微信搜一搜 / 问一问验证这个时令痛点是不是真有人在问；没有真实搜索需求就换题。",
                "核一个具体业态的事实与适用要求；不把时令观察写成“某地已经发生”的新闻。",
                "按反差方向改题，再过标题三审；不写节气背景铺垫、不写产品广告。",
                "守专业审慎：不编检测数据、不承诺根治、不报产品用量；不碰灾难伤痛与敏感。",
            ],
        }
        picked.append(cards)
        industries_used.add(tpl["industry"])
        if len(picked) >= limit:
            break
    # 极端情况下（模板未覆盖某个月）给一个综合兜底，保证 B 轨每天有题眼。
    if not picked:
        ind = INDUSTRY_BY_KEY["hotel"]
        picked.append({
            "id": "seasonal-hotel-generic", "title": "换季时酒店客房的气味为什么总在空调开启后回来？",
            "isNews": False, "track": "B", "trackLabel": "B 轨 · 时令 / 节点观察", "trackTag": "B轨·时令",
            "signal": "seasonal", "signalLabel": SIGNAL_LABEL["seasonal"], "label": "时令观察 · 非新闻",
            "window": f"{month} 月 · 换季", "month": month, "industry": "hotel", "industryLabel": ind["label"],
            "industryScene": ind["scene"], "pain": "odor", "painLabel": PAIN_BY_KEY["odor"]["label"],
            "whyNow": "换季时空调、门窗与潮气变化，让客房气味更容易被感知。", "conventional": ind["conventional"],
            "contrast": ind["contrast"], "titleDirection": ind["title_move"], "opening": "标题先给具体场景；开头第二句直接进现场。",
            "verify": ind["verify"], "searchHints": ["酒店 房间 异味"],
            "titleAudit": [
                {"label": "业态对象明晰", "state": "pass", "note": "题面带业态与换季；仍需验证真实刚需。"},
                {"label": "有实质信息增量", "state": "check", "note": "时令观察无新闻事实，先验证再补具体动作或后果。"},
                {"label": "自带转发动力", "state": "check", "note": "按反差方向改题，让老板有理由转给店长或合伙人。"},
            ],
            "evidenceNote": "时令观察题不是新闻事实，需用微信搜一搜 / 问一问验证刚需词后再找依据。",
            "nextActions": [
                "先用微信搜一搜 / 问一问验证痛点是否真实存在。",
                "核具体业态事实与适用要求，不把观察题写成已发生新闻。",
                "按标题三审与专业审慎复核。",
            ],
        })
    return picked
