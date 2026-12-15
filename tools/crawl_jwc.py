# -*- coding: utf-8 -*-
"""
crawl_jwc.py —— 抓西安交通大学教务处的"教学通知"

它干四件事：
    1. 打开列表页，把每个通知的链接和发布日期抓下来
    2. 逐条打开详情页，取正文（用来判断有没有截止日期、给谁看的）
    3. 从正文里找截止日期和年级
    4. 存成 raw.json

跑法：
    python crawl_jwc.py            # 默认抓列表第一页 + 前 12 条详情
    python crawl_jwc.py --limit 5  # 少抓几条试试

只用标准库 urllib，不需要 pip install 任何东西。
"""
import argparse
import html as html_lib
import json
import moka
import re
import ssl
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

BASE = "https://jwc.xjtu.edu.cn/"
LIST_URL = "https://jwc.xjtu.edu.cn/jxxx/jxtz2.htm"
# 列表页最新一条超过这么多天，就当这个源停更了：只记「接了」，不再逐条抓详情
STALE_DAYS = 120

# 有些学校的证书链不全，关掉校验才能连上（只影响本校站点，可以接受）
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def fetch(url: str) -> str:
    """打开一个网页，返回它的 HTML 文本。"""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=25, context=CTX) as resp:
        raw = resp.read()
    # 学校站点编码不统一，挨个试
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def fetch_json(url: str, referer: str = "https://career.huawei.com/reccampportal/portal5/campus-recruitment.html") -> str:
    """给各家公司招聘接口用：它们挑 UA，多数还要正确的 Referer。

    华为缺 Referer 直接 403；小米裸请求其实能通，但带上 Referer 更保险。
    这些接口偶尔会连不上（本机代理不稳、对方限流），所以重试 3 次再放弃。
    """
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"),
        "Referer": referer,
        "Accept": "application/json, text/plain, */*",
        "X-Requested-With": "XMLHttpRequest",
    })
    last = None
    for k in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30, context=CTX) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as e:          # noqa: BLE001 —— 网络错误种类太多，统一重试
            last = e
            time.sleep(1.5 * (k + 1))
    raise last


def to_text(h: str) -> str:
    """把 HTML 变成纯文字：去掉脚本、样式、标签，合并空白。"""
    h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    h = html_lib.unescape(h)
    return re.sub(r"\s+", " ", h).strip()


# -------- 列表页 --------

def parse_list(page_url: str) -> list:
    """从列表页里抠出 (分类, 标题, 链接, 发布日期)。"""
    h = fetch(page_url)
    out = []
    for block in re.findall(r"(?is)<li[^>]*>(.*?)</li>", h):
        if "info/" not in block:
            continue
        m = re.search(r'href="([^"]+)"', block)
        if not m:
            continue
        href = m.group(1)
        text = to_text(block)
        # 列表里长这样：[考试安排] 关于xxx的通知 2026-11-11
        mm = re.match(r"\[(.+?)\]\s*(.*?)\s*(\d{4}-\d{2}-\d{2})\s*$", text)
        if not mm:
            continue
        cat, title, pub = mm.group(1), mm.group(2), mm.group(3)
        out.append({
            "category_raw": cat,
            "title": title.rstrip("…").rstrip(".").strip(),
            "url": urljoin(page_url, href),
            "published_at": pub,
        })
    # 同一链接在页面上可能出现两次（图片版+文字版），去重
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


DATE_PATS = (
    r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})",
    r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日",
    r"\[(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\]",
)
TAIL_DATE = re.compile(r"\s*(20\d{2})[-/年.]\d{1,2}[-/月.]\d{1,2}日?\s*$")


def _norm_date(text: str):
    """从一段文字里找发布日期，兼容 2026-11-26 / 2026.11.26 / 2026年11月26日。"""
    for pat in DATE_PATS:
        m = re.search(pat, text)
        if not m:
            continue
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return "%04d-%02d-%02d" % (y, mo, d)
    return None


def _rows_from_html(h: str) -> list:
    """把页面切成「行」：优先 <li>，其次 <tr>，都不够就按 <a> 前后文兜底。"""
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    rows = []
    for tag in ("li", "dd", "tr"):
        rows += re.findall(r"(?is)<%s[^>]*>(.*?)</%s>" % (tag, tag), body)
    if len(rows) >= 5:
        return rows
    out = []
    for m in re.finditer(r"(?is)<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>", body):
        out.append(body[m.start():m.start() + 520])
    return out


def _pick_title(block: str):
    anchors = re.findall(r"(?is)<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", block)
    best = None
    for href, raw in anchors:
        if href.startswith(("javascript", "#", "mailto")):
            continue
        t = to_text(raw)
        if len(t) < 8 or len(t) > 120:
            continue
        if best is None or len(t) > len(best[1]):
            best = (href, t)
    return best


def parse_generic(page_url: str) -> list:
    """通用列表页解析：取「行」里最长的那条链接当标题，行内找日期。

    覆盖西电、西北大学、长安、西工大这类结构各异的教务处/公告站。
    硬约束：行内必须能找到日期，否则当导航/侧栏丢掉。
    """
    h = fetch(page_url)
    out, seen = [], set()
    for block in _rows_from_html(h):
        best = _pick_title(block)
        if not best:
            continue
        href, title = best
        url = urljoin(page_url, href)
        if url.rstrip("/") == page_url.rstrip("/") or url in seen:
            continue
        if re.search(r"(?:list|index)\.htm$", url):
            continue
        pub = _norm_date(to_text(block))
        if not pub:
            continue
        cat = "其他"
        m = re.match(r"^\[(.{1,6})\]\s*(.+)$", title)
        if m:
            cat, title = m.group(1), m.group(2)
        title = TAIL_DATE.sub("", title).strip()
        if len(title) < 8:
            continue
        seen.add(url)
        out.append({
            "category_raw": cat,
            "title": title,
            "url": url,
            "published_at": pub,
        })
    if len(out) >= 3:
        return out
    # 兜底：逐个 <a> 往后 520 字找日期（防行结构识别不到）
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    for m in re.finditer(r"(?is)<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", body):
        href, raw = m.group(1), m.group(2)
        if href.startswith(("javascript", "#", "mailto")):
            continue
        url = urljoin(page_url, href)
        if url.rstrip("/") == page_url.rstrip("/") or url in seen:
            continue
        if re.search(r"(?:list|index)\.htm$", url):
            continue
        title = TAIL_DATE.sub("", to_text(raw)).strip()
        if len(title) < 8 or len(title) > 120:
            continue
        pub = _norm_date(to_text(body[m.end():m.end() + 520]))
        if not pub:
            continue
        seen.add(url)
        out.append({
            "category_raw": "其他",
            "title": title,
            "url": url,
            "published_at": pub,
        })
    return out


def guess_cat_xsc(title: str) -> str:
    """学生处的列表没有栏目名，只能从标题里猜分类。"""
    if any(k in title for k in ("奖学金", "助学金", "助学贷款", "资助", "勤工助学", "困难补助", "补助")):
        return "奖助"
    if any(k in title for k in ("招聘", "就业", "见习", "实习", "双选会", "宣讲")):
        return "就业"
    if any(k in title for k in ("竞赛", "大赛", "比赛", "挑战杯")):
        return "竞赛"
    if any(k in title for k in ("讲座", "报告", "沙龙", "培训")):
        return "讲座"
    return "其他"


def parse_list_xsc(page_url: str) -> list:
    """学生处列表页。<li> 里长这样：

        04 2026/11 关于xxx的公示[零宽空格]各学院、书院：根据...

    日期是「日 年/月」，跟教务处的「年-月-日」正好反过来；
    标题和正文摘要之间夹着一个零宽空格（\\u200b），拿它当分隔符。
    """
    h = fetch(page_url)
    out = []
    for block in re.findall(r"(?is)<li[^>]*>(.*?)</li>", h):
        if "info/" not in block:
            continue
        m = re.search(r'href="([^"]+)"', block)
        if not m:
            continue
        text = to_text(block)
        mm = re.match(r"(\d{1,2})\s+(\d{4})/(\d{1,2})\s*(.+)$", text)
        if not mm:
            continue
        day, year, mon, rest = mm.group(1), mm.group(2), mm.group(3), mm.group(4)
        # 列表里标题后面直接粘着正文摘要，中间有时是零宽空格、有时是普通空格，
        # 甚至什么都没有。所以不靠分隔符，靠"标题一定以这些词收尾"来切。
        m2 = re.match(r"(.{6,90}?(?:通知|公告|公示|决定|名单|安排|方案|办法|意见|报告|说明|证明|函))"
                      r"(?=[\s\u200b\u3000]|$)", rest)
        title = m2.group(1) if m2 else rest.split("\u200b")[0]
        title = title.strip()
        if not title:
            continue
        out.append({
            "category_raw": guess_cat_xsc(title),
            "title": title.rstrip("…").strip(),
            "url": urljoin(page_url, m.group(1)),
            "published_at": "%s-%02d-%02d" % (year, int(mon), int(day)),
        })
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


def parse_list_eieug(page_url: str) -> list:
    """电信学部本科教学网。这一站的列表页有个坑：

        <a href="info/1030/3333.htm" title="标题">
            <span class="date fr">06-12</span> 标题</a>

    日期只有「月-日」，**没有年份**。所以这里先占个位，等进详情页
    读到「发布时间：2025-06-12」再补上真正的年份。
    """
    h = fetch(page_url)
    out = []
    for block in re.findall(r"(?is)<li[^>]*>(.*?)</li>", h):
        if "info/" not in block:
            continue
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*title="([^"]+)"', block)
        if not m:
            continue
        href, title = m.group(1), html_lib.unescape(m.group(2)).strip()
        out.append({
            "category_raw": guess_cat_xsc(title),
            "title": title.rstrip("…").strip(),
            "url": urljoin(page_url, href),
            "published_at": None,        # 详情页补
        })
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


def parse_list_eie(page_url: str) -> list:
    """电信学部新站（eie.xjtu.edu.cn，2026 年改版的「AI 网站」）。

    旧站 eieug.xjtu.edu.cn（本科教学网）最后一篇停在 2025-06-12，等于是废掉了。
    新站的列表页长这样，跟旧站完全不是一套模板：

        <ul class="lt8"><li>
          <a href="javascript:;" data-href="info/1005/4941.htm">
            <div class="h4w"><h4 class="l1 h4s1">标题</h4>
              <h6 class="h6s1"><i class="swi-uniE985"></i>2026.10.29</h6></div>
            <p class="l2 ps2">摘要…</p>
          </a>
        </li></ul>

    两个坑：① 真实链接在 data-href 里，href 是 javascript:;，拿 href 会全是空链接；
    ② 日期写成 2026.10.29，不是 2026-10-29。摘要页面已经给了，不必再进详情页。
    """
    h = fetch(page_url)
    out = []
    for block in re.findall(r"(?is)<li[^>]*>(.*?)</li>", h):
        if "info/1005/" not in block:
            continue
        mh = re.search(r'data-href="([^"]+)"', block)
        mt = re.search(r"(?is)<h4[^>]*>(.*?)</h4>", block)
        md = re.search(r"(20\d{2})\.(\d{1,2})\.(\d{1,2})", block)
        if not (mh and mt and md):
            continue
        title = to_text(mt.group(1)).strip()
        if not title:
            continue
        # 师资招聘（海外优青、教授/副教授招聘）不是学生能用的，直接跳过
        if any(k in title for k in ("海外优青", "教师招聘", "博士后", "人才招聘", "诚聘")):
            continue
        mp = re.search(r'(?is)<p class="l2 ps2"[^>]*>(.*?)</p>', block)
        seed = to_text(mp.group(1)).strip() if mp else ""
        out.append({
            "category_raw": guess_cat_xsc(title),
            "title": title.rstrip("…").strip(),
            "url": urljoin(page_url, mh.group(1)),
            "published_at": "%s-%02d-%02d" % (md.group(1), int(md.group(2)), int(md.group(3))),
            # 新站的详情页没有「信息来源 / 发布日期」那行元信息，crawl_detail()
            # 靠它定位正文会失败，所以把列表页现成的摘要先带过去当兜底。
            "summary_seed": seed,
        })
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


# ============================================================================
# 书院：每个书院的网站是同一套建站系统，长得几乎一样，所以写一个通用解析器
#   彭康  <span class="time">2026-10-16</span> <a href="info/1070/2645.htm">标题</a>
#   启德  <span class="time fr">2024-09-19</span> <a href="../info/1016/2931.htm" title="标题">标题</a>
#   宗濂  <a class="clearfix" href="info/1036/6731.htm" title="标题"><p>标题…</p>
#           <span class="news_time fr">2026-10-16</span></a>
# 三种写法的共同点：都在 <li> 里、都有 info/ 链接、都带一个 2026-10-16 格式的日期。
# 所以不针对每一种写一遍，而是"每个 li 里找链接 + 找最后一个日期"。
# ============================================================================
_LI = re.compile(r"(?is)<li[^>]*>(.*?)</li>")
_A_ANY = re.compile(r'(?is)<a[^>]*href="([^"]*info/[^"]+)"([^>]*)>(.*?)</a>')
_A_TITLE = re.compile(r'(?is)title="([^"]+)"')
_DATE = re.compile(r"(20\d{2})-(\d{1,2})-(\d{1,2})")


def parse_list_shuyuan(page_url: str, name: str) -> list:
    """书院通知列表。name 是书院名，会直接拿去当 category。"""
    h = fetch(page_url)
    out = []
    for block in _LI.findall(h):
        m = _A_ANY.search(block)
        if not m:
            continue
        href, attrs, inner = m.group(1), m.group(2), m.group(3)
        if "weixin" in href or "javascript" in href:
            continue

        # 标题：优先用 title 属性（最完整）；没有就从 <a> 的内容里取纯文字。
        # 注意只能取 <a> 里面的，不能取整个 <li>——彭康的日期写在 <a> 外面，
        # 取整块会把 "2026-10-16" 粘到标题前面。
        t = _A_TITLE.search(attrs)
        if t:
            title = html_lib.unescape(t.group(1))
        else:
            title = html_lib.unescape(re.sub(r"<[^>]+>", " ", inner))
        title = re.sub(r"\s+", " ", title).strip().rstrip("…")

        # 日期：一个 li 里可能有多个日期（正文里提到别的日期），取最后一个
        ds = _DATE.findall(block)
        if not ds or len(title) < 6:
            continue
        y, mo, d = ds[-1]
        pub = "%s-%02d-%02d" % (y, int(mo), int(d))

        out.append({
            "category_raw": name,
            "topic": guess_cat_xsc(title),
            "title": title,
            "url": urljoin(page_url, href),
            "published_at": pub,
        })

    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


# 书院站点清单。崇实书院的 tzgg.htm 是个导航页、没有列表，暂时接不了。
SHUYUAN_SITES = [
    ("彭康书院", "https://pksy.xjtu.edu.cn/tzgg.htm"),
    ("宗濂书院", "https://zlsy.xjtu.edu.cn/tzgg.htm"),
    ("启德书院", "https://qdsy.xjtu.edu.cn/qdzx/tzgg.htm"),
]


def parse_list_nanyang(page_url: str) -> list:
    """南洋书院（书院的通知对学生更贴身：宿舍、评优、活动、学代会）。

        <a href="../info/1010/3057.htm" title="标题">标题</a>
        <span class="date">2020-03-15</span>

    要注意有的条目直接链到公众号（mp.weixin.qq.com），那种没有日期，跳过。
    """
    h = fetch(page_url)
    out = []
    for m in re.finditer(
            r'(?is)<a[^>]+href="([^"]+)"[^>]*title="([^"]+)"[^>]*>.*?</a>\s*<span class="date">(\d{4}-\d{2}-\d{2})</span>',
            h):
        href, title, pub = m.group(1), html_lib.unescape(m.group(2)).strip(), m.group(3)
        if "weixin" in href:
            continue
        out.append({
            "category_raw": "南洋书院",
            "topic": guess_cat_xsc(title),
            "title": title.rstrip("…").strip(),
            "url": urljoin(page_url, href),
            "published_at": pub,
        })
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


# -------- 详情页 --------

DATE_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日|(\d{1,2})\s*月\s*(\d{1,2})\s*日")

# 详情页正文前面都有一段元信息，各站点叫法不一样：
#   教务处 "发布日期: 2026-11-11 浏览次数: 123"
#   学生处 "2026-11-04 点击量: "
# 找到最后一个这样的标记，后面的就是正文。
# 数字只在后面跟空格时才吃掉，否则会把正文开头的"2026年下半年..."当成浏览量。
META_RE = re.compile(
    r"(?:发布日期|发布时间|点击量|点击数|浏览次数|访问量)[:：]?\s*(?:\d{1,6}(?=\s|$))?")


def find_deadline(text: str, today: date, pub: date | None = None):
    """在正文里找截止日期。找不到就返回 None（绝不猜）。

    分两轮找：先只认明确写了"截止"的句子，找不到才退回"XX日前""至X月X日"这种说法。
    这样能避免把"自发布之日起"里的日期当成截止日期。
    """
    # 关键一步：网页里的数字常被标签拆散，变成"202 6 年 1 1 月 30 日"，
    # 先把所有空白去掉，日期才连得起来。
    flat = re.sub(r"\s+", "", text)
    for keywords in (("截止",), ("前", "至")):
        for sent in re.split(r"[。；;！!\n]", flat):
            if not any(k in sent for k in keywords):
                continue
            found = list(DATE_RE.finditer(sent))
            if not found:
                continue
            # 取句子里最后一个日期："11月5日至11月20日"里 20 号才是截止
            m = found[-1]
            d = None
            try:
                if m.group(1):
                    d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                else:
                    mo, dd = int(m.group(4)), int(m.group(5))
                    for y in (today.year - 1, today.year, today.year + 1):
                        try:
                            cand = date(y, mo, dd)
                        except ValueError:
                            continue
                        if d is None or abs((cand - today).days) < abs((d - today).days):
                            d = cand
            except ValueError:
                continue
            # 截止日期不可能早于发布日期，早于的一定是抽错了
            if d and pub and d < pub:
                continue
            # 恰好等于发布日期 → 多半是把"发布日期"当成截止日期了，宁可留空
            if d and pub and d == pub:
                continue
            if d:
                return d

    # 第三轮：报名/预约/开放 的时间段（"12月14日—12月21日"），取区间右端。
    # 这类句子通常不写"截止"二字，但端点就是报名截止（西电补测/C1-2 通知）。
    # 只认「报名/预约/申请/提交/开放/登记」，不碰「测试日期」这种纯考试安排。
    SIGNUP_KW = ("报名", "预约", "申请", "提交", "开放", "登记")
    RANGE_RE = re.compile(
        r"(?:20\d{2}年)?(\d{1,2})月(\d{1,2})日"
        r"[^。；;\n]{0,12}?(?:—|–|-|~|～|至|到)"
        r"(?:20\d{2}年)?(\d{1,2})月(\d{1,2})日")
    for sent in re.split(r"[。；;！!\n]", flat):
        if not any(k in sent for k in SIGNUP_KW):
            continue
        for m in RANGE_RE.finditer(sent):
            mo, dd = int(m.group(3)), int(m.group(4))
            d = None
            for y in (today.year - 1, today.year, today.year + 1):
                try:
                    cand = date(y, mo, dd)
                except ValueError:
                    continue
                if d is None or abs((cand - today).days) < abs((d - today).days):
                    d = cand
            if not d:
                continue
            if pub and (d < pub or d == pub):
                continue
            return d
    return None


# 2026级=大一, 2025级=大二, 2024级=大三, 2023级=大四
GRADE_BY_YEAR = {str(date.today().year - i): g for i, g in
                 enumerate(["大一", "大二", "大三", "大四"])}


def find_audience(text: str) -> list:
    """看正文里提到了哪些年级。一个都没提到，就当"不限"。"""
    hits = []
    for token in ("大一", "大二", "大三", "大四"):
        if token in text:
            hits.append(token)
    for year, grade in GRADE_BY_YEAR.items():
        if year + "级" in text and grade not in hits:
            hits.append(grade)
    if not hits or "全体" in text or "所有本科生" in text:
        return ["不限"] if not hits else hits
    return hits


CAT_MAP = {
    "竞赛安排": "竞赛", "奖项申报": "奖助", "考试安排": "教务",
    "培养方案": "教务", "教改项目": "教务", "质量控制": "教务",
    "实践教学": "科研", "学籍管理": "教务", "选课": "教务",
    # 学生处那边是从标题猜出来的，已经是最终分类，直接放行
    "奖助": "奖助", "就业": "就业", "竞赛": "竞赛", "讲座": "讲座", "其他": "其他",
    # 电信学部/书院 也是这样
    "教务": "教务", "科研": "科研", "生活": "生活",
    # 书院：子类直接用书院名，所以分类就是它自己
    "彭康书院": "彭康书院", "宗濂书院": "宗濂书院", "启德书院": "启德书院",
    "崇实书院": "崇实书院", "南洋书院": "南洋书院",
}


DOC_EXT_RE = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|zip|rar|7z)$", re.I)


def find_attachments(h: str, base_url: str) -> list:
    """捞详情页里的附件下载链接。

    VSB 模板（教务处/学生处/书院）的附件长这样：
      <a href="/system/_content/download.jsp?urltype=news.DownloadAttachUrl&owner=...&wbfileid=...">附件1：xxx.pdf</a>
    有的站直接给 /_upload/article/files/xx/yy/zz.docx。
    这里只认「download.jsp」和「文件名以文档后缀结尾」两种，避免把图片、导航也当成附件。
    """
    out, seen = [], set()
    for m in re.finditer(r'(?is)<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', h):
        href = html_lib.unescape(m.group(1)).strip()
        name = re.sub(r"<[^>]+>", " ", m.group(2))
        name = re.sub(r"\s+", " ", html_lib.unescape(name)).strip()
        name = re.sub(r"^附件\s*[0-9一二三四五六七八九十]*\s*[：:.、]\s*", "", name).strip()
        if not name or len(name) > 60:
            continue
        if ("download.jsp" not in href.lower()) and not DOC_EXT_RE.search(href):
            continue
        url = urljoin(base_url, href)
        if url in seen:
            continue
        seen.add(url)
        out.append({"name": name, "url": url})
        if len(out) >= 8:
            break
    return out


def crawl_detail(item: dict, today: date, source_name: str = "教务处") -> dict:
    """打开一条通知的详情页，补上正文、截止日期、受众。"""
    h = fetch(item["url"])
    text = to_text(h)

    # 详情页的 <title> 一般是完整标题（列表里会被截断成"..."）
    m = re.search(r"(?is)<title>(.*?)</title>", h)
    if m:
        t = html_lib.unescape(m.group(1)).strip()
        t = re.sub(r"\s*[-—|]\s*(西安交通大学.*|知心网.*|[\u4e00-\u9fff]{2,8}书院)$", "", t).strip()
        if len(t) > len(item["title"]):
            item["title"] = t

    # 摘要：取正文中"标题之后"的那一段。
    # 详情页最前面是一堆导航（首页/部门简介/...），标题之后才是正文，
    # 所以用标题当锚点把它切掉。
    excerpt = ""
    # 元信息固定长这样："信息来源： 发布日期: 2026-11-11 浏览次数: 123"
    # 拿"发布日期 + 日期"当锚点最稳（有的页面浏览次数后面根本没数字，
    # 用 浏览次数 当锚点会把正文开头的年份一起吃掉）。
    marks = list(re.finditer(META_RE, text))
    if marks:
        tail = text[marks[-1].end():]
        tail = re.sub(r"^[\s:：\-—|、，,。]{0,6}", "", tail)
        # 网页把每个字塞进独立 span，抽出来全是"学 院（部 、 中心 ）"这种空格，去掉
        tail = re.sub(r"(?<=[\u4e00-\u9fff0-9%])[ \u3000]+(?=[\u4e00-\u9fff0-9%])", "", tail)
        excerpt = tail[:110].strip()
    # 有些新站（电信学部 AI 网站）详情页干脆没有「信息来源/发布日期」这行元信息，
    # 上面按锚点切正文就会切空 —— 退回到列表页带过来的摘要。
    if not excerpt:
        seed = (item.get("summary_seed") or "").strip()
        seed = re.sub(r"(?<=[\u4e00-\u9fff0-9%])[ \u3000]+(?=[\u4e00-\u9fff0-9%])", "", seed)
        excerpt = seed[:110]
    item["summary"] = excerpt or None

    # 有的站（电信学部本科教学网）列表页只写"06-12"不写年份，
    # 真正的发布日期要到详情页的「发布时间：2025-06-12」里拿。
    if not item.get("published_at"):
        m2 = re.search(r"(?:发布时间|发布日期)[:：]?\s*(20\d{2}-\d{2}-\d{2})", text)
        if m2:
            item["published_at"] = m2.group(1)
        else:
            m2 = re.search(r"发布时间[:：]\s*(\d{2})-(\d{2})", text)
            if m2:
                item["published_at"] = "%d-%s-%s" % (today.year, m2.group(1), m2.group(2))

    pub = None
    try:
        if item.get("published_at"):
            pub = date.fromisoformat(item["published_at"])
    except (KeyError, ValueError, TypeError):
        pass
    dl = find_deadline(text, today, pub)
    item["deadline"] = dl.isoformat() if dl else None
    item["body_text"] = text[:2000]
    atts = find_attachments(h, item["url"])
    if atts:
        item["atts"] = atts
    item["audience"] = find_audience(item["title"] + text[:1200])
    item["category"] = CAT_MAP.get(item["category_raw"], "其他")
    item["source"] = source_name
    item["source_type"] = source_name
    return item


# ---------------------------------------------------------------- 华为招聘
# 华为校招官网（career.huawei.com）是个 Vue 单页应用，页面上根本没有职位数据，
# 全靠 js 里的 jb.findJobList() 去打一个接口。接口路径是我从
# HwPortalReccamp.js 里翻出来的：
#   services/portal/portalpub/getJob/newHr/page/{pageSize}/{curPage}
# 踩过的四个坑：
#   ① jobType 是"招聘类型"：0=校园招聘、1=社会招聘。我们只要 0。
#      传 1 会返回社招热招职位（要求 3 年经验），那是另一个池子。
#   ② jobTypes 是"项目类型"：1=应届生、2=实习生、3=留学生，得分开问三遍。
#   ③ 必须带 reqTime（毫秒时间戳）且放在 query 里；用 POST 放 body 会 405。
#   ④ 这个源返回的就是结构化 JSON，不需要再开详情页（detail=False）。
HUAWEI_JOB_API = ("https://career.huawei.com/reccampportal/services/portal/"
                  "portalpub/getJob/newHr/page/20/1")

HUAWEI_JOB_TYPE_NAME = {"1": "应届生", "2": "实习生", "3": "留学生"}


# 岗位方向分类：只按标题（+职位族）打标签，规则可读、可改。
# 顺序很重要：先判芯片再判硬件（"芯片硬件工程师"归芯片），
# 先判硬件再判测试（"硬件测试"归硬件，"软件测试"归测试）。
JOB_CAT_RULES = [
    # 顺序 = 优先级：越具体的越前面（「芯片硬件工程师」先被 芯片 命中）
    ("芯片", ["芯片", "ic开发", "ic设计", "fpga", "soc", "数字前端", "数字后端", "dft",
              "版图", "eda", "模拟ic", "模拟电路", "封装", "器件", "半导体工艺", "晶圆", "硅",
              "dram", "存储", "asic", "验证工程师"]),
    ("算法", ["算法", "机器学习", "深度学习", "大模型", "nlp", "自然语言", "计算机视觉",
              "多模态", "推荐", "推理", "训练", "ai工程", "感知"]),
    ("嵌入式", ["嵌入式", "bsp", "固件", "单片机", "rtos", "驱动", "底层软件", "裸机"]),
    ("硬件", ["硬件", "单板", "电路", "电源", "电气", "pcb", "射频", "天线", "电磁",
              "热设计", "互连", "显示", "屏幕", "光模块"]),
    ("测试", ["测试", "qa", "qe", "质量", "品质", "可靠性"]),
    ("软件", ["客户端", "全栈", "后端", "前端", "java", "c++", "golang", "云原生",
              "分布式", "大数据", "容器", "devops", "web", "软件", "服务端", "移动端",
              "android", "ios", "信息安全", "数据仓库", "运维", "数据研发",
              "数据工程师", "数字化", "数字管理"]),
    ("机械", ["机械", "结构", "流体", "力学", "仿真", "飞行器", "暖通", "造价", "人因",
              "材料", "电池", "工艺", "ie工程师", "工业工程"]),
    ("产品", ["产品经理", "产品", "解决方案", "售前", "fae", "技术支持", "项目管理",
              "项目经理", "解决方案经理"]),
    ("职能", ["律师", "法务", "财务", "会计", "审计", "行政", "人力", "hr", "招聘", "组织",
              "品牌", "市场", "营销", "采购", "供应链", "物流", "物业", "合规", "专利",
              "设计", "运营", "战略", "商务", "安全工程", "ehs", "零碳", "资材", "物控",
              "调度", "档案", "党群", "公关", "投资", "物资", "综合管理", "销售",
              "资源开发"]),
]


JOB_SUB_RULES = [
    ("法务", ["律师", "法务", "专利", "合规"]),
    ("财务", ["财务", "会计", "审计", "税务", "投资", "资金", "成本"]),
    ("人力行政", ["人力", "hr", "招聘", "行政", "组织", "档案", "党群", "物业", "综合管理",
                  "培训", "薪酬", "员工"]),
    ("采购供应链", ["采购", "供应链", "物流", "物资", "物控", "调度", "资材", "仓储", "关务"]),
    ("品牌市场", ["品牌", "市场", "营销", "公关", "销售", "商务", "运营", "设计", "传播"]),
]


def guess_job_sub(title: str) -> str:
    """只在「职能」大类下用：把法务/财务/人力行政/采购供应链/品牌市场拆开。"""
    t = (title or "").lower()
    for name, words in JOB_SUB_RULES:
        for w in words:
            if w in t:
                return name
    return "其他职能"


def guess_job_cat(title: str, fam: str = "") -> str:
    """把岗位归到 9 个方向之一。命中不了就 '其他'。规则顺序即优先级。"""
    t = (title or "").lower()
    for name, words in JOB_CAT_RULES:
        for w in words:
            if w in t:
                return name
    # 标题看不出来时，才用「部门/项目」这种短字段兜底；
    # 正文摘要绝不能参与，否则「自研芯片端侧」会把算法岗判成芯片岗。
    f = (fam or "").strip().lower()
    if 0 < len(f) <= 12:
        for name, words in JOB_CAT_RULES:
            for w in words:
                if w in f:
                    return name
    return "其他"


# ---- 岗位的「要求」和「薪资」：能从正文里捞就捞，捞不到就空着 ----

REQ_HEAD = re.compile(r"(任职要求|岗位要求|职位要求|应聘要求|任职资格|我们需要你|我们希望|你会参与|要求如下)")
REQ_HINT = re.compile(r"(本科|硕士|博士|研究生|专业|熟悉|掌握|具备|年以上|应届)")
SALARY_RE = re.compile(
    r"(\d{1,3}(?:\.\d)?\s*[-~至到]\s*\d{1,3}(?:\.\d)?\s*(?:[kK]|千|万|元)"
    r"|年薪\s*\d{1,3}(?:\.\d)?\s*万?"
    r"|月薪\s*\d{1,3}(?:\.\d)?\s*[kK千元]"
    r"|\d{1,3}(?:\.\d)?\s*万\s*[-~至]\s*\d{1,3}(?:\.\d)?\s*万"
    r"|\d{1,3}\s*元\s*/\s*天)"
)


def pick_requirement(text: str, limit: int = 80) -> str | None:
    """从岗位正文里挑出一句『要求』。有『任职要求』这种小标题就用它后面的；
    没有就退一步，找第一句提到学历/专业的。都找不到返回 None。"""
    t = re.sub(r"\s+", " ", text or "").strip()
    if not t:
        return None
    m = REQ_HEAD.search(t)
    if m:
        tail = t[m.end():].lstrip("：: ，,。.")
        if len(tail) >= 8:
            return tail[:limit].rstrip("，,；;、") + ("…" if len(tail) > limit else "")
    for seg in re.split(r"(?<=[。；;])", t):
        seg = seg.strip(" 　")
        if 8 <= len(seg) <= 120 and REQ_HINT.search(seg):
            return seg[:limit].rstrip("，,；;、") + ("…" if len(seg) > limit else "")
    return None


def pick_salary(text: str) -> str | None:
    """捞薪资区间。校招 JD 大多不写，捞不到就 None（不猜）。"""
    m = SALARY_RE.search(re.sub(r"\s+", " ", text or ""))
    return m.group(1).strip() if m else None



def huawei_item(j: dict, jt: str, kind: str = "校招") -> dict:
    """把华为接口返回的一条职位，翻译成我们自己的条目格式。"""
    jid = j.get("jobId")
    title = (j.get("jobname") or j.get("nameCn") or "").strip()
    area = (j.get("jobArea") or "").replace("/", "·")
    fam = j.get("jobFamilyName") or ""
    dept = j.get("deptName") or ""
    degree = {1: "大专", 2: "本科", 3: "硕士", 4: "博士"}.get(j.get("degree"), "")
    exp = j.get("workYear")
    biz = (j.get("mainBusiness") or "").strip()
    req = (j.get("jobRequire") or "").strip()

    bits = [x for x in (area, fam, degree, ("%s 年经验" % exp) if exp else "") if x]
    head = " · ".join(bits)
    summary = re.sub(r"\s+", " ", (head + "。" + biz) if (head and biz) else (head or biz))[:120]

    return {
        "title": title,
        "url": ("https://career.huawei.com/reccampportal/portal5/"
                "campus-recruitment-detail.html?jobId=%s&dataSource=1" % jid),
        "published_at": (j.get("releaseDate") or "")[:10] or None,
        "deadline": (j.get("expirationDate") or "")[:10] or None,
        "summary": summary or None,
        "body_text": (biz + " " + req)[:2000],
        "require": pick_requirement(req) or pick_requirement(biz),
        "salary": pick_salary(biz + " " + req),
        "audience": ["不限"],
        # 就业大类下面一层是「公司」，所以 category 直接放公司名
        "category": "华为",
        "category_raw": "华为",
        "group": "就业",
        "firm": "华为",
        "jobcat": guess_job_cat(title, fam),
        "source": "华为招聘",
        "source_type": "华为招聘",
        "job_type": kind,
        "job_area": area or None,
        "job_dept": dept or None,
    }


def huawei_jobs(_url=None, max_items: int = 40) -> list:
    """华为职位。jobType=0 是校招（三个项目类型分开问），jobType=1 是社招。
    社招只要 10 条：那是给有工作经验的，堆多了对本科生是噪音。"""
    out, seen = [], set()
    plans = [("0", "1", "校招"), ("0", "2", "实习"), ("0", "3", "校招"), ("1", "1", "社招")]
    for job_type, jt, kind in plans:
        url = ("%s?jobType=%s&jobTypes=%s&language=zh_CN&curPage=1&pageSize=20"
               "&reqTime=%d" % (HUAWEI_JOB_API, job_type, jt, int(time.time() * 1000)))
        try:
            data = json.loads(fetch_json(url))
        except Exception as e:
            print("  [华为招聘] %s/%s 接口失败 %s: %s"
                  % (HUAWEI_JOB_TYPE_NAME.get(jt, jt), kind, type(e).__name__, e))
            continue
        rows = data.get("result") or []
        print("  [华为招聘] %s %s 当前开放 %d 条" % (kind, HUAWEI_JOB_TYPE_NAME.get(jt, jt), len(rows)))
        for j in rows:
            if kind == "社招" and len([x for x in out if x.get("kind") == "社招"]) >= 10:
                break
            jid = j.get("jobId")
            if not jid or jid in seen:
                continue
            seen.add(jid)
            out.append(huawei_item(j, jt, kind))
    return out


# ---------------- 小米 ----------------
# 接口难找：/campus 是营销页，真正的岗位接口在 opportunities.html 里动态加载的
# assets/js/jobs.js 中（不是 api.js —— 那个只有新闻和日程）。
XIAOMI_JOB_API = "https://hr.xiaomi.com/website/api/agent/searchJobPage"
XIAOMI_REFERER = "https://hr.xiaomi.com/opportunities.html"


def xiaomi_item(j: dict, kind: str = "校招") -> dict:
    """把小米接口的一条职位翻成我们自己的格式。"""
    title = (j.get("title") or "").strip()
    cities = j.get("cityZhNames") or []
    city = "·".join([c for c in cities[:3] if c])
    dept = (j.get("levelOneDeptName") or "").strip()
    desc = re.sub(r"\s+", " ", (j.get("description") or "")).strip()
    req = re.sub(r"\s+", " ", (j.get("requirement") or "")).strip()
    head = " · ".join([x for x in (city, dept) if x])
    summary = ((head + "。" + desc) if (head and desc) else (head or desc))[:120]

    # 详情页在 mioffice 域，接口里有时直接给 url
    url = j.get("url") or ("https://xiaomi.jobs.f.mioffice.cn/campus/position/%s/detail"
                           % j.get("jobPostId"))

    return {
        "title": title,
        "url": url,
        "published_at": (j.get("publishTime") or "")[:10] or None,
        # 小米岗位没有公开的截止日期，宁可空着也不编
        "deadline": None,
        "summary": summary or None,
        "body_text": (desc + " " + req)[:2000],
        "require": pick_requirement(req) or pick_requirement(desc),
        "salary": pick_salary(desc + " " + req),
        "audience": ["不限"],
        # 就业大类下面一层是「公司」，category 直接放公司名
        "category": "小米",
        "category_raw": "小米",
        "group": "就业",
        "firm": "小米",
        "jobcat": guess_job_cat(title, dept),
        "source": "小米招聘",
        "source_type": "小米招聘",
        "job_type": kind,
        "job_dept": dept or None,
    }


def _xiaomi_page(type_id: int, kind: str, cap: int) -> list:
    """拉小米某一类（2=校招 / 3=实习 / 1=社招）的前 cap 条。"""
    out, seen = [], set()
    page, page_total = 1, 1
    while page <= page_total and len(out) < cap:
        url = ("%s?keyword=&cityZhNames=&pageNum=%d&pageSize=60&type=%d&_t=%d"
               % (XIAOMI_JOB_API, page, type_id, int(time.time() * 1000)))
        try:
            data = json.loads(fetch_json(url, referer=XIAOMI_REFERER))
        except Exception as e:
            print("  [小米招聘] %s 第 %d 页失败 %s: %s" % (kind, page, type(e).__name__, e))
            break
        d = data.get("data") or {}
        rows = d.get("list") or []
        page_total = int(d.get("pageTotal") or 1)
        if page == 1:
            print("  [小米招聘] %s共 %s 条" % (kind, d.get("total")))
        for j in rows:
            jid = j.get("id")
            if not jid or jid in seen:
                continue
            seen.add(jid)
            out.append(xiaomi_item(j, kind))
            if len(out) >= cap:
                break
        page += 1
    return out


def xiaomi_jobs(_url=None, max_items: int = 20) -> list:
    """小米职位：校招 20 条 + 实习 6 条 + 社招 10 条。
    社招是给有工作经验的人，只取一点当参考，不然会把校招淹掉。"""
    out = _xiaomi_page(2, "校招", max_items)
    out += _xiaomi_page(3, "实习", 6)
    out += _xiaomi_page(1, "社招", 10)
    print("  [小米招聘] 取到 %d 条" % len(out))
    return out


# ---------------- 比亚迪 ----------------
# 坑：前端写的接口是 "/portal-api/xxx"，但 axios 的 baseURL 是 "/portal/api"，
# 所以真实网关要双前缀。只写一层会命中 Apache 静态服务，返回 404 的 "myserver" 页。
BYD_API = "https://job.byd.com/portal/api/portal-api"
BYD_TOPIC = "2076475538687475714"   # 校招主题 code，接口只做非空校验，填错也能通


def fetch_post_json(url: str, body: dict, referer: str, origin: str) -> str:
    """比亚迪要 POST + JSON body。"""
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"),
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": origin,
        "Referer": referer,
        "lang": "zh_CN",
    }, method="POST")
    with urllib.request.urlopen(req, timeout=25, context=CTX) as resp:
        return resp.read().decode("utf-8", "ignore")


def byd_item(j: dict) -> dict:
    title = (j.get("jobName") or "").strip()
    place = (j.get("workPlace") or "").replace(",", "·").strip()
    jt = (j.get("jobType") or "").strip()
    head = " · ".join([x for x in (place, jt) if x])
    return {
        "title": title,
        "url": ("https://job.byd.com/portal/pc/school/schoolPositionDetail?id=%s&abroad=%s&degree=%s"
                % (j.get("id"), j.get("abroad") or "", j.get("degree") or "")),
        "published_at": (j.get("updateTime") or "")[:10] or None,
        "deadline": None,          # 比亚迪不公开截止日期，宁可空着
        "summary": (head + "。比亚迪 2027 届校园招聘") if head else "比亚迪 2027 届校园招聘",
        "body_text": head,
        # 比亚迪列表接口只有岗位名/地点/类型，连 JD 都不给，这两项只能空着
        "require": None,
        "salary": None,
        "audience": ["不限"],
        "category": "比亚迪",
        "category_raw": "比亚迪",
        "group": "就业",
        "firm": "比亚迪",
        "jobcat": guess_job_cat(title, jt),
        "source": "比亚迪招聘",
        "source_type": "比亚迪招聘",
        "job_type": "校招",
        "job_dept": jt or None,
    }


def byd_jobs(_url=None, max_items: int = 20) -> list:
    """比亚迪 2027 届校招职位（实测约 367 条）。"""
    body = {
        "topicCode": BYD_TOPIC, "batch": "2027", "campusNature": "008501",
        "abroad": "00112", "degree": "", "jobType": [], "researchDirection": [],
        "workPlace": [], "keywords": "", "pageSize": 100, "pageIndex": 1,
    }
    try:
        data = json.loads(fetch_post_json(
            BYD_API + "/schoolPortal/queryPositionList", body,
            referer="https://job.byd.com/portal/pc/school/schoolPositionList",
            origin="https://job.byd.com"))
    except Exception as e:
        print("  [比亚迪招聘] 接口失败 %s: %s" % (type(e).__name__, e))
        return []
    rows = data.get("data") or []
    total = (data.get("page") or {}).get("totalCount")
    print("  [比亚迪招聘] 校招共 %s 条，取前 %d 条" % (total, min(len(rows), max_items)))
    return [byd_item(j) for j in rows][:max_items]


# ---------------- 腾讯校招（join.qq.com，匿名 JSON 接口） ----------------
TENCENT_API = "https://join.qq.com/api/v1/position/searchPosition"
TENCENT_DETAIL = ("https://join.qq.com/api/v1/jobDetails/getJobDetailsByPostId?postId=%s")


def tencent_item(p: dict, detail: dict) -> dict:
    title = (p.get("positionTitle") or "").strip()
    cities = "·".join((p.get("workCities") or "").split()[:4])
    proj = (p.get("recruitLabelName") or p.get("projectName") or "").strip()
    desc = to_text(detail.get("desc") or "")
    req = pick_requirement(to_text(detail.get("request") or ""))
    head = " · ".join([x for x in (cities, proj) if x])
    body = desc[:300]
    summary = ((head + "。" + body) if (head and body) else (head or body))[:160]
    return {
        "title": title,
        "url": "https://join.qq.com/postDetail.html?postId=%s" % (p.get("postId") or ""),
        "published_at": None,          # 列表接口不带发布时间
        "deadline": None,              # 也不带截止日期
        "summary": summary,
        "body_text": body,
        "require": req,
        "salary": None,
        "audience": ["不限"],
        "category": "腾讯",
        "category_raw": "腾讯",
        "group": "就业",
        "firm": "腾讯",
        "jobcat": guess_job_cat(title, ""),
        "source": "腾讯招聘",
        "source_type": "腾讯招聘",
        "job_type": proj or "校招",
        "job_dept": proj or None,
    }


def tencent_jobs(_url=None, max_items: int = 20) -> list:
    """腾讯校招（实测 881 条在招）。列表一次 100 条，详情另外拉 JD。"""
    out, seen = [], set()
    page = 1
    while len(out) < max_items and page <= 10:
        body = {"keyword": "", "pageIndex": page, "pageSize": 100, "workCountryType": 1,
                "bgList": [], "workCityList": [], "recruitCityList": [], "positionFidList": []}
        try:
            data = json.loads(fetch_post_json(
                TENCENT_API, body,
                referer="https://join.qq.com/post.html", origin="https://join.qq.com"))
        except Exception as e:
            print("  [腾讯招聘] 接口失败 %s: %s" % (type(e).__name__, e))
            return out
        block = (data.get("data") or {})
        rows = block.get("positionList") or []
        if not rows:
            break
        if page == 1:
            print("  [腾讯招聘] 在招 %s 条，取前 %d 条" % (block.get("count"), min(len(rows), max_items)))
        for p in rows:
            pid = str(p.get("postId") or "")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            out.append(p)
            if len(out) >= max_items:
                break
        page += 1

    items = []
    for p in out[:max_items]:
        detail = {}
        try:
            raw = urllib.request.urlopen(
                urllib.request.Request(TENCENT_DETAIL % p.get("postId"), headers={
                    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")}),
                timeout=20, context=CTX).read().decode("utf-8", "ignore")
            detail = (json.loads(raw).get("data") or {})
        except Exception:
            detail = {}
        items.append(tencent_item(p, detail))
    return items



# 这三家的校招站都是 Moka 建的，接口一样、返回体都加密，
# 所以解密和翻页都放在 moka.py 里，这里只写每家门口的 orgId/siteId。
MOKA_SITES = [
    ("中兴通讯", "https://app.mokahr.com/campus-recruitment/zte/46903", "zte", "46903"),
    ("大疆", "https://apply.careers.dji.com/campus-recruitment/dji/143359", "dji", "143359"),
    ("宁德时代", "https://talent.catl.com/campus-recruitment/catlhr/148948", "catlhr", "148948"),
]


def moka_item(j: dict, firm: str) -> dict:
    """把 Moka 的一条岗位翻成我们自己的格式。"""
    title = (j.get("title") or "").strip()
    locs = []
    for l in (j.get("locations") or []):
        nm = (l.get("cityName") or "").strip() or (l.get("address") or "").strip()
        if nm:
            locs.append(nm)
    city = "·".join(locs[:3])
    zn = ((j.get("zhineng") or {}).get("name") or "").strip()
    full = to_text(j.get("jobDescription") or "")
    desc = full[:300]

    # 岗位本身没有截止日期，但所属招聘项目可能有（比如「应届生招聘」到 2027-08-31）
    deadline = None
    try:
        deadline = j["projectFolder"]["settings"]["deliveryLimit"]["content"]["endDate"][:10] or None
    except Exception:                     # noqa: BLE001 —— 结构不保证有，取不到就当没有
        pass

    head = " · ".join([x for x in (city, zn) if x])
    summary = ((head + "。" + desc) if (head and desc) else (head or desc))[:120]

    return {
        "title": title,
        "url": "%s#/job/%s" % (j.get("_portal") or "", j.get("id")),
        "published_at": (j.get("publishedAt") or "")[:10] or None,
        "deadline": deadline,
        "summary": summary or None,
        "body_text": (full or "")[:2000],
        "require": pick_requirement(full),
        "salary": pick_salary(full),
        "audience": ["不限"],
        "category": firm,
        "category_raw": firm,
        "group": "就业",
        "firm": firm,
        "jobcat": guess_job_cat(title, zn),
        "source": firm + "招聘",
        "source_type": firm + "招聘",
        "job_type": "校招",
        "job_dept": zn or None,
    }


def moka_jobs(firm: str, portal: str, org: str, site: str, max_items: int = 20):
    """做成一家人、一个 parser 的样子，好塞进 SOURCES。"""
    def run(_url=None) -> list:
        try:
            rows = moka.all_jobs(portal, org, site, max_items=max_items)
        except Exception as e:            # noqa: BLE001
            print("  [%s] 接口失败 %s: %s" % (firm, type(e).__name__, e))
            return []
        out = []
        for j in rows:
            j["_portal"] = portal
            out.append(moka_item(j, firm))
        print("  [%s] 取到 %d 条岗位" % (firm, len(out)))
        return out
    return run


# 站点注册表：以后加一个新来源，就在这里加一行，别的都不用动
# ---------------- 美团校招（zhaopin.meituan.com，匿名 JSON 接口） ----------------
MEITUAN_API = "https://zhaopin.meituan.com/api/official/job/getJobList"
MEITUAN_TYPE = {"1": "校招", "2": "实习", "3": "社招"}


def meituan_item(j: dict) -> dict:
    title = (j.get("name") or "").strip()
    cities = [c.get("name") for c in (j.get("cityList") or []) if c.get("name")]
    city = "·".join(cities[:3])
    fam = (j.get("jobFamily") or "").strip()
    grp = (j.get("jobFamilyGroup") or "").strip()
    duty = to_text(j.get("jobDuty") or j.get("desc") or "")
    req = pick_requirement(to_text(j.get("jobRequirement") or ""))
    head = " · ".join([x for x in (city, fam, grp) if x])
    body = duty[:300]
    summary = ((head + "。" + body) if (head and body) else (head or body))[:160]
    jt = MEITUAN_TYPE.get(str(j.get("jobType")), "校招")
    return {
        "title": title,
        "url": "https://zhaopin.meituan.com/web/position/detail?jobUnionId=%s" % (j.get("jobUnionId") or ""),
        "published_at": (j.get("firstPostTime") or "")[:10] or None,
        "deadline": (j.get("expiredTime") or "")[:10] or None,
        "summary": summary,
        "body_text": body,
        "require": req,
        "salary": None,
        "audience": ["不限"],
        "category": "美团",
        "category_raw": "美团",
        "group": "就业",
        "firm": "美团",
        "jobcat": guess_job_cat(title, fam),
        "source": "美团招聘",
        "source_type": "美团招聘",
        "job_type": jt,
        "job_dept": fam or None,
    }


def _meituan_page(codes, cap: int, label: str) -> list:
    out, seen, page = [], set(), 1
    while len(out) < cap and page <= 10:
        body = {"page": {"pageNo": page, "pageSize": 50},
                "jobType": [{"code": c} for c in codes]}
        try:
            data = json.loads(fetch_post_json(
                MEITUAN_API, body,
                referer="https://zhaopin.meituan.com/web/campus",
                origin="https://zhaopin.meituan.com"))
        except Exception as e:
            print("  [美团招聘] %s 接口失败 %s: %s" % (label, type(e).__name__, e))
            return out
        block = data.get("data") or {}
        rows = block.get("list") or []
        if not rows:
            break
        if page == 1:
            print("  [美团招聘] %s %s 条" % (label, (block.get("page") or {}).get("totalCount")))
        for j in rows:
            jid = str(j.get("jobUnionId") or "")
            if not jid or jid in seen:
                continue
            seen.add(jid)
            out.append(j)
            if len(out) >= cap:
                break
        page += 1
    return out


def meituan_jobs(_url=None, max_items: int = 20) -> list:
    """美团职位：校招+实习（code 1/2）+ 社招（code 3，只取 10 条）。
    分页参数必须嵌在 page 对象里。"""
    out, seen = [], set()
    for codes, cap, label in ((( "1", "2"), max_items, "校招+实习"),
                              (("3",), 10, "社招")):
        for j in _meituan_page(codes, cap, label):
            jid = str(j.get("jobUnionId") or "")
            if jid in seen:
                continue
            seen.add(jid)
            out.append(meituan_item(j))
    return out


# ---------------- 字节跳动校招（jobs.bytedance.com，需先取 CSRF token） ----------------
BYTE_API = "https://jobs.bytedance.com/api/v1/search/job/posts"
BYTE_CSRF = "https://jobs.bytedance.com/api/v1/csrf/token"
BYTE_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"),
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "website-path": "campus",
    "Portal-Channel": "campus",
    "Portal-Platform": "pc",
    "Origin": "https://jobs.bytedance.com",
    "Referer": "https://jobs.bytedance.com/campus/position",
}


def _ms_to_date(v):
    """字节的时间是毫秒时间戳。"""
    try:
        return date.fromtimestamp(int(v) / 1000).isoformat()
    except Exception:                      # noqa: BLE001
        return None


def byte_item(j: dict) -> dict:
    title = (j.get("title") or "").strip()
    cities = [c.get("name") for c in (j.get("city_list") or []) if c.get("name")]
    if not cities:
        ci = j.get("city_info") or {}
        if ci.get("name"):
            cities = [ci["name"]]
    city = "·".join(cities[:3])
    info = j.get("job_post_info") or {}
    desc = to_text(j.get("description") or "")
    req = pick_requirement(to_text(j.get("requirement") or ""))
    rt = ((j.get("recruit_type") or {}).get("name") or "").strip()
    head = " · ".join([x for x in (city, rt) if x])
    body = desc[:300]
    summary = ((head + "。" + body) if (head and body) else (head or body))[:160]
    return {
        "title": title,
        "url": "https://jobs.bytedance.com/campus/position/%s/detail" % (j.get("id") or ""),
        "published_at": _ms_to_date(j.get("publish_time")),
        "deadline": _ms_to_date(info.get("expiry_time")),
        "summary": summary,
        "body_text": body,
        "require": req,
        "salary": None,
        "audience": ["不限"],
        "category": "字节跳动",
        "category_raw": "字节跳动",
        "group": "就业",
        "firm": "字节跳动",
        "jobcat": guess_job_cat(title, (j.get("job_category") or {}).get("name") if isinstance(j.get("job_category"), dict) else ""),
        "source": "字节招聘",
        "source_type": "字节招聘",
        "job_type": rt or "校招",
        "job_dept": rt or None,
    }


def bytedance_jobs(_url=None, max_items: int = 20) -> list:
    """字节校招（campus 域，实测 6000+ 条）。缺 x-csrf-token 会 405。"""
    import http.cookiejar
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    try:
        tok = json.loads(op.open(urllib.request.Request(
            BYTE_CSRF, data=b"{}", headers=BYTE_HEADERS, method="POST"), timeout=25
        ).read())["data"]["token"]
    except Exception as e:
        print("  [字节招聘] 取 csrf 失败 %s: %s" % (type(e).__name__, e))
        return []
    h = dict(BYTE_HEADERS)
    h["x-csrf-token"] = tok

    out, offset = [], 0
    while len(out) < max_items and offset < 400:
        body = json.dumps({"keyword": "", "limit": 50, "offset": offset,
                           "portal_type": 3}).encode("utf-8")
        try:
            d = json.loads(op.open(urllib.request.Request(
                BYTE_API, data=body, headers=h, method="POST"), timeout=30
            ).read())["data"]
        except Exception as e:
            print("  [字节招聘] 列表失败 %s: %s" % (type(e).__name__, e))
            break
        rows = d.get("job_post_list") or []
        if not rows:
            break
        if offset == 0:
            print("  [字节招聘] 校招 %s 条，取前 %d 条" % (d.get("count"), min(len(rows), max_items)))
        out.extend(rows)
        offset += len(rows)
    return [byte_item(j) for j in out[:max_items]]


SOURCES = [
    {"name": "教务处", "url": LIST_URL, "parser": parse_list, "key": "jwc"},
    {"name": "学生处", "url": "https://xsc.xjtu.edu.cn/xgdt/tzgg.htm", "parser": parse_list_xsc, "key": "xsc"},
    {"name": "电信学部", "url": "https://eie.xjtu.edu.cn/tzgg.htm", "parser": parse_list_eie, "key": "eieug"},
    {"name": "南洋书院", "url": "http://nanyang.xjtu.edu.cn/xwtz/tzgg.htm", "parser": parse_list_nanyang, "key": "ny"},
    {"name": "华为招聘", "url": HUAWEI_JOB_API, "parser": huawei_jobs, "key": "huawei", "detail": False},
    {"name": "小米招聘", "url": XIAOMI_JOB_API, "parser": xiaomi_jobs, "key": "xiaomi", "detail": False},
    {"name": "比亚迪招聘", "url": BYD_API, "parser": byd_jobs, "key": "byd", "detail": False},
    {"name": "腾讯招聘", "url": TENCENT_API, "parser": tencent_jobs, "key": "tencent", "detail": False},
    {"name": "美团招聘", "url": MEITUAN_API, "parser": meituan_jobs, "key": "meituan", "detail": False},
    {"name": "字节招聘", "url": BYTE_API, "parser": bytedance_jobs, "key": "byte", "detail": False},
]

# Moka 系公司：一行一家（名字, 门户, orgId, siteId）
for _firm, _portal, _org, _site in MOKA_SITES:
    SOURCES.append({
        "name": _firm + "招聘", "url": _portal,
        "parser": moka_jobs(_firm, _portal, _org, _site),
        "key": {"中兴通讯": "zte", "大疆": "dji", "宁德时代": "catl"}.get(_firm, _org),
        "detail": False,
    })

# 书院批量注册：每加一个书院，只在 SHUYUAN_SITES 里加一行
_SY_KEYS = {"彭康书院": "pk", "宗濂书院": "zl", "启德书院": "qd", "崇实书院": "cs", "南洋书院": "ny"}
for _name, _url in SHUYUAN_SITES:
    if any(s["name"] == _name for s in SOURCES):
        continue
    SOURCES.append({
        "name": _name, "url": _url, "key": _SY_KEYS.get(_name, _name),
        "parser": (lambda page_url, _n=_name: parse_list_shuyuan(page_url, _n)),
    })


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="all", choices=["all"] + [s["key"] for s in SOURCES])
    ap.add_argument("--limit", type=int, default=12, help="每个来源最多抓多少条详情")
    ap.add_argument("--out", default="raw.json")
    args = ap.parse_args()

    today = date.today()
    picked = [s for s in SOURCES if args.source in ("all", s["key"])]

    result, seen_url = [], set()
    for src in picked:
        try:
            listed = src["parser"](src["url"])
        except Exception as e:
            print("  [%s] 列表页失败 %s: %s" % (src["name"], type(e).__name__, e))
            continue
        cap = len(listed) if src.get("detail") is False else args.limit

        # 停更检测：列表页最新一条都超过 STALE_DAYS 天，说明这个源已经没人维护了，
        # 就不用再为它逐条开详情页（每个源 12 次请求，纯浪费）。
        stale = False
        if src.get("detail", True) and listed:
            newest = None
            for cand in listed:
                d = cand.get("published_at")
                if d and (newest is None or str(d) > str(newest)):
                    newest = d
            if newest:
                try:
                    nd = date.fromisoformat(str(newest)[:10])
                    if (today - nd).days > STALE_DAYS:
                        stale = True
                        print("%s 最新一条是 %s（%d 天前），判定停更，跳过详情抓取"
                              % (src["name"], newest, (today - nd).days))
                except Exception:
                    pass
        if stale:
            cap = 0
        if src.get("detail", True):
            print("%s 列表页 %d 条，取前 %d 条抓详情" % (src["name"], len(listed), min(cap, len(listed))))
        else:
            print("%s 接口返回 %d 条，取前 %d 条" % (src["name"], len(listed), min(cap, len(listed))))
        for i, it in enumerate(listed[:cap], 1):
            if it["url"] in seen_url:
                continue
            try:
                if src.get("detail", True):
                    it = crawl_detail(it, today, src["name"])
                else:
                    # JSON 源自己在 parser 里就把字段填好了，不用再开详情页
                    it.setdefault("source", src["name"])
            except Exception as e:
                print("  [%s %d] 失败 %s: %s" % (src["name"], i, type(e).__name__, it["title"][:20]))
                continue
            seen_url.add(it["url"])
            if it.get("jobcat") == "职能":
                it["subcat"] = guess_job_sub(it.get("title", ""))
            # 校招 / 社招 / 实习：岗位条目的第三级分类，页面上单独一行筛
            if it.get("group") == "就业":
                jt = it.get("job_type") or ""
                it["kind"] = "社招" if "社招" in jt else ("实习" if "实习" in jt else "校招")
            result.append(it)
            dl = it["deadline"] or "无截止日期"
            print("  [%s %d] %s  %-12s %s" % (src["name"], i, it["published_at"], dl, it["title"][:34]))
            time.sleep(0.4)  # 别把人家服务器打疼
        print()

    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    # 另外记一份"这次都抓了哪些源"——有的源今天 0 条（华为秋招收尾、书院没更新），
    # 它们不在 result 里，但页面上要显示"这个源我接了"。filter_rules 会读这个文件。
    Path(args.out).with_name("sources.json").write_text(
        json.dumps([s["name"] for s in SOURCES], ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写入 %s（%d 条，来自 %d 个来源）" % (args.out, len(result), len({x["source"] for x in result})))
    return 0


if __name__ == "__main__":
    sys.exit(main())
