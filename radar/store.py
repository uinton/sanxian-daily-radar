"""归档、合并与快照写出。

- 新的一天先延续昨天的候选（自动降级为“延续备选 · 待复核”），再加今日自动发现；
- 人工维护的基线条目不会被自动扫描覆盖；
- 即使所有探针失败，也写入失败记录与探测日志，绝不伪造成功。
"""

from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import BRAND_ORDER, BRANDS, SITE, brand_public
from .scanner import SH, _title_key, normalize_url, scan_all
from .seed import build_seed
from .bd_analysis import seasonal_angles

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DAYS_DIR = DATA_DIR / "days"
INDEX_JSON = DATA_DIR / "index.json"
SNAPSHOT_JS = DATA_DIR / "snapshot.js"
MANIFEST_JSON = DATA_DIR / "manifest.json"
ARCHIVE_JS = DATA_DIR / "archive.js"

# 日报是滚动工作台，不把历史线索无限带入今日。
CARRY_WINDOW_DAYS = 3      # 只延续最近 3 天内首次入库的条目
MAX_NEW_PER_BRAND = 6      # 每个品牌单日自动新增上限
ARCHIVE_DAYS = 8           # 当天（最新）+ 前 7 天


def _now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(SH)).astimezone(SH)


def _weekday_cn(d: date) -> str:
    return "周" + "一二三四五六日"[d.weekday()]


def _counts(items: list[dict]) -> dict:
    out = {"action": 0, "reserve": 0, "hold": 0, "drop": 0, "total": 0}
    for it in items:
        out[it.get("statusGroup", "reserve")] = out.get(it.get("statusGroup", "reserve"), 0) + 1
        out["total"] += 1
    return out


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _archive_day_entry(rec: dict) -> dict:
    """某一天在云归档清单里的轻量索引；不携带正文，只用于日期条和回看列表。"""
    runs = rec.get("brandRuns") or {}
    return {
        "date": rec["date"],
        "weekday": rec.get("weekday") or _weekday_cn(date.fromisoformat(rec["date"])),
        "available": True,
        "status": rec.get("status", "ok"),
        "generatedAt": rec.get("generatedAt"),
        "runAt": rec.get("runAt"),
        "total": len(rec.get("items") or []),
        "counts": {b: (runs.get(b) or {}).get("counts", {}) for b in BRAND_ORDER},
        "newLive": {b: (runs.get(b) or {}).get("newLive", 0) for b in BRAND_ORDER},
        "lines": {b: (runs.get(b) or {}).get("verdict", "") for b in BRAND_ORDER},
    }


def _write_archive(data_dir: Path, anchor: date, latest: dict) -> None:
    """写 manifest.json 与 archive.js（当天 + 前 7 天）。

    - 每日快照各自独立保存在 days/YYYY-MM-DD.json，查看某天只加载那一天的完整数据；
    - 缺失 / 失败的日期如实标记，不补写、不拿今天的条目冒充过去；
    - archive.js 是离线 / 首屏回退，页面打开时还会带 cache-busting 拉取最新 JSON。
    """
    days_dir = data_dir / "days"
    window = [(anchor - timedelta(days=offset)).isoformat() for offset in range(ARCHIVE_DAYS)]
    manifest_days: list[dict] = []
    snapshots: dict[str, dict] = {}
    for day in window:
        path = days_dir / f"{day}.json"
        rec = None
        if path.exists():
            try:
                candidate = json.loads(path.read_text(encoding="utf-8"))
                if candidate.get("date") == day and isinstance(candidate.get("items"), list):
                    rec = candidate
            except Exception:
                rec = None
        if rec is None:
            manifest_days.append({
                "date": day,
                "weekday": _weekday_cn(date.fromisoformat(day)),
                "available": False,
                "status": "missing",
                "total": 0,
                "counts": {},
                "newLive": {},
                "lines": {},
            })
            continue
        entry = _archive_day_entry(rec)
        manifest_days.append(entry)
        # archive.js 只做轻量回退（摘要字段）；完整快照始终按天放在 days/*.json，
        # 历史回看只按需拉取那一天，避免首屏回退文件随天数膨胀。
        snapshots[day] = {
            key: entry[key]
            for key in ("date", "weekday", "status", "generatedAt", "total", "lines", "counts", "newLive")
            if key in entry
        }
    meta = {
        "schemaVersion": 1,
        "windowDays": ARCHIVE_DAYS,
        "today": anchor.isoformat(),
        "latestDate": latest.get("date"),
        "updatedAt": latest.get("generatedAt"),
        "runAt": latest.get("runAt"),
        "days": manifest_days,
    }
    atomic_write(data_dir / "manifest.json", json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    bundle = {"meta": meta, "snapshots": snapshots}
    js = (
        "/* 自动生成，请勿手改。含最近 8 天的轻量回退摘要；完整快照按天存放，实时访问按需拉取。 */\n"
        "window.RADAR_ARCHIVE = "
        + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        + ";\nwindow.RADAR_ARCHIVE_UPDATED_AT = "
        + json.dumps(meta.get("updatedAt"))
        + ";\n"
    )
    atomic_write(data_dir / "archive.js", js)
    keep = set(window)
    for old in days_dir.glob("????-??-??.json"):
        if old.stem not in keep:
            try:
                old.unlink()
            except OSError:
                pass


def write_record(record: dict, data_dir: Path | str = DATA_DIR) -> None:
    data_dir = Path(data_dir)
    days_dir = data_dir / "days"
    days_dir.mkdir(parents=True, exist_ok=True)
    day = record["date"]
    pretty = json.dumps(record, ensure_ascii=False, indent=1)
    atomic_write(days_dir / f"{day}.json", pretty + "\n")
    index = deepcopy(record)
    atomic_write(data_dir / "index.json", json.dumps(index, ensure_ascii=False, indent=1) + "\n")
    js = "/* 自动生成，请勿手改。由 scripts/update.py 写入。 */\nwindow.RADAR_DATA = " + json.dumps(index, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\nwindow.RADAR_UPDATED_AT = " + json.dumps(index.get("generatedAt")) + ";\n"
    atomic_write(data_dir / "snapshot.js", js)
    _write_archive(data_dir, date.fromisoformat(day), index)


def load_record(data_dir: Path | str = DATA_DIR) -> dict | None:
    p = Path(data_dir) / "index.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def bootstrap(data_dir: Path | str = DATA_DIR, overwrite: bool = False) -> dict:
    data_dir = Path(data_dir)
    existing = load_record(data_dir)
    if existing and not overwrite:
        return existing
    rec = build_seed()
    write_record(rec, data_dir)
    return rec


def _probe_ok(p: dict) -> bool:
    return p.get("status") in ("ok", "empty", "filtered", "no_match")


def _carry_item(it: dict, today: str) -> dict:
    """把前一天条目降级为延续备选；保留原始 firstSeen 与内容，不改写为今日成稿。"""
    x = deepcopy(it)
    x["firstSeen"] = x.get("firstSeen") or today
    x["lastChecked"] = today
    x["isNew"] = False
    x["origin"] = "live" if x.get("origin") == "live" else x.get("origin", "baseline")
    x["carried"] = True
    tags = list(x.get("tags") or [])
    if "延续" not in tags:
        tags.append("延续")
    x["tags"] = tags
    deadline = (x.get("meta") or {}).get("deadline")
    if deadline and deadline < today:
        x["status"], x["statusGroup"] = "drop", "drop"
        x["statusLabel"] = "已过截止日 · 归档"
        x["verdict"] = "截止 / 开标日期已过，自动归档。" + (x.get("verdict") or "")
        return x
    if x.get("statusGroup") in ("lead", "ready", "next", "action"):
        x["status"] = "watch"
        x["statusGroup"] = "reserve"
        x["statusLabel"] = "延续备选 · 昨日卡片，今日待复核"
    elif x.get("statusGroup") == "hold":
        x["status"] = "hold"
        x["statusGroup"] = "hold"
        x["statusLabel"] = "延续暂缓 · 今日待复核"
    else:
        x["status"] = "watch" if x.get("status") == "watch" else "pool"
        x["statusGroup"] = "reserve"
        old = x.get("statusLabel") or "备选"
        if not old.startswith("延续"):
            x["statusLabel"] = "延续 · " + old
    return x


def _live_item_for_brand(it: dict) -> dict:
    x = deepcopy(it)
    x.setdefault("origin", "live")
    x["isNew"] = True
    x["carried"] = False
    return x


def _mark_failed_no_fabrication(items: list[dict]) -> list[dict]:
    return items  # 失败时不新增任何自动条目


def build_brand_brief(
    brand: str, live_new: list[dict], probes: list[dict], run_status: str, counts: dict, now: datetime | None = None
) -> dict:
    """品牌页“今日扫描台”：源覆盖、自动初筛卡与账号规则初判，全部只读自动结果。"""
    now = _now(now)
    bp = [p for p in probes if p.get("brand") == brand]
    okp = [p for p in bp if _probe_ok(p)]
    seasonal_cards: list[dict] = seasonal_angles(now) if brand == "beidirui" else []
    sources: list[dict] = []
    for s in BRANDS[brand]["rules"].get("sources", []):
        label = s.get("label", "")
        if s.get("mode") == "editorial":
            sources.append({"label": label, "state": "editorial", "tone": "manual", "probes": 0, "ok": 0, "hits": 0,
                            "note": "编辑 / 主动补源，不属自动探针"})
            continue
        if s.get("mode") == "seasonal":
            sources.append({
                "label": label, "state": "seasonal" if seasonal_cards else "clear", "tone": "manual",
                "probes": 0, "ok": 0, "hits": len(seasonal_cards),
                "note": f"本日按月份生成 {len(seasonal_cards)} 个 B 轨时令题眼（非新闻）" if seasonal_cards else "本日无时令题眼",
            })
            continue
        sp = [p for p in bp if p.get("sourceGroup") == label or p.get("label") == label]
        ok = [p for p in sp if _probe_ok(p)]
        hits = sum(int(p.get("matched") or 0) for p in sp)
        if not sp:
            state, tone, note = "missing", "warn", "尚未配置探针"
        elif not ok:
            state, tone, note = "failed", "bad", "探针未取到结果，未补写"
        elif len(ok) < len(sp):
            state, tone, note = "partial", "warn", f"{len(ok)}/{len(sp)} 个探针正常；其余失败未补写"
        elif hits:
            state, tone, note = "hit", "hit", f"命中 {hits} 条线索，待核原文"
        else:
            state, tone, note = "clear", "clear", "探针正常 · 本日无新线索"
        sources.append({"label": label, "state": state, "tone": tone, "probes": len(sp), "ok": len(ok), "hits": hits, "note": note})
    auto_cards = []
    for it in live_new:
        meta = it.get("meta") or {}
        missing = it.get("missing") or []
        auto_cards.append({
            "id": it["id"], "title": it["title"], "score": it.get("score"),
            "pill": meta.get("category") or "自动初筛",
            "probe": meta.get("probeLabel") or "",
            "sourceGroup": meta.get("sourceGroup") or "",
            "firstGap": missing[0].get("label") if missing else "打开原文核验",
        })
    failure_note = f"{len(bp) - len(okp)}/{len(bp)} 个探针失败 / 超时，未补写。" if len(okp) < len(bp) else ""
    if brand == "beidirui":
        headline = (
            f"双轨：A 轨热点探针 {len(okp)}/{len(bp)} 路正常，自动初筛线索 {len(live_new)} 条；"
            f"B 轨本日 {len(seasonal_cards)} 个时令题眼（非新闻）。"
        )
        rule_note = (
            "A 轨只收政策 / 管理、监管行动 / 事件、行业经营 / 场景；B 轨按时令、节点与经营刚需每天给 3 个题眼。"
            "标准是反差：常规切法不讲，只讲“情理之中、预料之外”；标题三审——业态对象明晰（前 6–10 字点名具体业态）、"
            "有实质信息增量（具体后果、反常识病根或硬动作）、自带转发动力（怕踩雷降级或拿去马上能用），"
            "标题是全文第一句，开头第二句直接进现场。B 端专业审慎：不碰灾难伤痛敏感、不做消费者测评与纯科普、"
            "不编检测数据、不承诺根治、不报产品用量。时令题先验证搜索刚需，自动扫描不判成稿。"
        )
        tally = {
            "track": {"A": len(live_new), "B": len(seasonal_cards)},
            "note": "A 轨是政策 / 管理 / 事件热点线索，只入池待核；B 轨是时令 / 节点观察题眼，不是新闻事实，先用微信搜一搜 / 问一问验证刚需。",
        }
        for it in live_new:
            c = (it.get("meta") or {}).get("classification", {})
            key = c.get("signal") or "policy"
            tally[key] = tally.get(key, 0) + 1
    elif brand == "xinguoshe":
        headline = f"六源：5 路自动探针 + 1 路编辑补源；本日自动探针 {len(okp)}/{len(bp)} 路正常，自动初筛人物线索 {len(live_new)} 条。"
        rule_note = "人物稿主线，六源都跑（五路自动 + 编辑主动补源）。按五切片做标题词初判；没有合格人物线索就写“本日无新稿”，不拿政策、旧稿、旧闻凑数。双源是否补齐由编辑核原文后判断。"
        tally = {"slice": {}, "note": "五切片初判只作阅读入口；最终主 / 辅切片须打开原文并结合近三篇台账。"}
        for it in live_new:
            sv = (it.get("meta") or {}).get("classification", {}).get("slice", "待判")
            tally["slice"][sv] = tally["slice"].get(sv, 0) + 1
    else:
        headline = f"杭州主场与外地可发两路扫描；本日自动探针 {len(okp)}/{len(bp)} 路正常，自动初筛四类线索 {len(live_new)} 条。"
        rule_note = "杭州主场与外地可发两路每天照跑；按风物 / 人情 / 景致 / 记忆做标题词初判，并标出吃食与外地可发。时令不等于吃食；具体配比与是否成立，由编辑结合近三篇台账复核。"
        tally = {"category": {}, "food": 0, "outside": 0, "note": "四类 / 吃食 / 外地均为标题词初判，配比仍以人工台账为准；时令不等于吃食。"}
        for it in live_new:
            c = (it.get("meta") or {}).get("classification", {})
            cat = c.get("category", "待判")
            tally["category"][cat] = tally["category"].get(cat, 0) + 1
            if c.get("food"):
                tally["food"] += 1
            if c.get("outsideCity"):
                tally["outside"] += 1
    return {
        "headline": headline,
        "ruleNote": rule_note,
        "sources": sources,
        "autoCards": auto_cards,
        "autoCount": len(live_new),
        "seasonalCards": seasonal_cards,
        "seasonalCount": len(seasonal_cards),
        "tally": tally,
        "failureNote": failure_note,
        "runStatus": run_status,
    }


def build_brand_runs(date_str: str, items: list[dict], now: datetime, prev: dict | None, probes: list[dict], run_status: str) -> dict:
    out: dict[str, Any] = {}
    for b in BRAND_ORDER:
        bitems = [it for it in items if it["brand"] == b]
        counts = _counts(bitems)
        live_new = [it for it in bitems if it.get("origin") == "live" and it.get("isNew") and not it.get("carried")]
        carried_new = [it for it in bitems if it.get("carried")]
        bp = [p for p in probes if p.get("brand") == b]
        okp = [p for p in bp if _probe_ok(p)]
        if b == "beidirui":
            sc = seasonal_angles(now)
            verdict = (
                f"本次 A 轨热点初筛新增 {len(live_new)} 条线索入池待核；延续 {len(carried_new)} 条；"
                f"另按当前时令生成 {len(sc)} 个 B 轨观察题眼（非新闻），先验证刚需再判断能否写成稿。"
            )
        elif b == "xinguoshe":
            verdict = f"本次自动初筛新增 {len(live_new)} 条人物线索入池待核；延续 {len(carried_new)} 条；五切片仅作初判，双源由编辑核原文后判断。"
        else:
            verdict = f"本次自动初筛新增 {len(live_new)} 条四类线索入池待核；延续 {len(carried_new)} 条；四类 / 吃食 / 外地仅作初判，是否可写由编辑复核。"
        if run_status == "failed":
            if b == "beidirui":
                verdict = "A 轨自动扫描本轮失败，未新增热点线索；仅保留延续条目与 B 轨时令观察题（非新闻），失败已留痕。"
            else:
                verdict = "本轮自动扫描全部失败，未新增自动线索；仅保留延续条目并留痕。"
        out[b] = {
            "counts": counts,
            "verdict": verdict,
            "run": now.strftime("%H:%M"),
            "itemIds": [it["id"] for it in bitems],
            "probes": {"total": len(bp), "ok": len(okp), "failed": len(bp) - len(okp)},
            "newLive": len(live_new),
            "carried": len(carried_new),
            "brief": build_brand_brief(b, live_new, probes, run_status, counts, now),
        }
    return out


def _history_entry(record: dict, live_items: list[dict], run_status: str) -> dict:
    date_str = record["date"]
    sums: dict[str, list[str]] = {}
    counts: dict[str, Any] = {}
    for b in BRAND_ORDER:
        bitems = [it for it in record["items"] if it["brand"] == b]
        live_new = [it for it in bitems if it.get("origin") == "live" and it.get("isNew") and not it.get("carried")]
        carried = [it for it in bitems if it.get("carried")]
        lines: list[str] = []
        if run_status == "failed":
            lines.append("自动扫描失败，未新增线索，未补写。")
        else:
            lines.append(f"自动新增 {len(live_new)} 条线索入池待核" + ("：" + "；".join(it["title"][:34] for it in live_new[:3]) + (" 等" if len(live_new) > 3 else "") if live_new else "。"))
        if carried:
            lines.append(f"延续昨日候选 / 备选 {len(carried)} 条（昨日卡片已降为待复核）。")
        sums[b] = lines
        counts[b] = {"new": len(live_new), "carried": len(carried), "total": len(bitems)}
    return {
        "date": date_str,
        "weekday": _weekday_cn(date.fromisoformat(date_str)),
        "status": run_status,
        "source": "auto_scan",
        "generatedAt": record["generatedAt"],
        "counts": counts,
        "summaries": sums,
        "note": "自动扫描；新增仅指进入线索池，不等于过审成稿。",
    }


def integrate_scan(prev: dict, scan: dict, now: datetime | None = None) -> dict:
    """把一轮 scan_all 结果整合进日记录；同一天重跑则更新当日，跨天则延续前日。"""
    now = _now(now)
    today = now.strftime("%Y-%m-%d")
    probes = deepcopy(scan.get("probes", []))
    live_items = [deepcopy(x) for x in scan.get("items", [])]
    same_day = prev.get("date") == today
    ok_probes = sum(1 for p in probes if _probe_ok(p))
    run_status = "ok" if ok_probes > 0 else "failed"
    if ok_probes < len(probes) and ok_probes > 0:
        run_status = "partial"
    # 历史状态只区分 ok / partial / failed（seed 历史另有 archive / missing）。
    hist_status = "ok" if run_status == "ok" else ("failed" if run_status == "failed" else "partial")

    base_items: list[dict] = []
    current_probe_ids = {p.get("id") for p in probes if p.get("id")}
    for it in prev.get("items", []):
        if same_day:
            # 规则/探针调整后，同一天重跑不应让旧配置的自动线索继续留在池子里。
            if (
                it.get("origin") == "live"
                and current_probe_ids
                and (it.get("meta") or {}).get("probeId") not in current_probe_ids
            ):
                continue
            base_items.append(deepcopy(it))
        else:
            first = str(it.get("firstSeen") or prev.get("date") or today)[:10]
            try:
                age_days = (date.fromisoformat(today) - date.fromisoformat(first)).days
            except ValueError:
                age_days = 0
            if age_days > CARRY_WINDOW_DAYS:
                continue
            if it.get("statusGroup") in ("action", "reserve", "hold") or it.get("status") in ("lead", "ready", "next", "pool", "watch", "hold"):
                if it.get("statusGroup") != "drop":
                    base_items.append(_carry_item(it, today))

    if run_status != "failed":
        existing_ids = {it["id"] for it in base_items}
        existing_titles = {(it["brand"], _title_key(it.get("rawTitle") or it.get("title") or "")) for it in base_items}
        existing_urls = {
            (it["brand"], normalize_url(s.get("url") or ""))
            for it in base_items for s in (it.get("sourceChain") or []) if s.get("url")
        }
        new_counts = {b: 0 for b in BRAND_ORDER}
        for li in sorted(live_items, key=lambda x: -(x.get("score") or 0)):
            if li["id"] in existing_ids:
                continue
            key = (li["brand"], _title_key(li.get("rawTitle") or li.get("title") or ""))
            urls = [normalize_url(s.get("url") or "") for s in (li.get("sourceChain") or []) if s.get("url")]
            if key in existing_titles or any((li["brand"], u) in existing_urls for u in urls if u):
                continue
            if new_counts.get(li["brand"], 0) >= MAX_NEW_PER_BRAND:
                continue
            base_items.append(_live_item_for_brand(li))
            existing_ids.add(li["id"])
            existing_titles.add(key)
            existing_urls.update((li["brand"], u) for u in urls if u)
            new_counts[li["brand"]] = new_counts.get(li["brand"], 0) + 1
    else:
        live_items = []

    # 顺序：按品牌顺序，action 在前，分数高在前，drop 后置。
    order_idx = {b: i for i, b in enumerate(BRAND_ORDER)}
    group_rank = {"action": 0, "reserve": 1, "hold": 2, "drop": 3}
    base_items.sort(key=lambda x: (order_idx.get(x.get("brand"), 9), group_rank.get(x.get("statusGroup"), 9), -(x.get("score") or 0)))

    weekdays = "一二三四五六日"
    date_str = today
    partial_note = f"自动扫描完成：{ok_probes}/{len(probes)} 个探针正常返回；新增 {sum(1 for it in base_items if it.get('origin') == 'live' and it.get('isNew') and not it.get('carried'))} 条线索池条目。"
    record: dict[str, Any] = {
        "schemaVersion": 2,
        "date": date_str,
        "weekday": "周" + weekdays[date.fromisoformat(today).weekday()],
        "latestDate": date_str,
        "runAt": now.strftime("%Y-%m-%d %H:%M"),
        "generatedAt": now.isoformat(timespec="seconds"),
        "status": run_status,
        "runLabel": "每日自动扫描",
        "sourceNote": partial_note,
        "site": SITE,
        "brands": brand_public(),
        "order": BRAND_ORDER,
        "items": base_items,
        "probes": probes,
        "queries": scan.get("queries", {}),
        "scanDurationMs": scan.get("durationMs"),
    }
    record["brandRuns"] = build_brand_runs(date_str, base_items, now, prev, probes, run_status)
    hist = [h for h in deepcopy(prev.get("history", [])) if h.get("date") != today]
    hist.append(_history_entry(record, live_items, hist_status))
    hist.sort(key=lambda h: h.get("date", ""), reverse=True)
    record["history"] = hist
    return record


def run_live(now: datetime | None = None, data_dir: Path | str = DATA_DIR, fetcher=None, queries=None, pause: float = 0.65, timeout: float = 10.0) -> dict:
    """执行一轮真实扫描并写出快照。测试可注入 fetcher。"""
    now = _now(now)
    prev = load_record(data_dir)
    if prev is None:
        prev = build_seed()
        write_record(prev, data_dir)
    scan = scan_all(brand_queries=queries, now=now, timeout=timeout, pause=pause, fetch_fn=fetcher)
    record = integrate_scan(prev, scan, now=now)
    write_record(record, data_dir)
    return record
