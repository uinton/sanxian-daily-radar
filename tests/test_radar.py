"""Regression tests for the scanner, AI filter and daily integration rules."""

from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from radar.scanner import (
    SH,
    _date_from_url,
    _title_key,
    classify_bd,
    classify_city,
    classify_xg,
    is_ai,
    match_bd,
    match_city,
    match_city_scope,
    match_xg,
    parse_bing_rss,
    parse_so_news,
    scan_all,
    seasonal_angles,
)
from radar.config import BRANDS
from radar.seed import build_seed
from radar.store import MAX_NEW_PER_BRAND, build_brand_brief, build_brand_runs, integrate_scan, write_record


NOW = datetime(2026, 12, 29, 20, 0, tzinfo=SH)


def _so_card(title: str, url: str, time_label: str = "", summary: str = "") -> str:
    return (
        f'<li class="res-list" data-url="{url}">'
        f'<a title="{title}" href="{url}">{title}</a>'
        f'<p class="summary">{summary}</p><cite class="sitename">测试来源</cite>'
        f'<span class="time">{time_label}</span></li>'
    )


class ScannerTests(unittest.TestCase):
    def test_ai_filter_uses_word_boundaries(self) -> None:
        self.assertTrue(is_ai("AI 眼镜新品发布"))
        self.assertTrue(is_ai("AIGC 海报工具上线"))
        self.assertTrue(is_ai("用 Artificial Intelligence 做图"))
        self.assertFalse(is_ai("mail order catalogue"))
        self.assertFalse(is_ai("普通医院空调清洗招标"))

    def test_url_date_inference(self) -> None:
        cases = {
            "https://www.chinanews.com/tp/2026/12-25/10755060.shtml": "2026-12-25",
            "http://www.zj.chinanews.com.cn/jzkzj/2026-12-22/detail-x.shtml": "2026-12-22",
            "http://tour.youth.cn/xw/202601/t20260125_16480159.htm": "2026-01-25",
            "https://www.cfen.com.cn/zcgg/202612/t20261225_921132.html": "2026-12-25",
            "http://m.cyol.com/gb/lvyou/articles/2026-12/24/content_x.html": "2026-12-24",
        }
        for url, expected in cases.items():
            dt = _date_from_url(url, NOW)
            self.assertIsNotNone(dt, url)
            self.assertEqual(dt.strftime("%Y-%m-%d"), expected, url)
        self.assertIsNone(_date_from_url("https://example.com/a/12345678.html", NOW))

    def test_so_news_parser_and_title_key(self) -> None:
        html = "<ul>" + _so_card("杭州 某 市集 开市", "https://example.com/a/20261228/1.html", "2天前") + "</ul>"
        rows = parse_so_news(html, NOW)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "杭州 某 市集 开市")
        self.assertEqual(rows[0]["provider"], "360资讯")
        self.assertFalse(rows[0]["dateInferred"])
        self.assertEqual(_title_key("杭州 某 市集 开市！"), _title_key("杭州某市集开市"))

    def test_targeted_matchers_reject_known_noise(self) -> None:
        self.assertFalse(match_bd("2026空调热卖榜单 租房族小空间不直吹舒适之选", "")[0])
        self.assertFalse(match_bd("这台挂机 把空调清洗从家务日历中删除!1月1日上市", "")[0])
        self.assertFalse(match_bd("某医院中央空调清洗消毒采购项目招标公告", "")[0])
        self.assertTrue(match_bd("某医院中央空调通风系统清洗消毒监督抽检通报", "")[0])
        self.assertFalse(match_xg("八旬退休老校长失联3月,最后监控画面令人心疼", "")[0])
        self.assertTrue(match_xg("75岁钟老师带出6支银发模特队", "")[0])
        self.assertFalse(match_city("各地特色活动+多彩民俗喜迎冬至", "浙江等地举办民俗活动")[0])
        self.assertTrue(match_city("浙江镇海:澥浦冬至文化系列活动启幕", "")[0])

    def test_new_brand_rules_reject_old_noise_and_classify(self) -> None:
        hospital = "某医院中央空调通风系统清洗消毒采购项目招标公告"
        self.assertFalse(match_bd(hospital, "")[0])
        self.assertTrue(match_bd("哈市公布公共场所卫生投诉举报电话", "")[0])
        self.assertTrue(match_bd("公共场所控烟执法检查：KTV包间违规吸烟被罚", "")[0])
        self.assertTrue(match_bd("餐饮油烟整治：后厨净化器装了为何前厅仍有味", "")[0])
        cls = classify_bd("新余两起住宿场所处罚：1900元罚单为何不是空气稿", "")
        self.assertEqual(cls["rulesVersion"], "2026-12-30")
        self.assertEqual(cls["signal"], "enforcement")
        self.assertEqual(classify_bd("山东公布公共场所卫生监督范围，2027年1月实施")["signal"], "policy")
        self.assertEqual(classify_bd("张家口经开区城管局常态化整治餐饮油烟")["signal"], "enforcement")
        self.assertTrue(cls["conventional"])
        self.assertTrue(cls["contrast"])
        self.assertEqual(cls["industryLabel"], "酒店 / 宾馆客房")
        seasonal = seasonal_angles(NOW)
        self.assertEqual(len(seasonal), 3)
        self.assertTrue(all(c["track"] == "B" and c["isNews"] is False for c in seasonal))
        self.assertTrue(all(c["title"] and c["contrast"] and c["searchHints"] for c in seasonal))
        self.assertFalse(match_xg("摩根大通CEO退休", "")[0])
        self.assertFalse(match_xg("53岁外聘老师在老年大学任教", "")[0])
        self.assertTrue(match_xg("75岁钟老师带出6支银发模特队", "")[0])
        self.assertEqual(classify_xg("75岁钟老师带出6支银发模特队")["slice"], "微小连接")
        self.assertEqual(classify_xg("银发知播杨维云：退休教师直播间教识字")["slice"], "待判")
        self.assertFalse(match_bd("玉门酒店公共卫生检测报告办理:GB 37488指标与许可年审说明", "")[0])
        self.assertFalse(match_bd("翔安国际机场获海关核发首张《国境口岸卫生许可证》", "")[0])
        # 工作成效 / 培训考核 / 会议通稿不是 B 端选题，哪怕命中业态与卫生词也不收。
        self.assertFalse(match_bd("卫生监督与传染病防控联动 护航冰雪旅游安全", "")[0])
        self.assertFalse(match_bd("哈市开展“蓝盾护游”公共场所卫生监督实景考核", "")[0])
        self.assertFalse(match_bd("全市餐饮油烟整治专班工作调度会召开 江韬主持并讲话", "")[0])
        self.assertFalse(match_bd("问:《公共场所卫生监督量化分级管理指南》制定依据和使用范围是什么?", "")[0])
        self.assertTrue(match_bd("哈市公布公共场所卫生投诉举报电话", "")[0])
        self.assertTrue(match_bd("张家口经开区城管局常态化整治餐饮油烟", "")[0])
        self.assertFalse(match_xg("68岁退休教师任物业副主任,与商户争吵后猝死!家属收4万人道主义赔偿", "")[0])
        self.assertTrue(match_city_scope({"scope": "local"}, "杭州西湖晨雾"))
        self.assertFalse(match_city_scope({"scope": "local"}, "绍兴安昌腊月风情节"))
        self.assertTrue(match_city_scope({"scope": "outside"}, "绍兴安昌腊月风情节"))
        self.assertFalse(match_city_scope({"scope": "outside"}, "杭州西湖晨雾"))
        food = classify_city("绍兴安昌腊月风情节：酱鸭飘香", "冬酿黄酒开缸")
        self.assertTrue(food["food"])
        self.assertTrue(food["outsideCity"])
        self.assertEqual(food["category"], "风物")
        scene = classify_city("杭州西湖晨雾")
        self.assertEqual(scene["category"], "景致")
        self.assertFalse(scene["food"])
        self.assertFalse(scene["outsideCity"])

    def test_beidirui_title_audit_uses_b_side_three_checks(self) -> None:
        cls = classify_bd("酒店客房卫生间不洁被罚9000元：布草混洗为何成通病", "")
        labels = [a["label"] for a in cls["titleAudit"]]
        self.assertEqual(labels, ["业态对象明晰", "有实质信息增量", "自带转发动力"])
        self.assertTrue(all(a["state"] in ("pass", "check", "risk") for a in cls["titleAudit"]))
        self.assertEqual(cls["titleAudit"][0]["state"], "pass")
        self.assertIn("业态对象明晰", " ".join(cls["nextActions"]))

    def test_beidirui_seasonal_track_changes_with_season(self) -> None:
        winter = seasonal_angles(datetime(2026, 12, 30, 8, 0, tzinfo=SH))
        summer = seasonal_angles(datetime(2026, 7, 15, 8, 0, tzinfo=SH))
        self.assertEqual(len(winter), 3)
        self.assertEqual(len(summer), 3)
        self.assertNotEqual({c["title"] for c in winter}, {c["title"] for c in summer})
        self.assertTrue(any("暖气" in c["title"] or "空调" in c["title"] for c in winter + summer))
        self.assertTrue(all(c["isNews"] is False and c["track"] == "B" and c["titleAudit"] for c in winter + summer))

    def test_scan_primary_dedupes_and_drops_ai_stale_ads(self) -> None:
        url = "https://example.com/news/20261228/1.html"
        title = "某医院中央空调通风系统清洗消毒监督抽检通报"
        cards = "".join([
            _so_card(title, url, "1天前"),
            _so_card(title, url, "1天前"),
            _so_card("AI赋能医院中央空调通风系统清洗消毒监督抽检通报", "https://example.com/news/20261228/2.html", "1天前"),
            _so_card(title + "（旧）", "https://example.com/news/20261201/3.html", ""),
            _so_card("2026空调热卖榜单 租房族小空间不直吹舒适之选", "https://example.com/news/20261228/4.html", "1天前"),
        ])
        html = f"<ul>{cards}</ul>"
        calls: list[str] = []

        def fake_fetch(req: str, timeout: float = 10.0):
            calls.append(req)
            return 200, html if "news.so.com" in req else "<html></html>", ""

        scan = scan_all(
            brand_queries={"beidirui": [{"id": "t", "label": "test", "q": "公共场所 卫生监督", "maxAgeDays": 4}]},
            now=NOW,
            fetch_fn=fake_fetch,
        )
        probe = scan["probes"][0]
        self.assertEqual(probe["status"], "ok")
        self.assertEqual(probe["fetched"], 5)
        self.assertEqual(probe["aiDropped"], 1)
        self.assertEqual(probe["duplicate"], 1)
        self.assertEqual(probe["older"], 1)
        self.assertEqual(probe["matched"], 1)
        self.assertEqual(len(scan["items"]), 1)
        self.assertEqual(scan["items"][0]["brand"], "beidirui")
        self.assertEqual(scan["items"][0]["sourceChain"][0]["url"], url)
        # 有命中时不需要再调用 Bing。
        self.assertTrue(all("news.so.com" in c for c in calls))

    def test_scan_soft_dedupes_same_event_with_different_wording(self) -> None:
        cards = "".join([
            _so_card("浙江绍兴黄酒冬酿忙", "https://example.com/news/20261228/a.html", "1天前"),
            _so_card("浙江绍兴:冬酿黄酒飘香", "https://example.com/news/20261228/b.html", "1天前"),
        ])
        html = f"<ul>{cards}</ul>"

        def fake_fetch(req: str, timeout: float = 10.0):
            return 200, html if "news.so.com" in req else "<html></html>", ""

        scan = scan_all(
            brand_queries={"pianai": [{"id": "p", "label": "test", "q": "绍兴 冬酿", "maxAgeDays": 4}]},
            now=NOW,
            fetch_fn=fake_fetch,
        )
        self.assertEqual(scan["probes"][0]["matched"], 1)
        self.assertEqual(scan["probes"][0]["duplicate"], 1)
        self.assertEqual(len(scan["items"]), 1)

    def test_google_news_rss_parser_strips_source_suffix(self) -> None:
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            '<item><title>75岁钟老师带出6支银发模特队 - 新华社</title>'
            '<link>https://news.google.com/rss/articles/abc</link>'
            '<description>测试摘要</description>'
            '<pubDate>Mon, 28 Dec 2026 08:00:00 GMT</pubDate>'
            '<source url="https://www.news.cn/">新华社</source></item>'
            '</channel></rss>'
        ).encode("utf-8")
        rows = parse_bing_rss(xml)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "75岁钟老师带出6支银发模特队")

    def test_scan_falls_back_to_google_news_rss_when_so_and_bing_empty(self) -> None:
        rss = (
            '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            '<item><title>75岁钟老师带出6支银发模特队 - 新华社</title>'
            '<link>https://example.com/g/20261228/1.html</link>'
            '<description>退休教师组建银发模特队</description>'
            '<pubDate>Mon, 28 Dec 2026 08:00:00 GMT</pubDate>'
            '<source url="https://www.news.cn/">新华社</source></item>'
            '</channel></rss>'
        ).encode("utf-8")
        calls: list[str] = []

        def fake_fetch(req: str, timeout: float = 10.0):
            calls.append(req)
            if "news.so.com" in req:
                return 200, "<html><body>暂无结果</body></html>", ""
            if "bing.com" in req:
                return 200, "<html><body></body></html>", ""
            if "news.google.com" in req:
                return 200, rss, ""
            return 404, "", "not found"

        scan = scan_all(
            brand_queries={"xinguoshe": [{"id": "xg-t", "label": "test", "q": "退休 人物", "maxAgeDays": 7}]},
            now=NOW,
            fetch_fn=fake_fetch,
            pause=0,
        )
        probe = scan["probes"][0]
        engines = [a["engine"] for a in probe["attempts"]]
        self.assertEqual(engines, ["360资讯", "必应网页", "Google新闻RSS"])
        self.assertEqual(probe["status"], "ok")
        self.assertEqual(probe["matched"], 1)
        self.assertEqual(len(scan["items"]), 1)
        self.assertEqual(scan["items"][0]["title"], "75岁钟老师带出6支银发模特队")
        self.assertTrue(any("news.google.com" in c for c in calls))


def _live_item(item_id: str, brand: str = "beidirui", title: str = "测试线索", url: str = "", score: int = 60) -> dict:
    return {
        "id": item_id,
        "brand": brand,
        "title": title,
        "rawTitle": title,
        "summary": title,
        "status": "pool",
        "statusLabel": "自动发现 · 待核原文",
        "statusGroup": "reserve",
        "score": score,
        "tags": ["自动发现"],
        "sourceChain": [{"name": "测试来源", "url": url}] if url else [],
        "facts": [],
        "meta": {},
        "origin": "live",
        "isNew": True,
        "carried": False,
        "firstSeen": "2026-12-30",
        "lastChecked": "2026-12-30",
    }


class IntegrationTests(unittest.TestCase):
    def _scan(self, items: list[dict]) -> dict:
        probes = [
            {"brand": b, "status": "ok", "id": f"{b}-t", "label": "test", "query": "q"}
            for b in ("beidirui", "xinguoshe", "pianai")
        ]
        return {"probes": probes, "items": items, "queries": {}, "durationMs": 1}

    def test_live_is_capped_and_deduplicated_against_existing_urls(self) -> None:
        prev = build_seed()
        title = "某医院中央空调清洗消毒采购项目招标公告"
        prev["items"].append(_live_item("live-old", title="测试医院中央空调招标", url="https://example.com/a.html", score=80))
        items = [_live_item("live-dup", title="另一个标题的同一链接", url="https://example.com/a.html", score=99)]
        items += [_live_item(f"live-{i}", title=f"某养老院中央空调维保服务采购项目{i}招标公告", url=f"https://example.com/{i}.html", score=70 - i) for i in range(8)]
        rec = integrate_scan(copy.deepcopy(prev), self._scan(items), NOW + timedelta(days=1))
        live_new = [it for it in rec["items"] if it["id"].startswith("live-") and it.get("isNew")]
        self.assertEqual(len(live_new), MAX_NEW_PER_BRAND)
        self.assertNotIn("live-dup", {it["id"] for it in rec["items"]})

    def test_carry_window_drops_old_items(self) -> None:
        prev = build_seed()
        for it in prev["items"]:
            it["firstSeen"] = "2026-12-20"
        rec = integrate_scan(copy.deepcopy(prev), self._scan([_live_item("live-new", title="某医院中央空调清洗消毒招标公告")]), NOW + timedelta(days=1))
        self.assertFalse(any(it.get("carried") for it in rec["items"]))
        self.assertEqual(len([it for it in rec["items"] if it.get("origin") == "live"]), 1)

    def test_failed_scan_adds_no_fabricated_items(self) -> None:
        prev = build_seed()
        for it in prev["items"]:
            it["firstSeen"] = "2026-12-20"
        scan = {"probes": [{"brand": "beidirui", "status": "failed", "id": "x", "label": "x", "query": "q"}],
                "items": [_live_item("live-x", title="不应出现")], "queries": {}, "durationMs": 1}
        rec = integrate_scan(copy.deepcopy(prev), scan, NOW + timedelta(days=1))
        self.assertEqual(rec["status"], "failed")
        self.assertFalse([it for it in rec["items"] if it["id"] == "live-x"])

    def test_same_day_rerun_drops_auto_items_from_removed_probes(self) -> None:
        prev = build_seed()
        prev["date"] = NOW.strftime("%Y-%m-%d")
        old = _live_item("live-old-rule", title="旧规则留下的餐饮油烟线索")
        old["meta"] = {"probeId": "beidirui-old-probe"}
        keep = _live_item("live-current-rule", title="当前规则仍在跑的公共场所卫生线索")
        keep["meta"] = {"probeId": "beidirui-t"}
        prev["items"].extend([old, keep])
        rec = integrate_scan(prev, self._scan([]), NOW)
        ids = {it["id"] for it in rec["items"]}
        self.assertNotIn("live-old-rule", ids)
        self.assertIn("live-current-rule", ids)

    def test_brand_brief_reports_source_states_and_auto_only_leads(self) -> None:
        sources = BRANDS["xinguoshe"]["rules"]["sources"]
        probes = []
        auto_sources = [s for s in sources if s.get("mode") != "editorial"]
        for i, s in enumerate(auto_sources):
            probes.append({
                "brand": "xinguoshe", "id": f"p{i}", "label": s["label"], "sourceGroup": s["label"],
                "query": "q", "status": "ok" if i == 0 else ("failed" if i == 1 else "no_match"),
                "matched": 1 if i == 0 else 0,
            })
        live = _live_item("live-xg-1", "xinguoshe", "75岁钟老师带出6支银发模特队", score=62)
        live["meta"] = {"category": "微小连接", "probeLabel": auto_sources[0]["label"], "sourceGroup": auto_sources[0]["label"],
                        "classification": {"slice": "微小连接"}}
        brief = build_brand_brief("xinguoshe", [live], probes, "ok", {})
        self.assertEqual(len(brief["sources"]), len(sources))
        by_label = {s["label"]: s for s in brief["sources"]}
        self.assertEqual(by_label[auto_sources[0]["label"]]["state"], "hit")
        self.assertEqual(by_label[auto_sources[1]["label"]]["state"], "failed")
        self.assertEqual(by_label[auto_sources[2]["label"]]["state"], "clear")
        manual = [s for s in sources if s.get("mode") == "editorial"][0]
        self.assertEqual(by_label[manual["label"]]["state"], "editorial")
        self.assertEqual(len(brief["autoCards"]), 1)
        self.assertEqual(brief["autoCards"][0]["id"], "live-xg-1")
        self.assertEqual(brief["tally"]["slice"]["微小连接"], 1)
        self.assertIn("1/5", brief["failureNote"])
        self.assertIn("不拿政策、旧稿", brief["ruleNote"])

    def test_beidirui_brief_has_dual_track_and_seasonal_cards(self) -> None:
        brief = build_brand_brief("beidirui", [], [], "ok", {}, NOW)
        self.assertEqual(brief["seasonalCount"], 3)
        self.assertEqual(len(brief["seasonalCards"]), 3)
        self.assertTrue(all(c.get("isNews") is False and c.get("track") == "B" for c in brief["seasonalCards"]))
        self.assertEqual(brief["tally"]["track"], {"A": 0, "B": 3})
        self.assertTrue(any(s.get("state") == "seasonal" for s in brief["sources"]))
        self.assertTrue(any(s.get("state") == "editorial" for s in brief["sources"]))
        self.assertIn("A 轨", brief["headline"])
        self.assertIn("B 轨", brief["headline"])

    def test_scan_does_not_depend_on_publish_day(self) -> None:
        """Daily scanning runs by brand rules only; weekday must not alter results or wording."""
        items = copy.deepcopy(build_seed()["items"])
        probes = []
        for b in ("beidirui", "xinguoshe", "pianai"):
            for q in BRANDS[b]["queries"]:
                probes.append({
                    "brand": b, "id": q["id"], "label": q["label"], "sourceGroup": q["sourceGroup"],
                    "query": q["q"], "status": "ok", "matched": 0,
                })
        tuesday = build_brand_runs("2026-12-29", items, NOW, None, probes, "ok")
        saturday = build_brand_runs("2027-01-02", items, NOW, None, probes, "ok")
        for b in ("beidirui", "xinguoshe", "pianai"):
            self.assertNotIn("cadence", BRANDS[b])
            self.assertNotIn("publishRule", BRANDS[b])
            self.assertNotIn("cadenceNote", BRANDS[b]["rules"])
            self.assertNotIn("isPushDay", tuesday[b])
            self.assertNotIn("pushNote", tuesday[b])
            self.assertEqual(tuesday[b]["verdict"], saturday[b]["verdict"])
            self.assertEqual(tuesday[b]["counts"], saturday[b]["counts"])
            self.assertEqual(tuesday[b]["brief"], saturday[b]["brief"])
            note = saturday[b]["brief"]["ruleNote"]
            for word in ("发稿", "周六", "周三", "周二"):
                self.assertNotIn(word, note)

    def test_baseline_seed_has_no_publish_day_logic(self) -> None:
        seed = build_seed()
        for b in ("beidirui", "xinguoshe", "pianai"):
            run = seed["brandRuns"][b]
            self.assertNotIn("isPushDay", run)
            self.assertNotIn("pushNote", run)
            self.assertNotIn("发稿", run["verdict"])
        blob = json.dumps(seed["items"], ensure_ascii=False)
        for word in ("周三", "周二", "周六", "发稿日", "pushWindow"):
            self.assertNotIn(word, blob)

    def test_archive_keeps_latest_plus_seven_days_and_marks_missing_days(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 先写入窗口外的旧日，验证后续写入会自动清理超过 8 天的日快照。
            old = build_seed()
            old["date"] = "2026-12-20"
            old["generatedAt"] = "2026-12-20T07:35:00+08:00"
            write_record(old, root)
            for day, status in [("2026-12-29", "ok"), ("2026-12-30", "partial"), ("2027-01-05", "ok")]:
                rec = build_seed()
                rec["date"] = day
                rec["generatedAt"] = f"{day}T07:35:00+08:00"
                rec["status"] = status
                write_record(rec, root)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schemaVersion"], 1)
            self.assertEqual(manifest["windowDays"], 8)
            self.assertEqual(manifest["today"], "2027-01-05")
            self.assertEqual(manifest["latestDate"], "2027-01-05")
            self.assertEqual([d["date"] for d in manifest["days"]], [
                "2027-01-05", "2027-01-04", "2027-01-03", "2027-01-02",
                "2027-01-01", "2026-12-31", "2026-12-30", "2026-12-29",
            ])
            by_date = {d["date"]: d for d in manifest["days"]}
            self.assertTrue(by_date["2027-01-05"]["available"])
            self.assertTrue(by_date["2026-12-30"]["available"])
            self.assertTrue(by_date["2026-12-29"]["available"])
            self.assertFalse(by_date["2027-01-02"]["available"])
            self.assertEqual(by_date["2027-01-02"]["status"], "missing")
            self.assertEqual(by_date["2026-12-30"]["status"], "partial")
            self.assertIn("beidirui", by_date["2027-01-05"]["lines"])
            self.assertFalse((root / "days" / "2026-12-20.json").exists())
            self.assertFalse((root / "days" / "2027-01-02.json").exists())
            archive_js = (root / "archive.js").read_text(encoding="utf-8")
            m = re.search(r"window\.RADAR_ARCHIVE = (\{.*?\});\n", archive_js, re.S)
            self.assertIsNotNone(m)
            archive = json.loads(m.group(1))
            self.assertEqual(archive["meta"]["windowDays"], 8)
            self.assertEqual(set(archive["snapshots"].keys()), {"2026-12-29", "2026-12-30", "2027-01-05"})
            self.assertNotIn("items", archive["snapshots"]["2027-01-05"])
            self.assertIn("beidirui", archive["snapshots"]["2027-01-05"]["lines"])
            self.assertLess((root / "archive.js").stat().st_size, 120_000)


if __name__ == "__main__":
    unittest.main()
