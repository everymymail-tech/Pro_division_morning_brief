"""GitHub Pages용 웹페이지 — 날짜별 브리프 페이지와 목록(보관함) 페이지.

site/
  index.html          날짜 목록 (최신이 위)
  YYYY-MM-DD.html     그날 브리프
  dates.json          발행된 날짜 목록 (페이지의 이전/다음 이동에 사용)
  style.css           공통 스타일 (네이버 기본 화면처럼 흰 바탕·초록 포인트·간결한 목록)

메일과 같은 데이터(키워드별 기사, 금융지표, 청약 현황)를 쓰며, 기존 날짜 페이지는 건드리지 않고
그날 페이지만 새로 쓰거나 덮어쓴다. 목록과 dates.json은 site/ 안의 날짜 파일을 훑어 매번 다시 만든다.
"""
import json
import re
from html import escape
from pathlib import Path

from config import KST, NEWSLETTER_NAME

WEEKDAYS = "월화수목금토일"
DATE_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.html$")

CSS = """:root{--g:#03c75a;--g2:#02a64b;--bg:#f5f6f7;--line:#e5e8eb;--ink:#191f28;--sub:#6b7684;--mute:#8b95a1;--up:#e5302f;--dn:#1f6fe5}
*{box-sizing:border-box}
html{scroll-padding-top:104px}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","맑은 고딕",sans-serif;-webkit-text-size-adjust:100%}
a{color:inherit;text-decoration:none}
.top{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:10}
.bar{max-width:760px;margin:0 auto;display:flex;align-items:center;gap:10px;padding:0 16px;height:54px}
.logo{display:flex;align-items:center;gap:6px;font-weight:800;font-size:17px;color:var(--g);white-space:nowrap}
.logo i{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:5px;background:var(--g);color:#fff;font-style:normal;font-size:13px}
.logo span{color:var(--ink)}
.date{margin-left:auto;display:flex;align-items:center;gap:2px;font-size:14px;font-weight:600}
.date a{display:inline-grid;place-items:center;width:32px;height:32px;border-radius:50%;color:var(--sub);font-size:18px}
.date a:hover{background:var(--bg)}
.date a.off{visibility:hidden}
.tabs{max-width:760px;margin:0 auto;display:flex;gap:6px;overflow-x:auto;padding:8px 16px 10px;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tabs a{flex:none;padding:5px 11px;border:1px solid var(--line);border-radius:16px;font-size:13px;color:var(--sub);background:#fff}
.tabs a:hover,.tabs a.on{border-color:var(--g);color:var(--g2)}
.tabs b{color:var(--g2);font-weight:700;margin-left:3px}
main{max-width:760px;margin:0 auto;padding:12px 12px 40px}
.card{background:#fff;border-radius:10px;margin-bottom:10px;padding:16px 16px 6px;border:1px solid #eef0f2}
.card h2{margin:0 0 6px;font-size:16px;font-weight:700;display:flex;align-items:baseline;gap:6px}
.card h2 small{font-size:12px;font-weight:400;color:var(--mute)}
.list{list-style:none;margin:0;padding:0}
.list li{padding:10px 0;border-top:1px solid #f2f4f6}
.list li:first-child{border-top:0}
.list a{display:block;font-size:15px;line-height:1.45}
.list a:hover{text-decoration:underline;text-underline-offset:3px}
.meta{font-size:12px;color:var(--mute);margin-top:3px}
.meta .cov{color:var(--g2);font-weight:600}
.empty{color:var(--mute);font-size:14px;padding:6px 0 12px}
.err{color:var(--up);font-size:14px;padding:6px 0 12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{font-weight:600;color:var(--sub);text-align:right;padding:8px 4px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:8px 4px;border-bottom:1px solid #f2f4f6;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
td b{font-weight:700}
.up{color:var(--up)}.dn{color:var(--dn)}.flat{color:var(--mute)}
.d{font-size:11px;color:var(--mute)}
.scroll{overflow-x:auto}
.note{font-size:11px;color:var(--mute);padding:8px 0 10px;line-height:1.5}
h3{font-size:13px;margin:12px 0 2px;color:var(--sub)}
.foot{max-width:760px;margin:0 auto;padding:0 16px 30px;font-size:12px;color:var(--mute);text-align:center}
.foot a{color:var(--sub);text-decoration:underline}
.arch .month{font-size:13px;font-weight:700;color:var(--sub);margin:14px 0 4px}
.arch .month:first-child{margin-top:0}
.arch li a{display:flex;justify-content:space-between;align-items:center}
.arch li span{font-size:12px;color:var(--mute)}
.latest{display:block;background:var(--g);color:#fff;border-radius:10px;padding:16px;margin-bottom:10px}
.latest small{opacity:.85;font-size:12px}
.latest strong{display:block;font-size:18px;margin-top:2px}
.short{display:none}
@media(max-width:560px){.bar{height:50px}.logo{font-size:16px}table{font-size:12.5px}th,td{padding:8px 3px}
.full{display:none}.short{display:inline}td:first-child{max-width:7.5em}}
"""


def _day_label(d):
    return f"{d:%Y.%m.%d}({WEEKDAYS[d.weekday()]})"


def _t(dt):
    return dt.astimezone(KST).strftime("%m.%d %H:%M")


def _num(v, kind):
    if kind == "rate":
        s = f"{v:.3f}".rstrip("0")
        return (s + "0" if s.endswith(".") or len(s.split(".")[1]) < 2 else s) + "%"
    return f"{v:,.2f}"


def _chg(v, base, kind):
    if base is None:
        return "-", "flat"
    d = v - base
    if not round(d, 6):
        return ("0.00%p" if kind == "rate" else "0.00 (0.00%)"), "flat"
    cls, arrow = ("up", "▲") if d > 0 else ("dn", "▼")
    if kind == "rate":
        return f"{arrow} {_num(abs(d), 'rate')[:-1]}%p", cls
    # 좁은 화면에서는 변동률만 보여준다 (.full은 숨기고 .short만)
    return (f'<span class="full">{arrow} {abs(d):,.2f} ({d / base * 100:+.2f}%)</span>'
            f'<span class="short">{arrow} {abs(d / base * 100):.2f}%</span>'), cls


def _head(title, desc):
    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title><meta name="description" content="{escape(desc)}">'
            f'<link rel="stylesheet" href="style.css"></head><body>')


def _logo():
    return f'<a class="logo" href="index.html"><i>P</i>{escape(NEWSLETTER_NAME.replace("모닝 브리프", ""))}<span>모닝 브리프</span></a>'


def _indicators(rows, base_day):
    if not rows:
        return ""
    body = []
    for r in rows:
        if r["error"]:
            body.append(f'<tr><td>{escape(r["name"])}</td><td colspan="3" class="flat">수집 실패</td></tr>')
            continue
        d = "" if r["date"] == base_day else f' <span class="d">({r["date"]:%m.%d})</span>'
        c1, k1 = _chg(r["value"], r["prev"], r["kind"])
        c2, k2 = _chg(r["value"], r["year"], r["kind"])
        body.append(f'<tr><td>{escape(r["name"])}</td><td><b>{_num(r["value"], r["kind"])}</b>{d}</td>'
                    f'<td class="{k1}">{c1}</td><td class="{k2}">{c2}</td></tr>')
    return ('<section class="card" id="ind"><h2>주요 금융지표 <small>'
            f'{base_day:%m.%d} 기준</small></h2><div class="scroll"><table>'
            '<tr><th>지표</th><th>수치/종가</th><th>전일 대비</th><th>1년 전 대비</th></tr>'
            + "".join(body) + '</table></div><div class="note">기준일 이전 가장 최근 값(괄호는 값의 날짜). '
            '국내: 한국은행 ECOS · 미국·WTI: FRED. WTI는 현물 가격이며 며칠 늦을 수 있음.</div></section>')


def _link(url, text):
    return f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>' if url else escape(text)


def _applyhome(data):
    if data is None:
        return ""
    if data.get("error"):
        return (f'<section class="card" id="apply"><h2>청약 현황 <small>청약홈</small></h2>'
                f'<div class="err">수집 실패: {escape(data["error"])}</div></section>')
    n = "".join(
        f'<tr><td>{_link(x["url"], x["name"])}'
        f'<div class="d">{escape(x["region"])}</div></td><td>{x["units"]:,}</td><td>{escape(x["period"])}</td></tr>'
        for x in data["notices"]) or '<tr><td colspan="3" class="flat">기준일에 나온 분양공고가 없습니다.</td></tr>'
    c = "".join(
        f'<tr><td>{escape(x["name"])}<div class="d">{escape(x["region"])}</div></td><td>{x["supply"]:,}</td>'
        f'<td>{x["req"]:,}</td><td class="{"up" if x["rate"] >= 10 else ""}"><b>{x["rate"]:.2f}:1</b></td></tr>'
        for x in data["competition"]) or '<tr><td colspan="4" class="flat">최근 접수를 마친 단지가 없습니다.</td></tr>'
    return ('<section class="card" id="apply"><h2>청약 현황 <small>청약홈</small></h2>'
            '<h3>신규 분양공고</h3><div class="scroll"><table><tr><th>단지</th><th>공급세대</th><th>청약 접수</th></tr>'
            f'{n}</table></div><h3>청약 경쟁률 (최근 접수 마감)</h3><div class="scroll"><table>'
            f'<tr><th>단지</th><th>공급</th><th>접수</th><th>평균 경쟁률</th></tr>{c}</table></div>'
            '<div class="note">출처: 한국부동산원 청약홈. 접수 건수는 추후 일부 바뀔 수 있음.</div></section>')


def render_day(day, sections, indicators=None, applyhome=None, generated=None):
    total = sum(len(s["articles"]) for s in sections)
    tabs = ['<a href="#ind">금융지표</a>'] if indicators else []
    if applyhome is not None:
        tabs.append('<a href="#apply">청약</a>')
    tabs += [f'<a href="#k{i}">{escape(s["name"])}<b>{len(s["articles"])}</b></a>' for i, s in enumerate(sections)]
    cards = []
    for i, s in enumerate(sections):
        if s["error"]:
            inner = f'<div class="err">수집 실패: {escape(s["error"])}</div>'
        elif not s["articles"]:
            inner = '<div class="empty">해당 기간 기사가 없습니다.</div>'
        else:
            inner = '<ul class="list">' + "".join(
                f'<li><a href="{escape(a["link"])}" target="_blank" rel="noopener">{escape(a["title"])}</a>'
                f'<div class="meta">{escape(a["source"])} · {_t(a["published"])}'
                + (f' · <span class="cov">{a["coverage"]}개 언론</span>' if a.get("coverage", 1) > 1 else "")
                + '</div></li>' for a in s["articles"]) + "</ul>"
        cards.append(f'<section class="card" id="k{i}"><h2>{escape(s["name"])} <small>{len(s["articles"])}건</small></h2>{inner}</section>')
    gen = f' · 생성 {generated.astimezone(KST):%Y.%m.%d %H:%M}' if generated else ""
    return (_head(f"{NEWSLETTER_NAME} {_day_label(day)}", f"{_day_label(day)} 부동산 뉴스 {total}건과 주요 금융지표")
            + f'<header class="top"><div class="bar">{_logo()}<div class="date">'
            f'<a id="prev" class="off" href="#" aria-label="이전 날짜">‹</a>{_day_label(day)}'
            f'<a id="next" class="off" href="#" aria-label="다음 날짜">›</a></div></div>'
            f'<nav class="tabs">{"".join(tabs)}</nav></header><main>'
            + _indicators(indicators, day) + _applyhome(applyhome) + "".join(cards)
            + f'</main><div class="foot">총 {total}건 · 출처 Google News · 같은 소식을 다룬 언론사 수가 많은 순{gen}'
            f'<br><a href="index.html">지난 브리프 전체 보기</a></div>'
            + """<script>{const me=location.pathname.split('/').pop().replace('.html','');
fetch('dates.json').then(r=>r.json()).then(ds=>{const i=ds.indexOf(me);
const set=(id,d)=>{const a=document.getElementById(id);if(d){a.href=d+'.html';a.classList.remove('off')}};
if(i>=0){set('prev',ds[i+1]);set('next',ds[i-1])}}).catch(()=>{});
const tabs=[...document.querySelectorAll('.tabs a')];
const io=new IntersectionObserver(es=>{es.forEach(e=>{if(e.isIntersecting){tabs.forEach(t=>t.classList.toggle('on',t.getAttribute('href')==='#'+e.target.id))}})},{rootMargin:'-110px 0px -70% 0px'});
document.querySelectorAll('main section').forEach(s=>io.observe(s));}</script></body></html>""")


def render_index(dates):
    """dates: 최신순 'YYYY-MM-DD' 목록"""
    from datetime import date
    parse = lambda s: date.fromisoformat(s)  # noqa: E731
    if not dates:
        body = '<section class="card"><div class="empty">아직 발행된 브리프가 없습니다.</div></section>'
    else:
        latest = parse(dates[0])
        body = (f'<a class="latest" href="{dates[0]}.html"><small>오늘의 브리프</small>'
                f'<strong>{_day_label(latest)} 브리프 보기 ›</strong></a><section class="card arch"><h2>지난 브리프</h2>')
        month = None
        for s in dates:
            d = parse(s)
            if (d.year, d.month) != month:
                if month:
                    body += "</ul>"
                month = (d.year, d.month)
                body += f'<div class="month">{d.year}년 {d.month}월</div><ul class="list">'
            body += f'<li><a href="{s}.html">{_day_label(d)}<span>›</span></a></li>'
        body += "</ul></section>"
    return (_head(NEWSLETTER_NAME, "날짜별 프로본부 모닝 브리프 모음")
            + f'<header class="top"><div class="bar">{_logo()}<div class="date">보관함</div></div></header>'
            f'<main>{body}</main><div class="foot">매일 아침 7시 전후 업데이트</div></body></html>')


def write_site(site_dir, day, sections, indicators=None, applyhome=None, generated=None):
    site = Path(site_dir)
    site.mkdir(parents=True, exist_ok=True)
    (site / "style.css").write_text(CSS, encoding="utf-8")
    (site / f"{day:%Y-%m-%d}.html").write_text(
        render_day(day, sections, indicators, applyhome, generated), encoding="utf-8")
    dates = sorted((m.group(1) for p in site.iterdir() if (m := DATE_FILE.match(p.name))), reverse=True)
    (site / "dates.json").write_text(json.dumps(dates), encoding="utf-8")
    (site / "index.html").write_text(render_index(dates), encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")
    print(f"[웹] site/{day:%Y-%m-%d}.html 저장 (전체 {len(dates)}일)")
    return dates
