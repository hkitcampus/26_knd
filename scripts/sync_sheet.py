#!/usr/bin/env python3
"""구글 시트(news 탭) → data/news.json 동기화.

- 시트 내용이 지난번과 같으면 파일을 건드리지 않는다(기존 내용 유지).
- 시트를 읽지 못하거나 형식이 어긋나면 파일을 건드리지 않고 실패로 끝낸다.
- 시트 주소는 저장소에 적지 않는다. 환경 변수 SHEET_ID(저장소 비밀값)로 받는다.

사용법
  SHEET_ID=... python3 scripts/sync_sheet.py        # 시트에서 읽기
  python3 scripts/sync_sheet.py --csv news.csv      # 내려받은 CSV로 시험
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "news.json")
COLUMNS = ["id", "date", "media", "title", "reporter", "url", "tone", "reason", "summary", "type",
           "companies", "body_read", "collected_at", "judged_at", "judge", "locked", "note"]
TONES = {"긍정", "부정", "중립", "미확인"}
TYPES = {"비판·검증 보도", "정부 해명 자료", "정부·당정 발표와 확대 계획", "참여기업 수료·개강·모집·행사 소식",
         "현장 사례·성과 조명", "커리어 페어·박람회", "단순 언급·기타"}
JUDGES = {"Muse", "사람", "기존"}
NEWS_GID = "0"

# 매체군: h 한경 계열, d 지정 언론사, a 머니투데이 계열, o 그 밖
NAME_RULES = {
    "한국경제": "h", "한국경제신문": "h", "한경닷컴": "h", "한국경제TV": "h", "한경비즈니스": "h", "매거진한경": "h",
    "한경매거진": "h", "한경ESG": "h", "한경머니": "h",
    "중앙일보": "d", "이데일리": "d", "머니투데이": "d", "조선일보": "d", "조선비즈": "d", "한겨레": "d",
    "한국일보": "d", "서울신문": "d", "매일경제": "d", "MBN": "d", "매경MBN": "d",
    "머니S": "a", "더벨": "a", "the300": "a", "theL": "a", "유니콘팩토리": "a", "티타임즈": "a", "대학경제": "a",
    "MTN": "a", "머니투데이방송": "a", "MTN 머니투데이방송": "a", "뉴스1": "a", "뉴시스": "a", "스타뉴스": "a",
    "OSEN": "a", "ize": "a", "PADO": "a",
}
DOMAIN_RULES = [
    ("wowtv.co.kr", "h"), ("hankyung.com", "h"),
    ("mtn.co.kr", "a"), ("moneys.co.kr", "a"), ("thebell.co.kr", "a"), ("unicornfactory.co.kr", "a"),
    ("ttimes.co.kr", "a"), ("news1.kr", "a"), ("newsis.com", "a"), ("starnewskorea.com", "a"),
    ("osen.co.kr", "a"), ("ize.co.kr", "a"), ("pado.kr", "a"),
    ("mt.co.kr", "d"), ("edaily.co.kr", "d"), ("chosun.com", "d"), ("hani.co.kr", "d"), ("hankookilbo.com", "d"),
    ("seoul.co.kr", "d"), ("mbn.co.kr", "d"), ("mk.co.kr", "d"), ("joongang.co.kr", "d"),
]
PREV = re.compile(r"^기존 판정: (\S+) · 근거: (.*) · 본문 확인: ([YN])$")


def group_of(media, url):
    if media in NAME_RULES:
        return NAME_RULES[media]
    host = urllib.parse.urlparse(url).netloc.lower() if url else ""
    if host and "google." not in host:
        for dom, g in DOMAIN_RULES:
            if host == dom or host.endswith("." + dom):
                return g
    return "o"


def fetch(gid):
    sheet_id = os.environ.get("SHEET_ID", "").strip()
    if not sheet_id:
        sys.exit("SHEET_ID가 없습니다. 저장소 Settings > Secrets and variables > Actions에 SHEET_ID 비밀값을 넣어 주세요.")
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (knd-sync)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode("utf-8-sig")
            ctype = r.headers.get("Content-Type", "")
    except Exception as e:  # 주소는 비밀값이므로 오류 문구에 싣지 않는다
        sys.exit(f"시트를 읽지 못했습니다: {type(e).__name__}")
    if "text/csv" not in ctype:
        sys.exit("시트가 CSV로 열리지 않았습니다. 시트 공유 설정(링크가 있는 모든 사용자)을 확인해 주세요.")
    return body


def convert(text):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or [c.strip() for c in rows[0][:len(COLUMNS)]] != COLUMNS:
        sys.exit("news 탭의 열 이름이나 순서가 바뀌었습니다. 동기화를 멈춥니다.")
    items, warns, seen = [], [], set()
    for n, raw in enumerate(rows[1:], start=2):
        r = dict(zip(COLUMNS, [c.strip() for c in raw] + [""] * len(COLUMNS)))
        if not any(r.values()):
            continue
        if not r["id"] or not r["media"] or not r["title"] or not re.fullmatch(r"\d{4}-\d\d-\d\d", r["date"]):
            warns.append(f"{n}행: id·날짜·매체·제목 중 빠졌거나 형식이 틀려 건너뜀")
            continue
        try:
            dt.date.fromisoformat(r["date"])
        except ValueError:
            warns.append(f"{n}행: 없는 날짜({r['date']})라 건너뜀")
            continue
        if r["id"] in seen:
            warns.append(f"{n}행: id {r['id']} 중복이라 건너뜀")
            continue
        seen.add(r["id"])
        tone = r["tone"] if r["tone"] in TONES else ""
        if r["tone"] and not tone:
            warns.append(f"{n}행: tone 값 '{r['tone']}'은 목록에 없어 판정 전으로 처리")
        url = r["url"] if re.match(r"https?://", r["url"]) else ""
        prev = PREV.match(r["note"])
        judge = r["judge"] if r["judge"] in JUDGES else ""
        it = {"id": r["id"], "d": r["date"], "g": group_of(r["media"], url), "m": r["media"], "t": r["title"],
              "r": r["reporter"] or "미확인", "u": url or None}
        if tone:
            it["s"], it["j"] = tone, judge or "Muse"
            it["rs"] = r["reason"]
            it["br"] = r["body_read"] if r["body_read"] in ("Y", "N") else ""
        elif prev:  # Muse가 아직 판정하지 않은 행은 예전에 확인한 판정을 임시로 보여 준다
            it["s"], it["j"], it["rs"], it["br"] = prev.group(1) if prev.group(1) in TONES else "미확인", "기존", prev.group(2), prev.group(3)
        else:
            it["s"], it["j"], it["rs"], it["br"] = "판정 전", "", "", ""
        if prev and tone:
            it["p"], it["pr"] = prev.group(1), prev.group(2)
        if r["summary"]:
            it["sm"] = r["summary"]
        if r["type"] in TYPES:
            it["y"] = r["type"]
        comps = [c.strip() for c in re.split(r"[,，、]", r["companies"]) if c.strip()]
        if comps:
            it["c"] = comps
        if r["locked"].upper() == "Y":
            it["lk"] = 1
        if not prev and r["note"] and not r["note"].startswith("자동 수집 이관"):
            it["n"] = r["note"]
        items.append(it)
    items.sort(key=lambda i: (i["d"], i["id"]), reverse=True)
    return items, warns


def main():
    if "--csv" in sys.argv:
        text = open(sys.argv[sys.argv.index("--csv") + 1], encoding="utf-8-sig").read()
    else:
        text = fetch(NEWS_GID)
    items, warns = convert(text)
    for w in warns[:50]:
        print("경고:", w)
    try:
        old = json.load(open(PATH, encoding="utf-8"))
    except (OSError, ValueError):
        old = {"items": []}
    old_items = old.get("items", [])
    if not items:
        sys.exit("시트에 쓸 수 있는 기사가 한 건도 없습니다. 기존 내용을 유지합니다.")
    if old.get("source") == "sheet" and len(items) < len(old_items) * 0.7:
        sys.exit(f"시트 기사 수({len(items)})가 지난번({len(old_items)})보다 크게 줄었습니다. 기존 내용을 유지합니다.")
    if old.get("source") == "sheet" and items == old_items:
        print(f"변경 없음: {len(items)}건. 기존 내용을 유지합니다.")
        return
    by_id = {i.get("id"): i for i in old_items if i.get("id")}
    added = sum(1 for i in items if i["id"] not in by_id) if by_id else len(items)
    changed = sum(1 for i in items if i["id"] in by_id and by_id[i["id"]] != i)
    for i in items:
        o = by_id.get(i["id"])
        if o and o.get("lk") and o.get("s") != i["s"]:
            print(f"경고: 검수 확정된 {i['id']}의 반응이 {o.get('s')} → {i['s']}로 바뀜")
    now = dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    data = {"source": "sheet", "updated": now, "added": added, "changed": changed, "items": items}
    with open(PATH, "w", encoding="utf-8") as f:
        f.write('{"source":"sheet","updated":%s,"added":%d,"changed":%d,"items":[\n' % (json.dumps(now), added, changed))
        f.write(",\n".join(json.dumps(i, ensure_ascii=False, separators=(",", ":")) for i in items))
        f.write("\n]}\n")
    json.load(open(PATH, encoding="utf-8"))  # 쓴 파일이 올바른 JSON인지 확인
    print(f"갱신: 전체 {len(items)}건, 새 기사 {added}건, 바뀐 기사 {changed}건 ({now})")


if __name__ == "__main__":
    main()
