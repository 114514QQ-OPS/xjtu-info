# -*- coding: utf-8 -*-
"""把 data/<code>/raw.json 转成该学校可订阅的分片 feed，并写 data/index.json。

    python build_schools.py --today 2026-12-04

和主站 tools/build_jwc.py 的区别：这里不套用筛选规则的关键词硬条件（strict=False），
也不掺入本地的考试/竞赛/升学目录（static=False）——一所学校的就是一所学校的。
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import filter_rules as fr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"


def schools():
    return json.loads((HERE / "schools.json").read_text(encoding="utf-8"))["schools"]


def strip_suffix(title, names):
    """削掉详情页 <title> 带出来的「-西安电子科技大学 教务处」这类尾巴。

    只从尾部削：标题正文里本来就会写到校名，从第一个校名处切会把标题切没。
    削完短于 8 个字就放弃，宁可留着重复也别留个残句。
    """
    names = [n for n in names if n]
    if not names:
        return title
    tail = re.compile(
        r"\s*[-—–_|·:：]+\s*(?:%s)(?:\s*(?:教务处|本科生院|新闻网|官网|门户))?\s*$"
        % "|".join(re.escape(n) for n in names)
    )
    out = tail.sub("", title).strip()
    return out if len(out) >= 8 else title


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--today")
    ap.add_argument("--grade", default="大一")
    args = ap.parse_args()
    today = fr.parse_date(args.today) or date.today()

    index = []
    for s in schools():
        code = s["code"]
        raw_path = DATA / code / "raw.json"

        # 主站（西交）还是老流水线：tools/crawl_jwc.py → 根目录 feed.json。
        # 这里只把它登记进索引，不重复生成一份分片。
        if code == "xjtu":
            def _cnt(name):
                try:
                    d = json.loads((ROOT / name).read_text(encoding="utf-8"))
                    return len(d.get("items") or [])
                except Exception:
                    return 0
            try:
                root_feed = json.loads((ROOT / "feed.json").read_text(encoding="utf-8"))
                # 根 feed 只有学校通知，就业/考试/归档在另外两个文件里分开取
                cnt = _cnt("feed.json") + _cnt("feed-jobs.json") + _cnt("feed-exam.json")
                fdate = (root_feed.get("stats") or {}).get("today")
            except Exception:
                cnt, fdate = 0, None
            index.append({
                "code": code, "name": s["name"], "short": s.get("short"),
                "city": s.get("city"), "count": cnt, "ok": True,
                "fetched": fdate, "root": True,
            })
            continue

        if not (s.get("sources") and raw_path.exists()):
            index.append({
                "code": code, "name": s["name"], "short": s.get("short"),
                "city": s.get("city"), "count": 0, "ok": False,
                "note": s.get("note") or "未接入",
            })
            continue

        raw = fr.load(str(raw_path))
        names = [s["name"]] + ([s.get("short")] if s.get("short") else [])
        for it in raw:
            it["title"] = strip_suffix((it.get("title") or "").strip(), names)

        out = fr.process(raw, grade=args.grade, today=today,
                         input_path=str(raw_path), static=True, strict=False,
                         classify_other=True, drop_noise=True)

        dst = DATA / code / "x.json"
        sizes = fr.write_split(out, str(dst))
        fr.write_ics(out, str(dst))

        # feed.json 带上学校信息：切校时页面要读
        fp = DATA / code / "feed.json"
        feed = json.loads(fp.read_text(encoding="utf-8"))
        feed["school"] = {"code": code, "name": s["name"],
                          "short": s.get("short"), "city": s.get("city")}
        fp.write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")),
                      encoding="utf-8")

        n_listed = sum(1 for i in out["items"] if i.get("bucket") != "归档")
        # 0 条不是「没抓到」，是「抓到了但都超出时效窗口」。把栏目最后更新日写进 note，
        # 页面上那句空状态就有出处，而不是一个莫名其妙的空列表。
        note = None
        if n_listed == 0:
            pubs = sorted(p for p in (str(i.get("published_at"))[:10] for i in raw)
                          if p and p != "None")
            newest = pubs[-1] if pubs else None
            note = ("已接入，但公开栏目最后更新是 %s，近 60 天内没有新通知" % newest
                    if newest else "已接入，但列表页里没解析出日期")

        src_report = json.loads(raw_path.read_text(encoding="utf-8")).get("sources", [])
        index.append({
            "code": code, "name": s["name"], "short": s.get("short"), "city": s.get("city"),
            "count": n_listed, "ok": True, "fetched": today.isoformat(), "note": note,
            "sources": [{"name": r["name"], "listed": r.get("listed", 0),
                         "taken": r.get("taken", 0), "ok": r.get("ok", False),
                         "error": r.get("error"), "stale": r.get("stale_newest")}
                        for r in src_report],
        })
        print("%s（%s）%d 条  %s" % (s["name"], code, n_listed, sizes))

    (DATA / "index.json").write_text(
        json.dumps({"schools": index, "updated": today.isoformat()},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("data/index.json：%d 所学校，%d 所已接入"
          % (len(index), sum(1 for x in index if x["ok"])))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        # Publish v2 separately. A v2 issue must not stop the original feeds.
        try:
            import prepare_v2
            output = prepare_v2.build()
            print("v2 snapshot", output["date"], len(output["jobs"]), "jobs")
        except Exception:
            import traceback
            traceback.print_exc()
            print("::warning::Retaining the previous v2 snapshot")
