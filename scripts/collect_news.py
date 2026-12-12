#!/usr/bin/env python3
"""K-뉴딜 아카데미 뉴스 수집기.

구글 뉴스 RSS에서 'K뉴딜 아카데미' 기사를 찾아 data/news.json에 쌓는다.
- 처음 실행하거나 --backfill 을 주면 2026-09-01부터 주 단위로 모두 훑는다.
- 그 뒤에는 최근 며칠만 다시 확인해 새 기사만 더한다.
- 사람이 직접 확인해 넣은 기사(src=manual)는 건드리지 않는다.
"""
import datetime as dt
import email.utils
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

START = dt.date(2026, 9, 1)
KST = dt.timezone(dt.timedelta(hours=9))
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "news.json")
QUERIES = ['"K뉴딜 아카데미"', '"K-뉴딜 아카데미"', '"K뉴딜아카데미"', '"케이뉴딜 아카데미"']
LOOKBACK_DAYS = 5
AUTO_NOTE = "자동 수집 · 제목 기준 분류"

# 매체군: h 한경 계열, d 지정 언론사, a 머니투데이 계열, o 그 밖
DOMAIN_RULES = [
    ("magazine.hankyung.com", "h", "한경비즈니스"), ("wowtv.co.kr", "h", "한국경제TV"), ("hankyung.com", "h", None),
    ("the300.mt.co.kr", "a", "the300"), ("thel.mt.co.kr", "a", "theL"), ("mtn.co.kr", "a", "MTN 머니투데이방송"),
    ("moneys.co.kr", "a", "머니S"), ("thebell.co.kr", "a", "더벨"), ("unicornfactory.co.kr", "a", "유니콘팩토리"),
    ("ttimes.co.kr", "a", "티타임즈"), ("news1.kr", "a", "뉴스1"), ("newsis.com", "a", "뉴시스"),
    ("starnewskorea.com", "a", "스타뉴스"), ("osen.co.kr", "a", "OSEN"), ("ize.co.kr", "a", "ize"), ("pado.kr", "a", "PADO"),
    ("mt.co.kr", "d", "머니투데이"), ("edaily.co.kr", "d", "이데일리"), ("biz.chosun.com", "d", "조선비즈"),
    ("chosun.com", "d", "조선일보"), ("hani.co.kr", "d", "한겨레"), ("hankookilbo.com", "d", "한국일보"),
    ("seoul.co.kr", "d", "서울신문"), ("mbn.co.kr", "d", "매경MBN"), ("mbn.mk.co.kr", "d", "매경MBN"),
    ("mk.co.kr", "d", "매일경제"), ("joongang.co.kr", "d", "중앙일보"),
]
NAME_RULES = {
    "한국경제": "h", "한경닷컴": "h", "한국경제TV": "h", "한경비즈니스": "h", "매거진한경": "h", "한경매거진": "h",
    "중앙일보": "d", "이데일리": "d", "머니투데이": "d", "조선일보": "d", "조선비즈": "d", "한겨레": "d",
    "한국일보": "d", "서울신문": "d", "매일경제": "d", "MBN": "d", "매경MBN": "d",
    "머니S": "a", "더벨": "a", "the300": "a", "theL": "a", "유니콘팩토리": "a", "티타임즈": "a", "대학경제": "a",
    "MTN": "a", "머니투데이방송": "a", "뉴스1": "a", "뉴시스": "a", "스타뉴스": "a", "OSEN": "a", "ize": "a", "PADO": "a",
}
NEG = re.compile(r"비판|논란|우려|지적|미달|부실|실효성|반쪽|저조|졸속|혈세|퍼주기|특혜|불공정|구멍|외면|의문|재탕|보여주기|허점|역부족|헛돈|낭비|빨간불|도마")
POS = re.compile(r"호평|호응|인기|경쟁률|취업 성공|만족|결실|우수|수상|디딤돌|발판|희망|성과 ?(거둬|냈|톡톡)|몰렸|북적")


def norm(title):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", title).lower()


def classify_group(name, url):
    host = urllib.parse.urlparse(url or "").netloc.lower()
    for dom, grp, label in DOMAIN_RULES:
        if host == dom or host.endswith("." + dom):
            return grp, label or name
    return NAME_RULES.get(name, "o"), name


def classify_tone(title):
    if NEG.search(title):
        return "부정"
    if POS.search(title):
        return "긍정"
    return "중립"


def fetch_rss(query, after, before):
    q = f"{query} after:{after.isoformat()} before:{before.isoformat()}"
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; knd-news-collector/1.0)"})
            with urllib.request.urlopen(req, timeout=30) as res:
                return res.read()
        except Exception as exc:  # 네트워크 오류는 잠시 뒤 다시 시도
            last = exc
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"RSS 요청 실패: {q}: {last}")


def parse_rss(xml_bytes):
    out = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src = it.find("source")
        name = (src.text or "").strip() if src is not None else ""
        src_url = src.get("url") if src is not None else ""
        pub = it.findtext("pubDate")
        if not title or not pub:
            continue
        if name and title.endswith(" - " + name):
            title = title[: -len(" - " + name)].strip()
        try:
            day = email.utils.parsedate_to_datetime(pub).astimezone(KST).date()
        except Exception:
            continue
        out.append({"title": title, "link": link, "name": name or "미상", "src_url": src_url, "day": day})
    return out


def key_of(item):
    return norm(item["t"]) + "|" + (item["g"] if item["g"] != "o" else item["m"])


def windows(first, last, step):
    cur = first
    while cur <= last:
        end = min(cur + dt.timedelta(days=step), last + dt.timedelta(days=1))
        yield cur, end
        cur = end


def collect(data, today, backfill, fetch=fetch_rss):
    items = data.setdefault("items", [])
    seen = {key_of(i) for i in items}
    has_auto = any(i.get("src") == "auto" for i in items)
    if backfill or not has_auto:
        spans = list(windows(START, today, 7))
    else:
        spans = [(max(START, today - dt.timedelta(days=LOOKBACK_DAYS)), today + dt.timedelta(days=1))]
    added = 0
    for after, before in spans:
        for q in QUERIES:
            for row in parse_rss(fetch(q, after, before)):
                if row["day"] < START or row["day"] > today:
                    continue
                grp, media = classify_group(row["name"], row["src_url"])
                item = {"d": row["day"].isoformat(), "g": grp, "m": media, "t": row["title"], "r": "미확인",
                        "s": classify_tone(row["title"]), "u": row["link"], "n": AUTO_NOTE, "src": "auto"}
                k = key_of(item)
                if k in seen:
                    continue
                seen.add(k)
                items.append(item)
                added += 1
            time.sleep(1.5)
    items.sort(key=lambda i: (i["d"], i["g"], i["m"], i["t"]), reverse=True)
    data["start"] = START.isoformat()
    data["updated"] = dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    data["last_run_added"] = added
    return added


def save(data, path=PATH):
    head = {k: v for k, v in data.items() if k != "items"}
    lines = ["{"] + [f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}," for k, v in head.items()]
    lines.append('  "items": [')
    rows = [json.dumps(i, ensure_ascii=False) for i in data["items"]]
    lines += ["    " + r + ("," if n < len(rows) - 1 else "") for n, r in enumerate(rows)]
    lines += ["  ]", "}"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    today = dt.datetime.now(KST).date()
    added = collect(data, today, "--backfill" in sys.argv)
    save(data)
    print(f"새 기사 {added}건, 전체 {len(data['items'])}건")


if __name__ == "__main__":
    main()
