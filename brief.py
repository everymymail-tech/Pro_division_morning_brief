"""프로본부 모닝 브리프 — 구글뉴스 수집, 같은 소식 묶기·순위, HTML 생성, 네이버 SMTP 발송."""
import argparse
import pickle
import re
import os
import smtplib
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, parsedate_to_datetime
from pathlib import Path

import config as C
from rank import cluster, pick_representative, rank_clusters, set_weights, similar
from applyhome import collect_applyhome
from indicators import ENERGY_INDICATORS, collect_indicators
from topnews import build_top  # noqa: F401 (6차에서 사용 중지)
from web import write_site
import kakao
from templates import render_html, render_text, subject

UA = "Mozilla/5.0 (compatible; ProMorningBrief/1.0)"
AD_LOG = []  # 광고성으로 제외한 기사 (실행 로그용)
NOISE_LOG = []  # 키워드별 노이즈(수상·봉사 등)로 제외한 기사


def fetch_rss(query, period="when:1d"):
    url = C.RSS_URL.format(q=urllib.parse.quote(f"{query} {period}"))
    last = None
    for attempt in range(C.REQUEST_RETRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=C.REQUEST_TIMEOUT) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            if attempt < C.REQUEST_RETRIES - 1:
                # 429(요청 과다)는 길게 쉬었다가 다시 시도
                wait = 30 * (attempt + 1) if getattr(e, "code", None) == 429 else 2 * (attempt + 1)
                time.sleep(wait)
    raise RuntimeError(f"{type(last).__name__}: {last}")


def parse_items(xml_bytes):
    root = ET.fromstring(xml_bytes)
    items = []
    for rank, it in enumerate(root.iter("item")):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        source_url = (src_el.get("url") or "") if src_el is not None else ""
        pub = it.findtext("pubDate")
        if not (title and link and pub):
            continue
        suffix = f" - {source}"
        if source and title.endswith(suffix):
            title = title[: -len(suffix)].strip()
        items.append({
            "title": title,
            "link": link,
            "source": source or "(언론사 미상)",
            "source_url": source_url,
            "published": parsedate_to_datetime(pub).astimezone(timezone.utc),
            "rank": rank,  # 구글 관련도 순위 (0부터)
        })
    return items


def is_blocked(source_url):
    host = urllib.parse.urlparse(source_url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in C.BLOCKED_DOMAINS)


def src_match(a, entries):
    """기사의 언론사가 목록(도메인 또는 언론사명)에 있는지."""
    host = urllib.parse.urlparse(a.get("source_url", "")).netloc.lower()
    for e in entries:
        if "." in e:
            if host == e or host.endswith("." + e):
                return True
        elif a["source"] == e:
            return True
    return False


def collect(start, end, period="when:1d"):
    """start < 게시 시각 <= end 인 기사를 모은다. period는 구글뉴스 1차 기간 필터."""
    now = end
    # 1) 키워드별 수집 — 검색어가 여러 개면 각각 받아 합친다 (기간·제외 출처·광고 필터)
    ad_re = re.compile("|".join(C.AD_PATTERNS), re.I)
    promo_re = re.compile("|".join(C.PROMO_PATTERNS), re.I)
    pools = {}
    first = True
    for name, queries in C.KEYWORDS:
        rules = C.KEYWORD_RULES.get(name, {})
        noise_re = re.compile("|".join(rules["noise"])) if rules.get("noise") else None
        merged, errors = {}, []
        for q in queries:
            if not first:
                time.sleep(C.REQUEST_INTERVAL)
            first = False
            try:
                for a in parse_items(fetch_rss(q, period)):
                    if not (start < a["published"] <= now) or is_blocked(a["source_url"]):
                        continue
                    if ad_re.search(a["title"]):
                        AD_LOG.append((name, a["title"], a["source"]))
                        continue  # 광고성 기사
                    if rules.get("allow") and not src_match(a, rules["allow"]):
                        continue  # 화이트리스트 밖 언론사
                    if promo_re.search(a["title"]):
                        NOISE_LOG.append((name, a["title"], a["source"]))
                        continue  # 대외수상·봉사 등 홍보성 기사
                    if noise_re and noise_re.search(a["title"]):
                        NOISE_LOG.append((name, a["title"], a["source"]))
                        continue  # 수상·봉사 등 노이즈
                    old = merged.get(a["link"])
                    if old is None or a["rank"] < old["rank"]:
                        merged[a["link"]] = a
            except Exception as e:  # noqa: BLE001
                errors.append(f"{q}: {e}")
        # 검색어가 하나라도 성공하면 결과를 쓰고, 모두 실패하면 실패로 표시
        pools[name] = (list(merged.values()) if len(errors) < len(queries)
                       else RuntimeError("; ".join(errors)))
    # 2) 그날 전체 제목으로 글자쌍 가중치 계산
    set_weights([a["title"] for p in pools.values() if isinstance(p, list) for a in p])

    # 3) 키워드 순서대로 같은 소식 묶기 → 순위 → 대표 기사 선정
    shown_sigs = []  # 앞 키워드에 이미 실린 소식 (제목 글자쌍)
    sections = []
    for name, queries in C.KEYWORDS:
        sec = {"name": name, "query": " | ".join(queries), "articles": [], "error": None}
        pool = pools[name]
        if isinstance(pool, Exception):
            sec["error"] = str(pool)[:200]
        else:
            groups = rank_clusters(cluster(pool, C.CLUSTER_THRESHOLD), C.MAJOR_SOURCES)
            prio = C.KEYWORD_RULES.get(name, {}).get("priority")
            if prio:  # 주요신문사 기사가 있는 소식을 먼저 (그 안에서는 기존 순위 유지)
                groups.sort(key=lambda g: not any(src_match(m, prio) for m in g))
            per_source = {}
            for members in groups:
                # 앞 키워드에서 이미 다룬 소식이면 묶음째 건너뜀
                if any(similar(m["_bg"], s, C.CLUSTER_THRESHOLD) for m in members for s in shown_sigs):
                    continue
                cands = [m for m in members if per_source.get(m["source"], 0) < C.MAX_PER_SOURCE]
                if not cands:
                    continue  # 같은 언론사 쏠림 방지
                pc = [m for m in cands if prio and src_match(m, prio)]
                rep = dict(pick_representative(pc or cands, C.MAJOR_SOURCES))
                rep["keyword"] = name
                rep["titles"] = [(m["title"], m["source"]) for m in members[:12]]
                rep["coverage"] = len({m["source"] for m in members})
                per_source[rep["source"]] = per_source.get(rep["source"], 0) + 1
                shown_sigs.extend(m["_bg"] for m in members)
                sec["articles"].append(rep)
                if len(sec["articles"]) >= C.ARTICLES_PER_KEYWORD:
                    break
        print(f"[{name}] {'실패: ' + sec['error'] if sec['error'] else str(len(sec['articles'])) + '건'}")
        sections.append(sec)
    return sections, start


def send(subj, html, text):
    missing = [k for k in ("SMTP_USER", "SMTP_PASSWORD", "MAIL_TO") if not os.environ.get(k)]
    if missing:
        print(f"발송 실패: GitHub Secrets에 {', '.join(missing)} 값이 없습니다.", flush=True)
        sys.exit(1)
    user = os.environ["SMTP_USER"].strip()
    pw = os.environ["SMTP_PASSWORD"].strip()
    # 받는 사람 여러 명: 쉼표(,)나 세미콜론(;)으로 구분
    tos = [x.strip() for x in re.split(r"[,;]", os.environ["MAIL_TO"]) if x.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subj
    msg["From"] = formataddr((C.NEWSLETTER_NAME, user))
    msg["To"] = ", ".join(tos)
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    last = None
    for attempt in range(3):
        try:
            with smtplib.SMTP(C.SMTP_HOST, C.SMTP_PORT, timeout=30) as s:
                s.starttls()
                s.login(user, pw)
                s.sendmail(user, tos, msg.as_string())
            print(f"발송 완료 → {', '.join(tos)}")
            return
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"발송 시도 {attempt + 1}/3 실패: {type(e).__name__}: {e}", flush=True)
            time.sleep(5 * (attempt + 1))
    print(f"발송 실패: {type(last).__name__}: {last}", flush=True)
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="발송하지 않고 out/brief.html 저장")
    ap.add_argument("--date", help="기준일 YYYY-MM-DD (KST 그날 00:00~24:00 기사). 없으면 실행 시각 직전 24시간")
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    if args.date:
        day = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=C.KST)
        start, end = day, day + timedelta(days=1)
        # 구글뉴스 날짜 연산자는 하루 단위라 앞뒤로 하루씩 넓혀 받고, 코드에서 정확히 거른다
        period = f"after:{(day - timedelta(days=1)):%Y-%m-%d} before:{(day + timedelta(days=2)):%Y-%m-%d}"
        sections, start = collect(start, end, period)
        subj = subject(day)
        base_day = day.date()
        page_day = day.date()
    else:
        end = now
        sections, start = collect(now - C.WINDOW, end)
        subj = subject(now)
        page_day = now.astimezone(C.KST).date()
        base_day = (now.astimezone(C.KST) - timedelta(days=1)).date()  # 아침 발송: 전날 시장 마감 기준
    indicators = collect_indicators(base_day)
    energy = collect_indicators(base_day, ENERGY_INDICATORS) if ENERGY_INDICATORS else None
    applyhome = collect_applyhome(base_day)
    top = None  # 오늘의 핵심 뉴스 3건은 6차에서 삭제 (topnews.py는 남겨 둠)
    Path("out").mkdir(exist_ok=True)
    with open("out/data.pkl", "wb") as f:  # 디자인만 바꿔 다시 그릴 때 쓰는 수집 결과 사본
        pickle.dump({"page_day": page_day, "sections": sections, "indicators": indicators,
                     "applyhome": applyhome, "now": now}, f)
    # 웹페이지(GitHub Pages)용 날짜별 페이지 — site/YYYY-MM-DD.html
    write_site(C.SITE_DIR, page_day, sections, indicators, applyhome, now)
    site_url = os.environ.get("SITE_URL", "").strip()
    web_url = f"{site_url.rstrip('/')}/{page_day:%Y-%m-%d}.html" if site_url else None
    html = render_html(sections, start, end, subj, now, indicators, base_day, energy, top, applyhome, web_url)
    text = render_text(sections, start, end, indicators, base_day, energy, top, applyhome)

    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "brief.html").write_text(html, encoding="utf-8")
    print(f"제목: {subj}")
    print(f"광고성 제외 {len(AD_LOG)}건")
    for n, t, src in AD_LOG:
        print(f"  - [{n}] {t} ({src})")
    print(f"홍보성(수상·봉사 등) 제외 {len(NOISE_LOG)}건")
    for n, t, src in NOISE_LOG:
        print(f"  - [{n}] {t} ({src})")
    if not args.dry_run:
        send(subj, html, text)
        kakao.notify(subj, sections, indicators, web_url)  # 카톡 '나에게 보내기' (설정했을 때만)


if __name__ == "__main__":
    sys.exit(main())
