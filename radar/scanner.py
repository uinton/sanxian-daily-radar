"""每日自动扫描：用公开新闻检索发现新线索，做 AI 剔除与账号初筛。

重要边界：自动扫描只读标题、摘要与来源链接，不把检索索引当成已核原文。
发现的条目一律进入“自动发现 · 待核源”，不会冒充成稿卡，也不会补写抓取失败。

抓取策略：优先用 360 资讯的按时间排序结果；若该探针没有可用命中，再用必应网页
和 Google 新闻 RSS 兜底。这些入口都是公开索引，不依赖单一来源，也不把搜索摘要当成原文。
"""

from __future__ import annotations

import hashlib
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable

from .config import BRAND_ORDER, BRANDS
from .bd_analysis import classify_bd, match_bd, seasonal_angles

try:
    from zoneinfo import ZoneInfo

    SH = ZoneInfo("Asia/Shanghai")
except Exception:  # pragma: no cover
    SH = timezone(timedelta(hours=8))

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
SO_NEWS = "https://news.so.com/ns?j=0&rank=pdate&src=sort_time&q={q}"
BING_WEB = "https://www.bing.com/search?q={q}&setlang=zh-Hans&cc=CN&count=20&qft=+filterui:age-lt{mins}"
GOOGLE_NEWS = "https://news.google.com/rss/search?q={q}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
# 兼容旧调用方与排查脚本；当前扫描不再依赖必应新闻 RSS。
BING_NEWS = "https://www.bing.com/news/search?q={q}&format=RSS&mkt=zh-CN&setlang=zh-Hans"
TRACKING = ("utm_", "spm", "from=", "scene=", "vd_source", "share_token", "tt_", "fbclid", "gclid")


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


AI_PATTERNS_ZH = [
    "人工智能", "Artificial Intelligence", "大模型", "生成式", "智能体", "具身智能", "人形机器人", "机器人", "算力", "智算",
    "数字人", "机器学习", "深度学习", "AI", "AIGC", "OpenAI", "ChatGPT", "GPT-4", "GPT-5", "Claude",
    "Gemini", "Copilot", "DeepSeek", "Kimi", "混元", "通义", "文心", "豆包", "智谱", "月之暗面",
    "Anthropic", "英伟达", "NVIDIA", "Sora", "LLM", "Agent", "自动驾驶", "无人驾驶", "AI眼镜",
    "AIPC", "AI手机", "AI芯片", "大语言模型", "多模态", "提示词",
]
AI_RE = re.compile("|".join(
    (r"(?<![A-Za-z])" + re.escape(p) + r"(?![A-Za-z])") if p.isascii() else re.escape(p)
    for p in sorted(AI_PATTERNS_ZH, key=len, reverse=True)
), re.IGNORECASE)

# 英文短词另加边界，避免把 “mail” 中的 ai 当 AI。
AI_LATIN_RE = re.compile(r"(?<![A-Za-z])(AI|A\.I\.|AIGC|LLM|GPT|OpenAI|ChatGPT|Claude|Gemini|Kimi|DeepSeek|Anthropic|Copilot|Sora|NVIDIA|Agent)(?![A-Za-z])", re.IGNORECASE)


def is_ai(*texts: str) -> bool:
    joined = " ".join(t for t in texts if t)
    return bool(AI_RE.search(joined) or AI_LATIN_RE.search(joined))


def normalize_url(url: str) -> str:
    if not url:
        return ""
    try:
        p = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qsl(p.query, keep_blank_values=False)
        q = [(k, v) for k, v in q if not any(t in k.lower() for t in TRACKING)]
        return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), ""))
    except Exception:
        return url


def _host(url: str) -> str:
    try:
        return urllib.parse.urlsplit(url).netloc.replace("www.", "")
    except Exception:
        return ""


def _title_key(text: str) -> str:
    """Title identity for near-duplicate detection, ignoring punctuation/spaces."""
    return re.sub(r"[\s\W_]+", "", strip_html(text), flags=re.UNICODE).lower()


def _title_bigrams(text: str) -> set[str]:
    """Character bigrams for soft near-duplicate titles (same event, different wording)."""
    return {text[i:i + 2] for i in range(max(0, len(text) - 1))}


def _parse_dt(pub: str) -> datetime | None:
    if not pub:
        return None
    try:
        dt = parsedate_to_datetime(pub)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(SH)
    except Exception:
        try:
            return datetime.fromisoformat(pub.replace("Z", "+00:00")).astimezone(SH)
        except Exception:
            return None


def _unwrapped_link(link: str) -> str:
    """Bing News RSS links route through apiclick; pull the real target if present."""
    if not link:
        return ""
    try:
        p = urllib.parse.urlsplit(link)
        qs = urllib.parse.parse_qs(p.query)
        if "url" in qs and qs["url"]:
            return normalize_url(urllib.parse.unquote(qs["url"][0]))
        if "u" in qs and qs["u"]:
            u = qs["u"][0]
            if u.startswith("a1"):
                import base64
                u = u[2:]
                u += "=" * (-len(u) % 4)
                try:
                    return normalize_url(base64.urlsafe_b64decode(u).decode("utf-8", "replace"))
                except Exception:
                    pass
    except Exception:
        pass
    return normalize_url(link)


def fetch(url: str, timeout: float = 10.0) -> tuple[int | None, bytes, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Cache-Control": "no-cache",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(3_500_000), ""
    except urllib.error.HTTPError as e:
        return e.code, b"", f"HTTP {e.code}"
    except Exception as e:  # 超时、DNS、连接重置等
        return None, b"", f"{type(e).__name__}: {e}"


def parse_bing_rss(xml_bytes: bytes) -> list[dict]:
    text = xml_bytes.decode("utf-8", "replace").lstrip("\ufeff").strip()
    root = ET.fromstring(text)
    out: list[dict] = []
    for node in root.iter("item"):
        title = strip_html(node.findtext("title") or "")
        desc = strip_html(node.findtext("description") or "")
        link = (node.findtext("link") or "").strip()
        pub = (node.findtext("pubDate") or "").strip()
        if not title:
            continue
        source = ""
        for ch in node:
            tag = ch.tag.split("}")[-1] if isinstance(ch.tag, str) else ""
            if tag in ("Source", "News:Source", "source"):
                source = strip_html(ch.text or "")
                break
        # Google 新闻 RSS 的标题常带 " - 媒体名" 后缀；剥掉后只留新闻标题。
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)].strip()
        out.append({
            "title": title,
            "summary": desc[:700],
            "link": _unwrapped_link(link),
            "rawLink": link,
            "pubDate": pub,
            "dt": _parse_dt(pub),
            "source": source or _host(_unwrapped_link(link)),
        })
    return out


def _attr(attrs: str, name: str) -> str:
    """Read one quoted HTML attribute without pulling in an HTML parser."""
    m = re.search(r"(?:^|\s)" + re.escape(name) + r"\s*=\s*([\"'])(.*?)\1", attrs, re.S | re.I)
    return m.group(2) if m else ""


def _safe_dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime | None:
    try:
        return datetime(int(year), int(month), int(day), int(hour), int(minute), tzinfo=SH)
    except Exception:
        return None


def _relative_dt(text: str, now: datetime) -> datetime | None:
    """Parse Chinese relative dates such as 3天前 / 12 小时之前."""
    m = re.match(r"(\d+)\s*(秒|分钟|小时|天|周|个月|年)\s*之?前", text)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    if unit == "秒":
        return now - timedelta(seconds=n)
    if unit == "分钟":
        return now - timedelta(minutes=n)
    if unit == "小时":
        return now - timedelta(hours=n)
    if unit == "天":
        return now - timedelta(days=n)
    if unit == "周":
        return now - timedelta(days=n * 7)
    if unit == "个月":
        return now - timedelta(days=n * 30)
    return now - timedelta(days=n * 365)


def _parse_cn_time(label: str, now: datetime) -> datetime | None:
    text = strip_html(label).strip()
    if not text:
        return None
    m = re.match(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?(?:\s*(\d{1,2}):(\d{2}))?", text)
    if m:
        return _safe_dt(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0), int(m.group(5) or 0))
    relative = _relative_dt(text, now)
    if relative is not None:
        return relative
    if text.startswith(("刚刚", "刚才")):
        return now
    m = re.match(r"(今天|昨天|前天)\s*(?:(\d{1,2}):(\d{2}))?", text)
    if m:
        base = now - timedelta(days={"今天": 0, "昨天": 1, "前天": 2}[m.group(1)])
        if m.group(2) is not None:
            return base.replace(hour=int(m.group(2)), minute=int(m.group(3)), second=0, microsecond=0)
        return base
    m = re.match(r"(\d{1,2})月(\d{1,2})日(?:\s*(\d{1,2}):(\d{2}))?", text)
    if m:
        dt = _safe_dt(now.year, int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), int(m.group(4) or 0))
        if dt and dt > now + timedelta(days=1):
            dt = _safe_dt(now.year - 1, int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), int(m.group(4) or 0))
        return dt
    return None


def _parse_snippet_time(snippet: str, now: datetime) -> datetime | None:
    """Bing web snippets often lead with the publish time: 12 小时之前 · ..."""
    text = strip_html(snippet).strip()
    if not text:
        return None
    relative = _relative_dt(text, now)
    if relative is not None:
        return relative
    m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日(?:\s*(\d{1,2}):(\d{2}))?", text)
    if m:
        return _safe_dt(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0), int(m.group(5) or 0))
    m = re.match(r"(今天|昨天|前天)\s*(?:(\d{1,2}):(\d{2}))?", text)
    if m:
        base = now - timedelta(days={"今天": 0, "昨天": 1, "前天": 2}[m.group(1)])
        if m.group(2) is not None:
            return base.replace(hour=int(m.group(2)), minute=int(m.group(3)), second=0, microsecond=0)
        return base
    return None


def _date_from_url(url: str, now: datetime) -> datetime | None:
    """Infer a publish date from common Chinese news URL paths.

    Examples: /2026/12-25/, /2026-12-22/, /202612/t20261225_921132.html,
    /2026-12/24/content_xxx.html. This is a supporting signal for filtering;
    the UI labels it as inferred from the link.
    """
    if not url:
        return None
    text = urllib.parse.unquote(url)
    for pattern in (
        r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})(?=[/_.\-?&#]|$)",
        r"(?:^|[/_.\-=t])(20\d{2})(\d{2})(\d{2})(?=[/_.\-?&#]|$)",
    ):
        for m in re.finditer(pattern, text):
            dt = _safe_dt(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if dt and dt <= now + timedelta(days=1):
                return dt
    return None


def parse_so_news(payload: bytes | str, now: datetime | None = None) -> list[dict]:
    """Parse 360 News time-sorted result cards into normalized index rows."""
    now = now or datetime.now(SH)
    text = payload.decode("utf-8", "replace") if isinstance(payload, (bytes, bytearray)) else str(payload)
    out: list[dict] = []
    blocks = re.findall(r'<li\s+([^>]*\bres-list\b[^>]*)>(.*?)</li>', text, re.S | re.I)
    for attrs, body in blocks:
        link = html.unescape(_attr(attrs, "data-url") or "").strip()
        if not link:
            first_a = re.search(r'<a\b([^>]*)>', body, re.I)
            link = _attr(first_a.group(1), "href") if first_a else ""
        title = ""
        for anchor in re.finditer(r'<a\b([^>]*)>', body, re.I):
            candidate = strip_html(_attr(anchor.group(1), "title"))
            if candidate:
                title = candidate
                break
        if not title:
            h3 = re.search(r'<h3[^>]*>(.*?)</h3>', body, re.S | re.I)
            if h3:
                title = strip_html(h3.group(1))
        if not title:
            continue
        ms = re.search(r'<p\b[^>]*class="[^"]*\bsummary\b[^"]*"[^>]*>(.*?)</p>', body, re.S | re.I)
        summary = strip_html(ms.group(1))[:700] if ms else ""
        mc = re.search(r'<cite\b[^>]*class="[^"]*\bsitename\b[^"]*"[^>]*>(.*?)</cite>', body, re.S | re.I)
        if not mc:
            mc = re.search(r'<cite\b[^>]*>(.*?)</cite>', body, re.S | re.I)
        source = strip_html(mc.group(1)) if mc else ""
        mt = re.search(r'<span\b[^>]*class="[^"]*\btime\b[^"]*"[^>]*>\s*([^<]+?)\s*</span>', body, re.S | re.I)
        time_label = strip_html(mt.group(1)) if mt else ""
        link = _unwrapped_link(link)
        dt = _parse_cn_time(time_label, now)
        inferred = False
        if dt is None:
            dt = _date_from_url(link, now)
            inferred = dt is not None
        out.append({
            "title": title,
            "summary": summary,
            "link": link,
            "rawLink": link,
            "pubDate": time_label,
            "dt": dt,
            "dateInferred": inferred,
            "source": source or _host(link),
            "provider": "360资讯",
        })
    return out


def parse_bing_web(payload: bytes | str, now: datetime | None = None) -> list[dict]:
    """Parse organic Bing web results; freshness comes from snippet or link."""
    now = now or datetime.now(SH)
    text = payload.decode("utf-8", "replace") if isinstance(payload, (bytes, bytearray)) else str(payload)
    out: list[dict] = []
    chunks = re.split(r'(?=<li[^>]+class="[^"]*\bb_algo\b)', text, flags=re.I)
    for frag in chunks[1:]:
        m = re.search(r'<h2[^>]*>\s*<a\b([^>]*)>(.*?)</a>', frag, re.S | re.I)
        if not m:
            continue
        link = html.unescape(_attr(m.group(1), "href") or "").strip()
        host = _host(link)
        if not link.startswith("http") or host.endswith("bing.com") or host.endswith("microsoft.com"):
            continue
        title = strip_html(m.group(2))
        if not title:
            continue
        mp = re.search(r'<p\b[^>]*class="[^"]*b_lineclamp[^"]*"[^>]*>(.*?)</p>', frag, re.S | re.I)
        if not mp:
            mp = re.search(r'<div\b[^>]*class="[^"]*b_caption[^"]*"[^>]*>.*?<p\b[^>]*>(.*?)</p>', frag, re.S | re.I)
        summary = strip_html(mp.group(1))[:700] if mp else ""
        mc = re.search(r'<cite\b[^>]*>(.*?)</cite>', frag, re.S | re.I)
        source = strip_html(mc.group(1)) if mc else host
        link = _unwrapped_link(link)
        dt = _parse_snippet_time(summary, now)
        inferred = False
        if dt is None:
            dt = _date_from_url(link, now)
            inferred = dt is not None
        out.append({
            "title": title,
            "summary": summary,
            "link": link,
            "rawLink": link,
            "pubDate": dt.strftime("%Y-%m-%d %H:%M") if dt else "",
            "dt": dt,
            "dateInferred": inferred,
            "source": source or host,
            "provider": "必应网页",
        })
    return out


# 倍迪瑞双轨分析规则（2026-12-30）放在 radar/bd_analysis.py，避免旧五源与 P0/P1/P2 口径混入。


XG_AGE_RE = re.compile(r"退休|离休|退下来|六旬|七旬|八旬|九旬|百岁|花甲|古稀|耄耋|高龄|银发|老人|奶奶|爷爷|阿姨|大爷")
XG_NUM_AGE_RE = re.compile(r"(?<!\d)([6-9]\d|1[0-1]\d)\s*岁")
XG_STORY_RE = re.compile(
    r"故事|人物|坚持|学会|学习|考出|考取|考证|画|刻|种|做|巡|志愿|手艺|传承|课堂|大学|"
    r"唱歌|跳舞|摄影|写作|写书|修|守|奔跑|马拉松|骑行|登山|首秀|组团|出圈|"
    r"带出|组建|成立|带队|领队|教练|模特|走秀|合唱|舞队|舞团|乐队|"
    r"书写|绘|雕|塑|织|编|扎|教|讲|直播|知播|识字|上课|太极|陪审|种地|开课"
)
XG_POLICY_RE = re.compile(r"养老金|医保|社保|延迟退休|补贴|政策|通知|方案|意见|座谈会|工作会|条例|规划|标准|名单公布")
XG_DEATH_RE = re.compile(r"逝世|去世|追悼|缅怀|已故|享年|遗体")
XG_TITLE_NOISE_RE = re.compile(
    r"招聘|考试|延迟退休|养老金|医保|社保|补贴|政策|通知|公告|方案|意见|座谈会|工作会|条例|规划|标准|名单|"
    r"表彰|颁奖|荣获|获佳绩|评选|成果展示|教学成果|开班|揭牌|启动仪式|推进会|游学活动|开展|举办|举行|"
    r"联欢|汇演|展演|文艺演出|汇报演出|总结会|慰问|志愿|走访|调研|视察|最美五老|五老|关心下一代|"
    r"美国|英国|日本|韩国|德国|法国|俄罗斯|乌克兰|贷款|债务|理财|保险|诈骗|"
    r"失联|走失|失踪|寻人|病危|重病|求助|众筹|水滴筹|讣告|"
    r"摩根|高盛|CEO|高管|离场|品牌疯抢|KOL|达人|博主|网红|MCN|吸金|带货|直播带货|"
    r"丈夫|妻子|老伴|离婚|再婚|相亲|婆媳|儿媳|一气之下|家庭矛盾|啃老|争产|"
    r"民生答卷|幸福晚年|亿万老年|老年事业|老龄事业|老龄工作|银发经济|银发产业|银发消费|"
    r"弦歌不辍|托起.{0,6}晚年|银发学员|老年学员|老年协会|老年体协|老干部局|老龄委|"
    r"外聘老师|在职|在岗|公开招聘|选调|退休金|退休工资|退休待遇|退休手续|被骗|骗局|防骗|反诈|"
    r"猝死|争吵|家属|人道主义|索赔|赔偿|身亡|遇害|纠纷|事故"
)


def match_xg(title: str, summary: str) -> tuple[bool, str]:
    t = title + " " + summary
    if XG_TITLE_NOISE_RE.search(title):
        return False, "政策 / 会议 / 机构通稿 / 商业达人 / 财经或家庭纠纷，不是新果社人物稿"
    if XG_POLICY_RE.search(title) and not re.search(r"故事|奶奶|爷爷|坚持|手艺|画|刻|种|巡", title):
        return False, "政策 / 会议 / 名单类消息，不是人物稿"
    if XG_DEATH_RE.search(title):
        return False, "逝者 / 缅怀线索不纳入（命中已故人物必退项）"
    if re.search(r"老年大学|老年协会|老年体协|老干部局|老龄委", title) and not re.search(
        r"\d{2}\s*岁|退休|奶奶|爷爷|阿姨|大爷|师傅|老师|教师|校长|学员", title
    ):
        return False, "机构办学 / 活动消息，未见具体人物信号"
    if not (XG_AGE_RE.search(title) or XG_NUM_AGE_RE.search(title)):
        return False, "标题未出现退休或 60 岁以上身份信号（50 多岁在职不算）"
    if not XG_STORY_RE.search(t):
        return False, "缺少长期动作或人物故事线索"
    return True, "标题出现退休 / 60 岁以上身份信号，且有具体动作线索"


CITY_PLACE_RE = re.compile(r"杭州|浙江|余杭|西湖|西兴|良渚|绍兴|安昌|柯桥|嘉兴|湖州|宁波|温州|金华|台州|丽水|衢州|舟山")
CITY_PLACE_HZ_RE = re.compile(r"杭州|余杭|西湖|西兴|良渚|拱墅|上城|滨江|萧山|临平|钱塘|富阳|临安|桐庐|建德|淳安|宋韵|大运河")
CITY_PLACE_OUT_RE = re.compile(
    r"绍兴|安昌|柯桥|诸暨|嵊州|新昌|宁波|镇海|嘉兴|湖州|南浔|温州|金华|台州|丽水|衢州|舟山|"
    r"苏州|扬州|南京|无锡|常州|景德镇|宜兴|福州|泉州|潮州|大理|成都|西安|洛阳|开封|徽州|婺源|松阳|龙泉|德清|乌镇|西塘|周庄|同里"
)
CITY_CULTURE_RE = re.compile(
    r"风物|非遗|古镇|市集|手艺|手作|老街|冬至|年俗|腊月|酱鸭|腊味|年糕|扯白糖|灯光|灯会|展览|博物馆|古村|民俗|人文|器物|陶瓷|漆器|木作|糖画|庙会|节庆|烟火|citywalk|"
    r"冬酿|黄酒|开酿|酒耙|酿酒|窑火|青瓷|紫砂|旧物|记忆|冬味|年味", re.I
)
CITY_NOISE_RE = re.compile(
    r"房价|楼盘|地产|学区|招聘|考试|招标|中标|采购|项目|道路施工|交通管制|市政府|常委会|会议|通报|事故|火灾|警方|案件|疫情|医保|养老金|互联网|手机|芯片|汽车|股|"
    r"新消费|高端化|突围|破界|产业|产销|供需|市场|亿元|千亿|增长|同比|金融支持|转型之路|资本|论坛|峰会|大会|博览会|交易会|对接会|推介会|启动|启航"
)
CITY_GUIDE_RE = re.compile(
    r"攻略|必吃|必去|必玩|探店|团购|优惠|打折|清单|推荐|哪家好|价格|多少钱|网红打卡|"
    r"时间地点|活动时间|好玩|好玩活动|吃喝玩乐|好去处|公交直达|免费|门票|怎么选|餐厅怎么|周末去哪|别再去|藏家优选|这份攻略|收好|"
    r"竟然|惊呆|绝了|真当闹猛|一站式|小香港|打卡"
)
CITY_HARD_NOISE_RE = re.compile(
    r"普法|法治|反邪|禁毒|反诈|宪法|扫黑除恶|营商|房产|楼盘|旺铺|商铺|招商|加盟|开业|"
    r"高校|大学|学院|中学|小学|幼儿园|天文台|望远镜|招聘|考试|事故|火灾|警情|"
    r"社区|小区|物业|慰问|送温暖|公益|志愿|义工|关爱|讲座|义诊|培训班|招生"
)


def match_city(title: str, summary: str) -> tuple[bool, str]:
    t = title + " " + summary
    if CITY_HARD_NOISE_RE.search(title):
        return False, "政务 / 法治 / 社区事务 / 教育机构等硬信息，不是偏爱的对象"
    if CITY_NOISE_RE.search(title) and not re.search(r"市集|展览|灯会|非遗|民俗", title):
        return False, "政务 / 招标 / 地产 / 事故等硬信息，不是偏爱的对象"
    if CITY_GUIDE_RE.search(title):
        return False, "攻略 / 消费清单 / 价格导向，不符合偏爱的克制与审美角度"
    if not (CITY_PLACE_RE.search(title) or CITY_PLACE_HZ_RE.search(title) or CITY_PLACE_OUT_RE.search(title)):
        return False, "标题未出现杭州 / 浙江或外地可发池中的明确城市信号"
    if not CITY_CULTURE_RE.search(t):
        return False, "未命中四类对象（风物 / 人情 / 景致 / 记忆）的具体文化线索"
    return True, "命中浙江地域 + 文化/时令对象"


def match_city_scope(probe: dict, title: str) -> bool:
    """偏爱：杭州主场探针只收杭州，外地可发探针只收非杭州的明确城市。"""
    scope = probe.get("scope")
    if scope == "local":
        return bool(CITY_PLACE_HZ_RE.search(title))
    if scope == "outside":
        return not CITY_PLACE_HZ_RE.search(title) and bool(CITY_PLACE_OUT_RE.search(title))
    return True


MATCHERS: dict[str, Callable[[str, str], tuple[bool, str]]] = {
    "beidirui": match_bd,
    "xinguoshe": match_xg,
    "pianai": match_city,
}


XG_SLICE_PATTERNS = {
    "微小连接": re.compile(r"模特队|模特团|合唱|舞队|舞团|乐队|邻里|老友|搭子|队友|团员|学员|班|队|社群|一起|陪伴|组团|带出|成立|组建"),
    "慢价值": re.compile(r"坚持|年来|多年|几十年|每天|长期|一直|守|修复|写书|写作|刻|种|绣|画|收集|研究|记录|拍了|走了|做了|连载"),
    "专业思维的第二人生": re.compile(r"教师|老师|校长|医生|护士|工程师|教授|工匠|手艺|非遗|传承人|教练|指导|陪审员|专家|技艺|讲课|教书|从医|从业|专业|课堂|执教"),
    "私人记忆的公共性": re.compile(r"记忆|旧物|老照片|家书|口述|村志|村史|档案|方言|方志|历史|老物件|旧厂|老厂|抗战|老兵|史料|老地名"),
    "笨拙权": re.compile(r"学会|学习|零基础|第一次|尝试|重新|考出|考取|考证|上大学|大学|练|新技能|智能手机|电脑|英语|钢琴|太极|模特|游泳|开车|书法"),
}
PA_MEMORY_RE = re.compile(r"旧物|老物件|门板|门牌|旧时光|往事|老照片|旧厂|老厂|乡愁|遗址|老屋|古井|家书|口述|村志|村史|老地名|档案|记忆")
PA_PERSON_RE = re.compile(r"匠人|手艺人|传承人|老师傅|师傅|阿姨|大爷|奶奶|爷爷|三代|一家|店主|主理人|酿酒师|绣娘|画家|艺人|摊主|老人|母亲|父亲|女儿|父子|母女|夫妻")
PA_SCENE_RE = re.compile(r"展览|艺术|灯会|市集|集市|庙会|节庆|活动|启幕|开幕|亮相|空间|剧场|演出|灯|秀|雅集|夜市|开街|之夜|点亮|开启|巡展|展陈")
PA_LANDSCAPE_RE = re.compile(r"西湖|西溪|运河|钱塘江|富春江|千岛湖|晨雾|烟雨|落叶|银杏|梧桐|枫叶|桂花|荷花|残荷|初雪|落雪|雪景|霜花|露水|落日|夕阳|晚霞|朝霞|月色|夜色|灯影|街景|弄堂|巷子|石桥|拱桥|河埠|湖畔|江边|山色|湖光|风景|景观|物候|节气")
PA_OBJECT_RE = re.compile(r"手艺|非遗|器物|陶瓷|漆器|木作|工艺|风物|冬酿|黄酒|开酿|酒耙|酿酒|酱鸭|腊味|年糕|点心|面馆|菜馆|名菜|古法|织|编|扎|染|雕|刻|塑|窑火|青瓷|紫砂")
PA_FOOD_RE = re.compile(r"吃食|美食|小吃|味道|好吃|餐厅|饭店|面馆|菜馆|名菜|酱鸭|腊味|腊肉|火腿|年糕|粽子|月饼|汤圆|青团|糕点|点心|茶食|茶点|茶饮|早茶|黄酒|冬酿|开酿|酿酒|酒酿|酒香|酒耙|螃蟹|大闸蟹|羊肉|火锅|烧烤|甜品|糖水|糖粥|果酱|酱货|腌|糟|醉")


def classify_xg(title: str, summary: str = "") -> dict:
    text = title + " " + summary
    scores = {name: len(pat.findall(text)) for name, pat in XG_SLICE_PATTERNS.items()}
    top = max(scores.values()) if scores else 0
    leaders = [name for name, value in scores.items() if value == top and top > 0]
    if top >= 2 and len(leaders) == 1:
        return {"slice": leaders[0], "sliceConfidence": "初判", "sliceCandidates": leaders, "sliceScores": scores}
    ranked = [name for name, value in sorted(scores.items(), key=lambda kv: (-kv[1], list(XG_SLICE_PATTERNS).index(kv[0]))) if value > 0]
    return {"slice": "待判", "sliceConfidence": "待判", "sliceCandidates": ranked[:2], "sliceScores": scores}


def classify_city(title: str, summary: str = "", probe: dict | None = None) -> dict:
    probe = probe or {}
    if PA_MEMORY_RE.search(title) and not PA_SCENE_RE.search(title):
        category = "记忆"
    elif PA_PERSON_RE.search(title):
        category = "人情"
    elif PA_LANDSCAPE_RE.search(title):
        category = "景致"
    elif PA_SCENE_RE.search(title):
        category = "景致"
    elif PA_OBJECT_RE.search(title):
        category = "风物"
    elif re.search(r"老街|古巷|古村|古镇|记忆", title):
        category = "记忆"
    else:
        category = "待判"
    is_outside = bool(CITY_PLACE_OUT_RE.search(title)) and not bool(CITY_PLACE_HZ_RE.search(title))
    m = re.search(r"杭州|余杭|西湖|西兴|良渚|拱墅|上城|滨江|萧山|临平|钱塘|富阳|临安|桐庐|建德|淳安|绍兴|安昌|柯桥|诸暨|嵊州|新昌|宁波|镇海|嘉兴|湖州|南浔|温州|金华|台州|丽水|衢州|舟山", title)
    return {
        "category": category,
        "categoryConfidence": "初判" if category != "待判" else "待判",
        "food": bool(PA_FOOD_RE.search(title)),
        "outsideCity": is_outside,
        "city": m.group(0) if m else "",
        "probeScope": probe.get("scope", ""),
    }


def classify_live(brand: str, title: str, summary: str = "", probe: dict | None = None) -> dict:
    if brand == "beidirui":
        return classify_bd(title, summary, probe)
    if brand == "xinguoshe":
        return classify_xg(title, summary)
    return classify_city(title, summary, probe)


def _score_and_angle(
    brand: str, it: dict, age_days: float | None, query_label: str, classification: dict | None = None
) -> dict:
    """自动初筛分：只基于标题与摘要；证据完整度维度有意保守。"""
    title, summary = it["title"], it["summary"]
    text = title + " " + summary
    classification = classification or classify_live(brand, title, summary)
    if brand == "beidirui":
        signal = classification.get("signal", "policy")
        industry_label = classification.get("industryLabel", "B 端业态待核")
        pain = classification.get("pain", "")
        pain_label = classification.get("painLabel", "空间气味问题待核")
        clarity = classification.get("sceneClarity", "summary")
        specific = clarity == "specific"
        title_has_industry = bool(classification.get("titleHasIndustry"))
        # 五维：经营场景痛点 25 / 业态对象明确 20 / 时点 20 / 信息增量与证据线索 20 / 标题三审与写法兑现 15。
        s1 = 22 if pain in ("smoke", "oilfume") else 20 if pain in ("odor", "air", "ventilation", "hygiene") else 14
        if specific:
            s1 += 3
        s2 = 20 if specific else 16 if title_has_industry else 10
        age = 99 if age_days is None else age_days
        if signal == "seasonal":
            s3 = 20
            time_note = "时令 / 节点当前成立；属于观察题眼，不是新闻事实"
        elif age <= 2:
            s3, time_note = 20, f"发布时间距今约 {age:.1f} 天，处于早期窗口"
        elif age <= 5:
            s3, time_note = 17, f"发布时间距今约 {age:.1f} 天"
        elif age <= 10:
            s3, time_note = 13, f"发布时间距今约 {age:.1f} 天"
        elif age <= 21:
            s3, time_note = 9, f"发布时间距今约 {age:.1f} 天，窗口偏后"
        else:
            s3, time_note = 5, f"发布时间距今约 {age:.1f} 天，时效偏旧"
        s4 = 12 if len(summary or "") >= 25 else 9
        title_audit = classification.get("titleAudit") or []
        audit_text = " / ".join(f"{a.get('label', '')}={a.get('state', 'check')}" for a in title_audit[:3]) or "标题三审待编辑复核"
        s5 = 15 if (specific and len(title) <= 32) else 12 if title_has_industry else 9
        if classification.get("sensitiveHits"):
            s5 = max(0, s5 - 5)
        bd = [
            ("经营场景痛点", s1, 25, f"{industry_label} × {pain_label}；痛点是标题 / 摘要初判，真实刚需待微信搜一搜 / 问一问验证"),
            ("业态对象明确", s2, 20, f"标题业态场景判断：{clarity}；需具体到酒店客房、餐饮后厨、KTV 包间等 B 端空间"),
            ("时点机会窗", s3, 20, time_note),
            ("信息增量与证据线索", s4, 20, "只见索引标题 / 摘要，原件、条款与检测数据均未核；时令题需先验证搜索刚需"),
            ("标题三审与写法兑现", s5, 15, f"标题三审初判：{audit_text}；标题是全文第一句，开头第二句直接进现场；编辑改题后复核"),
        ]
        must_verify = classification.get("mustVerify") or []
        gap_labels = ["原文与条款", "具体业态现场", "核验标准", "专业审慎"]
        missing = [
            {
                "label": item.get("label", gap_labels[min(i, len(gap_labels) - 1)]) if isinstance(item, dict) else gap_labels[min(i, len(gap_labels) - 1)],
                "level": "blocker" if i == 0 else "needed",
                "detail": item.get("detail", "待核验") if isinstance(item, dict) else str(item),
            }
            for i, item in enumerate(must_verify[:2])
        ]
        if not missing:
            missing = [
                {"label": "先验证刚需与原文", "level": "blocker", "detail": "打开原文或先用微信搜一搜 / 问一问验证，不把标题当事实。"},
                {"label": "反差角度与来源", "level": "needed", "detail": "核业态痛点与适用规范，补第二个独立来源后再判断能否成稿。"},
            ]
        next_actions = classification.get("nextActions") or [
            "先验证业态里的真实痛点；不要把宣传稿或编辑想象当成刚需。",
            "打开原文 / 找一手依据，核对日期、业态、空间与具体事实。",
            "按“常规切法不讲、只讲反差”重写角度，再过标题三审与专业审慎复核。",
        ]
    elif brand == "xinguoshe":
        s1 = 20 if re.search(r"退休", text) else 16 if re.search(r"\d{2}\s*岁|银发|老人|奶奶|爷爷", title) else 10
        s2 = 18 if re.search(r"坚持|画|刻|种|学|考|巡|做|写|修|守|跑|骑|唱|跳|舞|志愿|手艺|带出|组建|教|讲|书法|直播", title) else 11
        s3 = 18 if (re.search(r"\d{2}\s*岁|20\d{2}年|\d+\s*年|\d+\s*(幅|件|次|座|公里|天|门|节|本)", text)) else 8
        s4 = 8  # 仅有索引摘要
        slice_name = classification.get("slice", "待判")
        s5 = 16 if slice_name != "待判" else 10
        bd = [
            ("身份匹配", s1, 20, "按年龄 / 退休信号自动估计；退休前身份与退休状态待核"),
            ("切片强度", s2, 20, "标题有动作线索；长期性与主切片待读原文"),
            ("数字反差", s3, 20, "标题摘要中出现可核数字；具体口径待原文核验"),
            ("双源完备", s4, 20, "自动扫描只找到 1 条索引来源，未证明独立采写"),
            ("切片密度", s5, 20, f"主切片初判：{slice_name}（仅据标题/摘要，未对近三篇台账）"),
        ]
        missing = [
            {"label": "打开原文并核身份", "level": "blocker", "detail": "核年龄、退休状态、原职业与长期动作；在职者必退。"},
            {"label": "双源与切片", "level": "needed", "detail": "至少两条独立采写链，其中一条权威媒体原创；再对照近三篇切片台账。"},
        ]
        next_actions = [
            f"先对照五切片台账，确认初判方向「{slice_name}」是否成立，再看近三篇是否写重。" if slice_name != "待判" else "标题不足以初判主切片：打开原文，先对照五切片台账找主切片，再决定是否入池。",
            "打开原文，判断是否仍在职、是否超过一年无更新、是不是表彰通稿。",
            "摘出可核数字与至少一处动作细节；不要引用标题里没有的引语。",
            "检索第二采写链；补不齐就只留池，不排稿。",
        ]
    else:
        category = classification.get("category", "待判")
        has_place = bool(CITY_PLACE_RE.search(title) or CITY_PLACE_HZ_RE.search(title) or CITY_PLACE_OUT_RE.search(title))
        s1 = 22 if (category != "待判" and has_place and CITY_CULTURE_RE.search(title)) else 15 if has_place else 9
        s2 = 17 if re.search(r"\d|「|」|《|》|[零一二三四五六七八九十百千万]+(道|届|年|米|种|只|幅|座)", text) else 11
        s3 = 12  # 仅1条检索索引
        age = 99 if age_days is None else age_days
        s4 = 13 if age <= 3 else 10 if age <= 7 else 6
        s5 = 12 if category != "待判" or classification.get("food") or classification.get("outsideCity") else (10 if len(summary) >= 40 else 7)
        bd = [
            ("题材适配", s1, 25, f"标题命中地域与文化对象；四类初判：{category}；吃食初判：{'是' if classification.get('food') else '否'}；外地可发初判：{'是' if classification.get('outsideCity') else '否'}"),
            ("细节浓度", s2, 25, "摘要或标题出现具体数字 / 名词；器物、工序、称呼仍待核"),
            ("可核性", s3, 20, "自动扫描仅有 1 条索引来源，未达两条可核来源"),
            ("此刻性", s4, 15, f"发布时间距今约 {age:.1f} 天" if age_days is not None else "发布时间未识别"),
            ("写法兑现", s5, 15, "摘要长度仅作可写性弱信号；三层受众与“本文新告诉”待编辑判断"),
        ]
        missing = [
            {"label": "打开原文核事实", "level": "blocker", "detail": "核时间、地点、对象、数字；索引标题可能夸张或偏差。"},
            {"label": "两条可核来源", "level": "needed", "detail": "补官方发布 / 本地媒体 / 现场信息；过枪毙测试与配比检查。"},
        ]
        next_actions = [
            f"对照四类初判「{category}」打开原文确认；吃食初判{'为是，先查本期最多 1 张的配比' if classification.get('food') else '为否'}。",
            "核此刻性（时令、档期）与至少两件可指认的细节；不写打卡攻略。",
            "若为吃食，检查本期吃食名额（最多 1 张）与同类是否拥挤。",
        ]
    score = sum(x[1] for x in bd)
    breakdown = [{"label": a, "score": b, "max": c, "note": d} for a, b, c, d in bd]
    return {
        "score": min(score, 100),
        "scoreBreakdown": breakdown,
        "missing": missing,
        "nextActions": next_actions,
    }


def make_live_item(brand: str, raw: dict, probe: dict, now: datetime, score_model: str) -> dict:
    dt: datetime | None = raw.get("dt")
    age_days = round((now - dt).total_seconds() / 86400, 1) if dt else None
    classification = classify_live(brand, raw["title"], raw.get("summary") or "", probe)
    breakdown = _score_and_angle(brand, raw, age_days, probe["label"], classification)
    norm_title = re.sub(r"\s+", "", raw["title"]).lower()
    id_seed = raw.get("link") or raw["title"]
    uid = "live-" + brand + "-" + hashlib.sha1((brand + "|" + norm_title + "|" + id_seed).encode("utf-8")).hexdigest()[:8]
    date_label = (
        dt.strftime("%Y-%m-%d %H:%M") + ("（由链接路径识别）" if raw.get("dateInferred") else "")
        if dt else "时间未识别"
    )
    age_label = f"距今约 {age_days:.1f} 天" if age_days is not None else "发布时间未识别"
    brand_name = BRANDS[brand]["name"]
    link = raw.get("link") or raw.get("rawLink") or ""
    source_group = probe.get("sourceGroup") or probe["label"]
    if brand == "beidirui":
        track_tag = classification.get("trackTag", "A轨·热点")
        industry_label = classification.get("industryLabel", "业态待核")
        pain_label = classification.get("painLabel", "痛点待核")
        signal_label = classification.get("signalLabel", "热点线索")
        contrast = classification.get("contrast", "")
        audit = classification.get("titleAudit") or []
        audit_text = "；".join(f"{a.get('label', '')}：{a.get('state', 'check')}" for a in audit)
        meta_category = f"{track_tag}·{industry_label}"
        tags = ["自动发现", "待核原文", track_tag, industry_label, pain_label]
        verdict_tail = (
            f"按倍迪瑞 2026-12-30 新口径初判：A 轨 · {signal_label}；业态：{industry_label}；痛点：{pain_label}。"
            f"反差方向：{contrast} 标题三审初判（{audit_text}）与专业审慎仍待编辑改题复核；只留线索池，不直接写成稿。"
        )
        rule_fact = f"A轨 · {signal_label}；{industry_label} × {pain_label}；来源分组：{source_group}"
        rule_section = {"title": "倍迪瑞规则 · 双轨初判（2026-12-30）", "items": [
            f"探针归属：{source_group}；查询词：{probe['query']}；AI 剔除与入口初筛通过。",
            f"A 轨初判：{signal_label}；业态：{industry_label}；痛点：{pain_label}。",
            f"常规切法（不讲）：{classification.get('conventional', '')}",
            f"反差方向（先核事实）：{contrast}",
            f"标题三审初判：{audit_text}；标题是全文第一句，开头第二句直接进现场；以编辑改题复核为准。",
            "专业审慎：不编检测数据、不承诺根治、不报产品用量，不碰灾难伤痛敏感；自动扫描不判成稿。",
        ]}
        why_extra = f"新口径初判：A 轨 · {signal_label}；{industry_label} × {pain_label}；反差方向：{contrast}"
    elif brand == "xinguoshe":
        slice_name = classification["slice"]
        meta_category = slice_name if slice_name != "待判" else "切片待判"
        candidates = " / ".join(classification.get("sliceCandidates", [])) or "标题信号不足"
        tags = ["自动发现", "待核原文", meta_category, probe["label"]]
        verdict_tail = (
            f"身份按标题退休 / 60 岁以上信号初筛通过；五切片初判：{slice_name}（仅据标题摘要，未对近三篇台账）。"
            "在职、逝者、政策会议、机构通稿、财经或家庭纠纷已在入口排除；双源与本人身份仍待原文核。"
        )
        rule_fact = f"五切片初判：{slice_name}；候选：{candidates}；六源归属：{source_group}"
        rule_section = {"title": "新果社规则 · 自动初判", "items": [
            f"六源归属：{source_group}；探针查询词：{probe['query']}。",
            f"五切片初判：{slice_name}（{classification.get('sliceConfidence', '待判')}）；候选：{candidates}。只作阅读入口，最终的主 / 辅切片须读原文结合台账。",
            "入口已排除：在职或 50 多岁外聘、逝者缅怀、政策会议、机构办学通稿、境外财经资讯、商业达人、家庭纠纷。",
            "双源与口径仍待核：当前只有 1 条检索索引，不证明权威媒体原创或独立采写；标题 ≠ 事实。",
        ]}
        why_extra = f"规则初判：五切片方向为「{slice_name}」（标题词推断，待读原文与台账确认）。"
    else:
        category = classification["category"]
        meta_category = category if category != "待判" else "四类待判"
        flag_tag = "外地可发·初判" if classification["outsideCity"] else f"吃食{'是' if classification['food'] else '否'}·初判"
        tags = ["自动发现", "待核原文", flag_tag, probe["label"]]
        verdict_tail = (
            f"四类初判：{category}；吃食初判：{'是' if classification['food'] else '否'}；"
            f"外地可发初判：{'是' if classification['outsideCity'] else '否'}。"
            "只按标题词推断；三层受众、枪毙测试、双源可核与三卡配比仍待编辑判断。"
        )
        rule_fact = (
            f"四类初判：{category}；吃食初判：{'是' if classification['food'] else '否'}；"
            f"外地可发初判：{'是' if classification['outsideCity'] else '否'}；城市：{classification.get('city') or '待核'}；"
            f"探针归属：{source_group}"
        )
        scope = probe.get("scope", "")
        scope_label = "杭州主场（只收杭州）" if scope == "local" else "外地可发（只收非杭州明确城市）" if scope == "outside" else "未限定"
        rule_section = {"title": "偏爱规则 · 自动初判", "items": [
            f"地域探针：{scope_label}；归属：{source_group}；查询词：{probe['query']}。",
            f"四类初判：{category}（{classification.get('categoryConfidence', '待判')}）；城市初判：{classification.get('city') or '待核'}；吃食初判：{'是' if classification['food'] else '否'}；外地可发初判：{'是' if classification['outsideCity'] else '否'}。",
            "配比提示（人工台账）：每期 3 张建议卡至少 1 张外地可发；吃食最多 1 张且不超过 3 张的 1/3；风物非食至少一半；四类两周内都出现。自动初判不能替代配比检查。",
            "枪毙测试（已知、三层受众、两条可核来源）与“本文新告诉”仍待编辑判断；时令不等于吃食。",
        ]}
        why_extra = (
            f"规则初判：{category} · 吃食{'是' if classification['food'] else '否'} · "
            f"外地可发{'是' if classification['outsideCity'] else '否'}（仅据标题词，最终读原文）。"
        )
    angle_payload = {
        "lead": "自动扫描只完成“发现”。先打开原文逐项核实，再决定是否值得按账号规则加工成稿。",
        "headlines": [],
        "structure": [],
        "avoid": ["不得把检索标题当事实直接改写。", "不得编造摘要中没有的人物、数字或引语。"],
    }
    gates_payload = [
        {"label": "AI 剔除", "state": "pass", "note": "标题与摘要未命中 AI 词表。"},
        {"label": "入口筛选", "state": "pass", "note": "通过账号关键词初筛，不等于内容质量通过。"},
        {"label": "原文与证据", "state": "pending", "note": "尚未打开原文；事实、日期、对象与来源等级均待核。"},
    ]
    if brand == "beidirui":
        angle_payload = {
            "lead": classification.get("angleLead", "先定一个具体现场，再找情理之中、预料之外的反差。"),
            "headlines": [],
            "structure": [
                f"标题是全文第一句；开头第二句直接进现场：{classification.get('opening', '')}",
                f"反差方向（先核事实）：{classification.get('contrast', '')}",
                f"常规切法不讲：{classification.get('conventional', '')}",
                f"标题改题方向：{classification.get('titleDirection', '')}",
            ],
            "avoid": [
                "不要写成消费者测评、家庭攻略或健康科普。",
                "不要编检测数据、不要承诺根治、不要报产品用量；不碰灾难伤痛与敏感事件。",
                "自动扫描只见标题 / 摘要，原句、数字与具体场景未核前不得直接写稿。",
            ],
        }
        gates_payload = [
            {"label": "AI 剔除", "state": "pass", "note": "标题与摘要未命中 AI 词表。"},
            {"label": "入口筛选", "state": "pass", "note": "通过 B 端业态 + 空间问题 + A 轨动作初筛；不等于能成稿。"},
            {"label": "双轨时点", "state": "pending", "note": "核这条是否真有新动作 / 新事实 / 可用时点；旧闻与常规切法不讲。"},
            {"label": "刚需与原文", "state": "pending", "note": "打开原文，或用微信搜一搜 / 问一问验证真实刚需；补第二独立来源。"},
            {"label": "专业审慎", "state": "pending", "note": "不碰敏感，不编检测数据，不承诺根治，不报产品用量；标题三审复核后再写。"},
        ]
    facts = [
        {"label": "检索标题", "value": raw["title"]},
        {"label": "检索摘要", "value": raw.get("summary") or "（RSS 未返回摘要，需打开原文）"},
        {"label": "发布时间", "value": f"{date_label}（{age_label}）"},
        {"label": "索引来源", "value": f"{raw.get('source') or _host(link) or '索引页面'}（{raw.get('provider') or '新闻检索'}）"},
        {"label": "发现探针", "value": probe["label"]},
        {"label": "证据等级", "value": "C · 检索索引（未打开原文）"},
    ]
    facts.append({"label": "规则初判（自动）", "value": rule_fact})
    return {
        "id": uid,
        "brand": brand,
        "title": raw["title"],
        "rawTitle": raw["title"],
        "dek": (raw.get("summary") or "自动扫描发现线索；尚未取得原文摘要。")[:260],
        "status": "pool",
        "statusLabel": "自动发现 · 待核原文",
        "statusGroup": "reserve",
        "score": breakdown["score"],
        "scoreModel": score_model + "（自动初筛）",
        "scoreBreakdown": breakdown["scoreBreakdown"],
        "verdict": f"自动扫描在「{probe['label']}」探针中发现这条{brand_name}线索，已通过 AI 剔除与入口初筛；{verdict_tail} 未打开原文、未核事实，只作为线索入池，不可直接写成稿。",
        "tags": tags,
        "origin": "live",
        "firstSeen": now.strftime("%Y-%m-%d"),
        "lastChecked": now.strftime("%Y-%m-%d"),
        "isNew": True,
        "carried": False,
        "whyNow": [
            f"发布时间：{date_label}（{age_label}）。",
            f"由每日按账号规则运行的自动探针「{probe['label']}」命中。",
            why_extra,
            "进入线索池只为节省人工翻找；是否写稿仍需补源与编辑判断。",
        ],
        "facts": facts,
        "quote": None,
        "angle": angle_payload,
        "sections": [
            {"title": "自动初筛通过依据", "items": [
                f"探针：{probe['label']}（查询词：{probe['query']}）。",
                f"来源分组：{source_group}。",
                f"AI 剔除：通过（标题与摘要未命中 AI 词表）。",
                f"时效：{age_label}；初筛仅看索引元数据。",
            ]},
            rule_section,
        ],
        "sourceChain": [
            {"name": f"{raw.get('provider') or '新闻检索索引'} · {raw.get('source') or _host(link) or '索引页面'}", "date": dt.strftime("%Y-%m-%d") if dt else "", "level": "C · 检索索引（未核原文）", "role": "线索发现", "url": link, "note": "新闻检索索引，只证明标题 / 摘要被索引；不等同于原媒体一手报道，需打开链接核原文。"},
        ],
        "gates": gates_payload,
        "missing": breakdown["missing"],
        "nextActions": breakdown["nextActions"],
        "risks": [
            "自动抓取只读索引，可能标题党或与账号定位偏差；必须打开原文核验。",
            "若来源为转载/聚合，应追溯原媒体；同链转载不算第二来源。",
            "抓取失败或 0 条命中时只留痕，不补写。",
        ],
        "meta": {
            "probeId": probe["id"], "probeLabel": probe["label"], "query": probe["query"],
            "category": meta_category, "sourceGroup": source_group, "classification": classification,
            "rulesVersion": classification.get("rulesVersion", "2026-12-30") if brand == "beidirui" else "2026-12-29",
            "publishedAt": dt.isoformat() if dt else None, "ageDays": age_days,
            "provider": raw.get("provider") or "", "linkHost": _host(link), "sourceName": raw.get("source") or _host(link),
        },
    }


def scan_all(
    brand_queries: dict[str, list[dict]] | None = None,
    now: datetime | None = None,
    timeout: float = 12.0,
    pause: float = 0.8,
    max_age_days: int = 4,
    fetch_fn: Callable[[str, float], tuple[int | None, bytes, str]] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
) -> dict:
    """逐个探针抓取公开新闻索引；360资讯优先，必应网页 / Google 新闻 RSS 兜底；失败只记状态。"""
    now = (now or datetime.now(SH)).astimezone(SH)
    fetcher = fetch_fn or fetch
    sleeper = sleep_fn or time.sleep
    brand_queries = brand_queries or {b: BRANDS[b]["queries"] for b in BRAND_ORDER}
    probes: list[dict] = []
    started = time.time()
    seen_by_brand: dict[str, set[str]] = {b: set() for b in BRAND_ORDER}
    seen_bigrams_by_brand: dict[str, list[set[str]]] = {b: [] for b in BRAND_ORDER}
    seen_urls_by_brand: dict[str, set[str]] = {b: set() for b in BRAND_ORDER}
    max_unknown_per_probe = 2

    for b in BRAND_ORDER:
        matcher = MATCHERS[b]
        qlist = brand_queries.get(b, [])
        for qd in qlist:
            qid, label, query = qd["id"], qd["label"], qd["q"]
            qmax = int(qd.get("maxAgeDays", max_age_days))
            encoded = urllib.parse.quote_plus(query)
            primary_url = SO_NEWS.format(q=encoded)
            fallback_url = BING_WEB.format(q=encoded, mins=max(1440, int(qmax * 1440)))
            google_url = GOOGLE_NEWS.format(
                q=urllib.parse.quote_plus(f"{query} when:{max(1, qmax)}d")
            )
            t0 = time.time()
            probe: dict[str, Any] = {
                "brand": b, "id": qid, "label": label, "query": query, "maxAgeDays": qmax,
                "scope": qd.get("scope", ""), "sourceGroup": qd.get("sourceGroup", label),
                "signal": qd.get("signal", ""), "track": qd.get("track", "A"),
                "url": primary_url, "fallbackUrl": fallback_url, "googleUrl": google_url,
                "status": "ok", "engine": "", "fetched": 0, "fresh": 0, "matched": 0,
                "aiDropped": 0, "duplicate": 0, "older": 0, "unknown": 0,
                "unknownSkipped": 0, "scopeDropped": 0, "error": "", "durationMs": 0,
                "topTitles": [], "matchedItems": [], "attempts": [],
            }
            accepted: list[dict] = []

            def run_engine(engine_label: str, url: str, parser: Callable[[bytes | str, datetime], list[dict]]) -> dict:
                attempt: dict[str, Any] = {
                    "engine": engine_label, "url": url, "status": "ok", "fetched": 0,
                    "fresh": 0, "matched": 0, "aiDropped": 0, "duplicate": 0, "older": 0,
                    "unknown": 0, "unknownSkipped": 0, "scopeDropped": 0, "error": "", "durationMs": 0,
                }
                et0 = time.time()
                try:
                    code, body, err = fetcher(url, timeout)
                    if code != 200 or not body:
                        raise RuntimeError(err or f"HTTP {code or 'ERR'}")
                    rows = parser(body, now)
                    attempt["fetched"] = len(rows)
                    # 有明确发布时间的优先按新到旧排；无日期条目放在最后且限量。
                    rows.sort(
                        key=lambda r: (1 if r.get("dt") else 0, r["dt"].timestamp() if r.get("dt") else 0),
                        reverse=True,
                    )
                    for row in rows:
                        dt = row.get("dt")
                        age = (now - dt).total_seconds() / 86400 if dt else None
                        if age is not None and age > qmax + 0.05:
                            probe["older"] += 1
                            attempt["older"] += 1
                            continue
                        if dt is None and probe["unknown"] >= max_unknown_per_probe:
                            probe["unknownSkipped"] += 1
                            attempt["unknownSkipped"] += 1
                            continue
                        if dt is not None:
                            probe["fresh"] += 1
                            attempt["fresh"] += 1
                        if is_ai(row["title"], row.get("summary", "")):
                            probe["aiDropped"] += 1
                            attempt["aiDropped"] += 1
                            continue
                        ok, _reason = matcher(row["title"], row.get("summary", ""))
                        if not ok:
                            continue
                        if b == "pianai" and not match_city_scope(qd, row["title"]):
                            probe["scopeDropped"] += 1
                            attempt["scopeDropped"] += 1
                            continue
                        norm = _title_key(row["title"])
                        url_key = normalize_url(row.get("link") or row.get("rawLink") or "")
                        duplicate = norm in seen_by_brand[b] or (bool(url_key) and url_key in seen_urls_by_brand[b])
                        if not duplicate:
                            for old in seen_by_brand[b]:
                                shorter, longer = (norm, old) if len(norm) <= len(old) else (old, norm)
                                if len(shorter) >= 16 and shorter in longer:
                                    duplicate = True
                                    break
                        if not duplicate:
                            grams = _title_bigrams(norm)
                            if len(grams) >= 7:
                                for old_grams in seen_bigrams_by_brand[b]:
                                    inter = len(grams & old_grams)
                                    if inter >= 5 and inter / len(grams | old_grams) >= 0.40:
                                        duplicate = True
                                        break
                        if duplicate:
                            probe["duplicate"] += 1
                            attempt["duplicate"] += 1
                            continue
                        if dt is None:
                            probe["unknown"] += 1
                            attempt["unknown"] += 1
                        seen_by_brand[b].add(norm)
                        seen_bigrams_by_brand[b].append(_title_bigrams(norm))
                        if url_key:
                            seen_urls_by_brand[b].add(url_key)
                        row["provider"] = engine_label
                        accepted.append(row)
                        attempt["matched"] += 1
                        probe["matched"] += 1
                        if len(probe["topTitles"]) < 3:
                            probe["topTitles"].append(row["title"])
                    filtered = (
                        attempt["aiDropped"] + attempt["duplicate"] + attempt["older"]
                        + attempt["unknownSkipped"] + attempt["scopeDropped"]
                    )
                    if attempt["fetched"] == 0:
                        attempt["status"] = "empty"
                    elif attempt["matched"] == 0 and filtered >= attempt["fetched"]:
                        attempt["status"] = "filtered"
                    elif attempt["matched"] == 0:
                        attempt["status"] = "no_match"
                except Exception as e:
                    attempt["status"] = "timeout" if "timed out" in str(e).lower() or "Timeout" in type(e).__name__ else "error"
                    attempt["error"] = str(e)[:220]
                attempt["durationMs"] = int((time.time() - et0) * 1000)
                probe["durationMs"] = int((time.time() - t0) * 1000)
                probe["fetched"] += attempt["fetched"]
                probe["attempts"].append(attempt)
                return attempt

            run_engine("360资讯", primary_url, parse_so_news)
            # 主通道无命中时再用必应网页兜底；有命中就不加倍请求。
            if not accepted:
                if pause and fetch_fn is None:
                    sleeper(pause)
                run_engine("必应网页", fallback_url, parse_bing_web)
            if not accepted:
                if pause and fetch_fn is None:
                    sleeper(pause)
                run_engine("Google新闻RSS", google_url, lambda body, _now: parse_bing_rss(body))

            attempts = probe["attempts"]
            errors = [f"{a['engine']}: {a['error']}" for a in attempts if a["error"]]
            fetched_attempts = [a for a in attempts if a["fetched"] > 0]
            probe["engine"] = " + ".join(
                a["engine"] for a in attempts if a["fetched"] > 0 or (not a["error"] and a["status"] != "error")
            )
            probe["error"] = "; ".join(errors)[:300]
            if accepted:
                probe["status"] = "ok"
            elif not fetched_attempts:
                failed = [a for a in attempts if a["status"] in ("error", "timeout")]
                if failed and len(failed) == len(attempts):
                    probe["status"] = "timeout" if all(a["status"] == "timeout" for a in attempts) else "error"
                else:
                    probe["status"] = "empty"
            else:
                filtered_total = (
                    probe["aiDropped"] + probe["duplicate"] + probe["older"]
                    + probe["unknownSkipped"] + probe["scopeDropped"]
                )
                probe["status"] = "filtered" if filtered_total >= probe["fetched"] and probe["fetched"] > 0 else "no_match"
            probe["matchedItems"] = accepted
            probes.append(probe)
            if pause and fetch_fn is None:
                sleeper(pause)

    # 抓取完成后再物化为线索，避免半途异常留下不完整条目。
    score_models = {b: BRANDS[b]["rules"]["scoreModel"]["name"] for b in BRAND_ORDER}
    items: list[dict] = []
    for probe in probes:
        for row in probe.pop("matchedItems", []):
            items.append(make_live_item(probe["brand"], row, probe, now, score_models[probe["brand"]]))
    return {
        "at": now.isoformat(timespec="seconds"),
        "durationMs": int((time.time() - started) * 1000),
        "probes": probes,
        "items": items,
        "queries": {b: [{"id": q["id"], "label": q["label"], "q": q["q"]} for q in brand_queries.get(b, [])] for b in BRAND_ORDER},
    }
