#!/usr/bin/env python3
"""运行一轮热点扫描并写出本地数据快照。

用法：
  python3 scripts/update.py             # 真实扫描，合并、归档、生成快照
  python3 scripts/update.py --check     # 只检查当前索引，不联网、不写文件
  python3 scripts/update.py --bootstrap # 用人工基线重置 2026-12-29 种子（谨慎）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from radar.config import BRAND_ORDER, BRANDS  # noqa: E402
from radar.store import bootstrap, load_record, run_live  # noqa: E402


def _print_summary(rec: dict) -> None:
    print(f"[{rec.get('generatedAt')}] 日期 {rec.get('date')} · 状态 {rec.get('status')} · {rec.get('runLabel')}")
    for b in BRAND_ORDER:
        br = rec.get("brandRuns", {}).get(b, {})
        print(f"  - {b}: 新增自动 {br.get('newLive', 0)}，延续 {br.get('carried', 0)}，合计 {br.get('counts', {}).get('total', 0)}，成稿卡 {br.get('counts', {}).get('action', 0)}")
    fails = [p for p in rec.get("probes", []) if p.get("status") in ("timeout", "error")]
    print(f"  探针：{len(rec.get('probes', []))} 个，失败 {len(fails)} 个；数据文件：{ROOT / 'data' / 'index.json'}")
    for p in fails[:8]:
        print(f"    ! [{BRANDS[p.get('brand', '')].get('short', p.get('brand', ''))}] {p.get('query')} → {p.get('status')}: {p.get('error', '')}")
    if len(fails) > 8:
        print(f"    … 另有 {len(fails) - 8} 个失败探针，详见 data/index.json")


def main() -> int:
    ap = argparse.ArgumentParser(description="每日选题雷达 · 扫描与归档")
    ap.add_argument("--check", action="store_true", help="只读检查当前数据")
    ap.add_argument("--bootstrap", action="store_true", help="重置为人工基线（2026-12-29）")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    if args.bootstrap:
        rec = bootstrap(overwrite=True)
        print(f"已写入人工基线：{rec.get('date')}，{len(rec.get('items', []))} 条。")
        return 0
    if args.check:
        rec = load_record()
        if not rec:
            print("尚未生成 data/index.json。请先运行：python3 scripts/update.py")
            return 2
        if not args.quiet:
            _print_summary(rec)
        return 0
    try:
        rec = run_live()
    except Exception as e:  # 记录到 stderr，由 launchd 日志留存
        print(f"[update] 运行失败：{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if not args.quiet:
        _print_summary(rec)
    return 0 if rec.get("status") in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())

