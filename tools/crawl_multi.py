# -*- coding: utf-8 -*-
"""按 tools/schools.json 抓多校通知，写 data/<code>/raw.json。

西交（xjtu）仍由 crawl_jwc.py 单独跑，这里只处理配置里的其它学校。
用法：
    python crawl_multi.py                 # 抓全部已配置的学校
    python crawl_multi.py --school xidian # 只抓一所
    python crawl_multi.py --limit 20      # 每个源最多抓多少条详情
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crawl_jwc as cj

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STALE_DAYS = 365  # 列表页最新一条超过一年，判定停更，不逐条开详情


def load_schools():
    with open(os.path.join(HERE, "schools.json"), encoding="utf-8") as f:
        return json.load(f)["schools"]


def parse_with(name, url):
    fn = getattr(cj, name, None)
    if not fn:
        raise RuntimeError("没有这个 parser: %s" % name)
    return fn(url)


def crawl_school(school, limit, today, workers=6):
    items, report = [], []
    seen = set()
    for src in school.get("sources") or []:
        row = {"key": src["key"], "name": src["name"], "url": src["url"], "ok": False, "listed": 0, "taken": 0, "error": None}
        try:
            listed = parse_with(src["parser"], src["url"])
        except Exception as e:  # 单源失败不影响其它源
            row["error"] = "%s: %s" % (type(e).__name__, e)
            report.append(row)
            continue
        row["ok"] = True
        row["listed"] = len(listed)
        # 停更检测：最新一条太老就别浪费 12 次详情请求
        newest = None
        for it in listed:
            d = it.get("published_at")
            if d and (newest is None or str(d) > str(newest)):
                newest = str(d)[:10]
        if newest:
            try:
                if (today - date.fromisoformat(newest)).days > STALE_DAYS:
                    row["stale_newest"] = newest
                    listed = []
            except Exception:
                pass

        picked = [it for it in listed if it["url"] not in seen][:limit]
        row["taken"] = len(picked)

        def one(it):
            try:
                return cj.crawl_detail(dict(it), today, src["name"])
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=workers) as ex:
            for got in ex.map(one, picked):
                if not got:
                    continue
                if got["url"] in seen:
                    continue
                seen.add(got["url"])
                got["source_school"] = school["code"]
                items.append(got)
        report.append(row)
        print("  [%s] %s 列表 %d 条，抓详情 %d 条%s"
              % (school["code"], src["name"], row["listed"], row["taken"],
                 ("（停更于 %s）" % row.get("stale_newest")) if row.get("stale_newest") else ""))
    return items, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--school", default="all")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    today = date.today()
    schools = [s for s in load_schools() if args.school in ("all", s["code"])]
    if not schools:
        print("没有匹配的学校：%s" % args.school)
        return 1

    for school in schools:
        if not school.get("sources"):
            print("%s（%s）未接入：%s" % (school["name"], school["code"], school.get("note", "")))
            continue
        print("%s（%s）" % (school["name"], school["code"]))
        items, report = crawl_school(school, args.limit, today, args.workers)
        outdir = os.path.join(ROOT, "data", school["code"])
        os.makedirs(outdir, exist_ok=True)
        payload = {
            "school": {k: school[k] for k in ("code", "name", "short", "city")},
            "fetched_at": today.isoformat(),
            "sources": report,
            "items": items,
        }
        with open(os.path.join(outdir, "raw.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        print("  -> data/%s/raw.json  %d 条" % (school["code"], len(items)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
