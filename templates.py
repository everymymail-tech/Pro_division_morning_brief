from html import escape

from config import KST, NEWSLETTER_NAME, TOPIC

WEEKDAYS = "월화수목금토일"


def fmt(dt):
    return dt.astimezone(KST).strftime("%m-%d %H:%M")


def cov(a):
    n = a.get("coverage", 1)
    return f' · <b style="color:#1a5fb4">{n}개 언론 보도</b>' if n > 1 else ""


def web_btn(url):
    if not url:
        return ""
    return (f'<div style="margin-top:12px"><a href="{escape(url)}" style="display:inline-block;padding:7px 14px;'
            f'background:#03c75a;color:#fff;border-radius:16px;font-size:13px;font-weight:700;text-decoration:none">'
            f'웹에서 보기 ›</a></div>')


def subject(now):
    k = now.astimezone(KST)
    return f"[{NEWSLETTER_NAME}] {k:%Y-%m-%d} ({WEEKDAYS[k.weekday()]})"


def render_html(sections, start, end, subj=None, generated=None, indicators=None, base_day=None,
                energy=None, top_news=None, applyhome=None, web_url=None):
    subj = subj or subject(end)
    generated = generated or end
    total = sum(len(s["articles"]) for s in sections)
    toc = []
    for i, s in enumerate(sections):
        cnt = "실패" if s["error"] else f'{len(s["articles"])}'
        color = "#c0392b" if s["error"] else ("#999" if not s["articles"] else "#1a5fb4")
        toc.append(
            f'<a href="#k{i}" style="display:inline-block;margin:0 6px 6px 0;padding:4px 9px;'
            f'border:1px solid #dde3ea;border-radius:12px;font-size:12px;color:#333;text-decoration:none">'
            f'{escape(s["name"])} <b style="color:{color}">{cnt}</b></a>'
        )

    body = []
    for i, s in enumerate(sections):
        rows = []
        if s["error"]:
            rows.append(
                f'<tr><td style="padding:10px 0;color:#c0392b;font-size:14px">'
                f'수집 실패: {escape(s["error"])}</td></tr>'
            )
        elif not s["articles"]:
            rows.append(
                '<tr><td style="padding:10px 0;color:#888;font-size:14px">'
                "직전 24시간 내 기사가 없습니다.</td></tr>"
            )
        for n, a in enumerate(s["articles"], 1):
            rows.append(
                '<tr><td style="padding:9px 0;border-bottom:1px solid #eef1f4">'
                f'<div style="font-size:15px;line-height:1.45">'
                f'<span style="color:#999;margin-right:6px">{n}.</span>'
                f'<a href="{escape(a["link"])}" style="color:#111;text-decoration:none">{escape(a["title"])}</a></div>'
                f'<div style="font-size:12px;color:#888;margin-top:3px;padding-left:20px">'
                f'{escape(a["source"])} · {fmt(a["published"])}{cov(a)}</div></td></tr>'
            )
        badge = "수집 실패" if s["error"] else f'{len(s["articles"])}건'
        body.append(
            f'<tr><td id="k{i}" style="padding:22px 0 4px">'
            f'<div style="font-size:17px;font-weight:700;color:#0b2e59;border-left:4px solid #1a5fb4;padding-left:9px">'
            f'{escape(s["name"])} <span style="font-size:12px;font-weight:400;color:#888">{badge}</span></div>'
            f'</td></tr><tr><td><table width="100%" cellpadding="0" cellspacing="0">{"".join(rows)}</table></td></tr>'
        )

    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(subj)}</title></head>
<body style="margin:0;padding:0;background:#f3f5f8;font-family:'Apple SD Gothic Neo','Malgun Gothic',sans-serif">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f5f8"><tr><td align="center" style="padding:24px 12px">
<table width="100%" cellpadding="0" cellspacing="0" style="max-width:680px;background:#fff;border-radius:8px">
<tr><td style="background:#0b2e59;color:#fff;padding:22px 26px;border-radius:8px 8px 0 0">
<div style="font-size:12px;opacity:.75">{escape(TOPIC)} · 시장 리서치</div>
<div style="font-size:22px;font-weight:700;margin-top:4px">{escape(NEWSLETTER_NAME)}</div>
<div style="font-size:13px;opacity:.85;margin-top:8px">수집 기간 {fmt(start)} ~ {fmt(end)} (KST) · 총 {total}건</div>{web_btn(web_url)}
</td></tr>
<tr><td style="padding:18px 26px 0">{"".join(toc)}</td></tr>
<tr><td style="padding:0 26px"><table width="100%" cellpadding="0" cellspacing="0">{render_top_html(top_news)}{render_indicators_html(indicators, base_day, energy)}{render_applyhome_html(applyhome)}{"".join(body)}</table></td></tr>
<tr><td style="padding:22px 26px;font-size:11px;color:#999;border-top:1px solid #eef1f4">
출처: Google News RSS · 순위: 같은 소식을 다룬 언론사 수 → 주요 언론사 → 관련도 · 생성 {generated.astimezone(KST):%Y-%m-%d %H:%M} KST</td></tr>
</table></td></tr></table></body></html>"""


def render_text(sections, start, end, indicators=None, base_day=None, energy=None, top_news=None, applyhome=None):
    lines = [NEWSLETTER_NAME, f"수집 기간 {fmt(start)} ~ {fmt(end)} (KST)", ""]
    lines += render_top_text(top_news)
    lines += render_indicators_text(indicators, base_day)
    lines += render_indicators_text(energy, base_day, "국제에너지 가격")
    lines += render_applyhome_text(applyhome)
    for s in sections:
        lines.append(f"■ {s['name']}")
        if s["error"]:
            lines.append(f"  수집 실패: {s['error']}")
        elif not s["articles"]:
            lines.append("  직전 24시간 내 기사가 없습니다.")
        for n, a in enumerate(s["articles"], 1):
            c = f", {a['coverage']}개 언론 보도" if a.get("coverage", 1) > 1 else ""
            lines.append(f"  {n}. {a['title']} ({a['source']}, {fmt(a['published'])}{c})")
            lines.append(f"     {a['link']}")
        lines.append("")
    return "\n".join(lines)


def _num(v, kind):
    if kind == "rate":
        s = f"{v:.3f}".rstrip("0")
        return (s + "0" if s.endswith(".") or len(s.split(".")[1]) < 2 else s) + "%"
    return f"{v:,.2f}"


def _chg(v, base, kind):
    """(화살표 포함 문자열, 색) — 한국식: 상승 빨강, 하락 파랑."""
    if base is None:
        return "-", "#999"
    d = v - base
    arrow, color = ("▲", "#d6302f") if d > 0 else (("▼", "#1a5fb4") if d < 0 else ("-", "#888"))
    if kind == "rate":
        mag = _num(abs(d), "rate")[:-1]  # 소수 2~3자리
        return (f"{arrow} {mag}%p" if round(d, 6) else "0.00%p"), color
    pct = d / base * 100 if base else 0
    return (f"{arrow} {abs(d):,.2f} ({pct:+.2f}%)" if d else "0.00 (0.00%)"), color


H2 = ('<tr><td style="padding:22px 0 4px"><div style="font-size:17px;font-weight:700;color:#0b2e59;'
      'border-left:4px solid #1a5fb4;padding-left:9px">{t} <span style="font-size:12px;font-weight:400;color:#888">{sub}</span></div></td></tr>')
TH = 'style="padding:7px 6px;font-size:12px;color:#555;font-weight:600;border-bottom:2px solid #0b2e59;text-align:{a}"'
TD = 'style="padding:7px 6px;font-size:13px;border-bottom:1px solid #eef1f4;text-align:{a};color:{c}"'
NOTE = '<div style="font-size:11px;color:#999;margin-top:6px">{}</div>'


def _ind_table(rows, base_day, first_col):
    head = (f'<tr><th {TH.format(a="left")}>{first_col}</th><th {TH.format(a="right")}>수치/종가</th>'
            f'<th {TH.format(a="right")}>전일 대비</th><th {TH.format(a="right")}>1년전 동일 날짜 대비</th></tr>')
    body = []
    for r in rows:
        name = f'<td {TD.format(a="left", c="#111")}>{escape(r["name"])}</td>'
        if r["error"]:
            body.append(f'<tr>{name}<td colspan="3" {TD.format(a="right", c="#c0392b")}>수집 실패</td></tr>')
            continue
        note = "" if r["date"] == base_day else f' <span style="font-size:11px;color:#999">({r["date"]:%m-%d})</span>'
        c1, k1 = _chg(r["value"], r["prev"], r["kind"])
        c2, k2 = _chg(r["value"], r["year"], r["kind"])
        body.append(f'<tr>{name}<td {TD.format(a="right", c="#111")}><b>{_num(r["value"], r["kind"])}</b>{note}</td>'
                    f'<td {TD.format(a="right", c=k1)}>{c1}</td><td {TD.format(a="right", c=k2)}>{c2}</td></tr>')
    return f'<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">{head}{"".join(body)}</table>'


def render_indicators_html(rows, base_day, energy=None):
    if rows is None:
        return ""
    out = (H2.format(t="주요 금융지표 현황", sub=f"({base_day:%Y-%m-%d} 기준)")
           + f'<tr><td>{_ind_table(rows, base_day, "주요 지표")}')
    if energy:
        out += (f'<div style="height:14px"></div>{_ind_table(energy, base_day, "국제에너지 가격")}')
    out += NOTE.format("기준일 이전 가장 최근 값 기준 (괄호는 값의 날짜). 국내: 한국은행 ECOS · 미국·WTI: FRED. "
                       "1년전 대비는 전년 같은 날짜(휴장 시 직전 거래일) 값과 비교. "
                       "WTI는 현물이며 FRED가 주 1회 갱신해 며칠 늦을 수 있음.")
    return out + "</td></tr>"


def render_top_html(top):
    if not top:
        return ""
    items = []
    for n, a in enumerate(top, 1):
        summ = (f'<div style="font-size:13px;color:#333;line-height:1.55;margin-top:6px;padding:8px 10px;'
                f'background:#f5f8fc;border-radius:6px">{escape(a["summary"])}</div>') if a.get("summary") else ""
        items.append(
            '<tr><td style="padding:10px 0;border-bottom:1px solid #eef1f4">'
            f'<div style="font-size:15px;font-weight:700;line-height:1.45"><span style="color:#1a5fb4;margin-right:6px">{n}</span>'
            f'<a href="{escape(a["link"])}" style="color:#111;text-decoration:none">{escape(a["title"])}</a></div>'
            f'<div style="font-size:12px;color:#888;margin-top:3px;padding-left:16px">{escape(a["keyword"])} · '
            f'{escape(a["source"])} · {fmt(a["published"])}{cov(a)}</div>{summ}</td></tr>')
    note = ("요약은 같은 소식을 다룬 여러 언론의 제목만으로 AI가 작성한 것으로, 기사 본문은 보지 않았습니다."
            if any(a.get("summary") for a in top) else "가장 많은 언론이 다룬 소식 순.")
    return (H2.format(t="오늘의 핵심 뉴스", sub="3건") +
            f'<tr><td><table width="100%" cellpadding="0" cellspacing="0">{"".join(items)}</table>{NOTE.format(note)}</td></tr>')


def render_top_text(top):
    if not top:
        return []
    out = ["■ 오늘의 핵심 뉴스"]
    for n, a in enumerate(top, 1):
        out.append(f"  {n}. {a['title']} ({a['source']}, {a.get('coverage', 1)}개 언론 보도)")
        if a.get("summary"):
            out.append(f"     {a['summary']}")
        out.append(f"     {a['link']}")
    return out + [""]


def render_applyhome_html(data):
    if data is None:
        return ""
    head = H2.format(t="청약 현황", sub="청약홈")
    if data.get("error"):
        return head + f'<tr><td style="padding:10px 0;color:#c0392b;font-size:14px">수집 실패: {escape(data["error"])}</td></tr>'
    def table(title, cols, rows, empty):
        if not rows:
            return (f'<div style="font-size:13px;font-weight:700;color:#333;margin:10px 0 4px">{title}</div>'
                    f'<div style="font-size:13px;color:#888;padding:4px 0">{empty}</div>')
        h = "".join(f'<th {TH.format(a=al)}>{c}</th>' for c, al in cols)
        b = "".join("<tr>" + "".join(f'<td {TD.format(a=al, c="#111")}>{v}</td>' for v, (_, al) in zip(r, cols)) + "</tr>"
                    for r in rows)
        return (f'<div style="font-size:13px;font-weight:700;color:#333;margin:10px 0 4px">{title}</div>'
                f'<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse"><tr>{h}</tr>{b}</table>')
    notice = [(f'<a href="{escape(x["url"])}" style="color:#111;text-decoration:none">{escape(x["name"])}</a>' if x["url"] else escape(x["name"]),
               escape(x["region"]), f'{x["units"]:,}' if x["units"] else "-", escape(x["period"])) for x in data["notices"]]
    comp = [(escape(x["name"]), escape(x["region"]), f'{x["supply"]:,}', f'{x["req"]:,}',
             f'<b style="color:{"#d6302f" if x["rate"] >= 10 else "#111"}">{x["rate"]:.2f} : 1</b>') for x in data["competition"]]
    return (head + '<tr><td>'
            + table("신규 분양공고 (모집공고일 기준일)", [("단지명", "left"), ("지역", "left"), ("공급세대", "right"), ("청약 접수", "right")],
                    notice, "기준일에 나온 APT 분양공고가 없습니다.")
            + table("청약 경쟁률 (최근 접수 마감 단지, 일반공급)", [("단지명", "left"), ("지역", "left"), ("공급", "right"), ("접수", "right"), ("평균 경쟁률", "right")],
                    comp, "최근 접수를 마친 단지가 없습니다.")
            + NOTE.format("출처: 한국부동산원 청약홈 (공공데이터포털 API). 접수 건수는 은행 전산 상황에 따라 추후 일부 바뀔 수 있음.")
            + "</td></tr>")


def render_applyhome_text(data):
    if data is None:
        return []
    if data.get("error"):
        return ["■ 청약 현황", f"  수집 실패: {data['error']}", ""]
    out = ["■ 청약 현황 (청약홈)", "  [신규 분양공고]"]
    out += [f"  - {x['name']} ({x['region']}, {x['units'] or '-'}세대, 접수 {x['period']})" for x in data["notices"]] or ["  - 없음"]
    out += ["  [청약 경쟁률]"]
    out += [f"  - {x['name']} ({x['region']}) 공급 {x['supply']} / 접수 {x['req']} = {x['rate']:.2f}:1" for x in data["competition"]] or ["  - 없음"]
    return out + [""]


def render_indicators_text(rows, base_day, title="주요 금융지표 현황"):
    if not rows:
        return []
    out = [f"■ {title} ({base_day:%Y-%m-%d} 기준)"]
    for r in rows:
        if r["error"]:
            out.append(f"  {r['name']}: 수집 실패")
            continue
        out.append(f"  {r['name']}: {_num(r['value'], r['kind'])} | 전일 대비 {_chg(r['value'], r['prev'], r['kind'])[0]}"
                   f" | 1년전 대비 {_chg(r['value'], r['year'], r['kind'])[0]}")
    return out + [""]
