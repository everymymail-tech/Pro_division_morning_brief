"""주요 금융지표 수집 — 한국은행 ECOS(국내), FRED(미국).

각 지표는 '기준일 이하 가장 최근 값'을 현재 값으로 쓰고,
그 직전 거래일 값과 비교해 전일 대비, 1년 전 같은 날짜(이하 가장 최근) 값과 비교해 1년 전 대비를 낸다.
"""
import csv
import io
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

ECOS_URL = "https://ecos.bok.or.kr/api"
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
UA = "ProMorningBrief/1.0 (+github actions)"  # FRED는 브라우저 흉내 UA를 막음

# (표시 이름, 출처, 조회 정보, 종류) — 종류: index(지수·환율, 변동률 표시) / rate(금리, %p 표시)
INDICATORS = [
    ("원/달러 환율", "ecos", ("731Y001", ["미국달러"]), "fx"),
    ("코스피(KOSPI)", "ecos", ("802Y001", ["KOSPI", "코스피"]), "index"),
    ("코스닥(KOSDAQ)", "ecos", ("802Y001", ["KOSDAQ", "코스닥"]), "index"),
    ("CD금리(91일물)", "ecos", ("817Y002", ["CD(91일)", "CD91"]), "rate"),
    ("한국 국고채 3년물", "ecos", ("817Y002", ["국고채(3년)"]), "rate"),
    ("한국 국고채 10년물", "ecos", ("817Y002", ["국고채(10년)"]), "rate"),
    ("미국 다우존스", "fred", "DJIA", "index"),
    ("미국 나스닥", "fred", "NASDAQCOM", "index"),
    ("미국 국채 3년물", "fred", "DGS3", "rate"),
    ("미국 국채 10년물", "fred", "DGS10", "rate"),
    # FRED의 WTI는 선물이 아닌 현물이며, 미국 EIA 자료를 주 1회 몰아 갱신해 며칠 늦을 수 있다(괄호 날짜)
    ("WTI 원유 (현물, $/배럴)", "fred", "DCOILWTICO", "usd"),
]

# 국제에너지 가격 표는 쓰지 않는다 (WTI만 위 INDICATORS로 옮김, Brent·천연가스 삭제)
ENERGY_INDICATORS = []


def _get(url):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{type(last).__name__}: {last}")


def _ecos_key():
    # 한국은행 ECOS 인증키. 없으면 공개 sample 키(요청당 10건 제한)로 동작한다.
    return os.environ.get("ECOS_API_KEY") or "sample"


_item_cache = {}


def _ecos_items(stat):
    """통계표의 일별(D) 항목 목록. sample 키는 요청당 10건이라 10건씩 넘겨 받는다."""
    if stat not in _item_cache:
        rows, start = [], 1
        while start < 2000:
            url = f"{ECOS_URL}/StatisticItemList/{_ecos_key()}/json/kr/{start}/{start + 9}/{stat}"
            page = json.loads(_get(url)).get("StatisticItemList", {}).get("row", [])
            rows += page
            if len(page) < 10:
                break
            start += 10
        _item_cache[stat] = [r for r in rows if r.get("CYCLE") == "D"]
    return _item_cache[stat]


def _ecos_item_code(stat, names):
    """항목 이름으로 코드를 찾는다(코드 체계가 바뀌어도 이름으로 찾음)."""
    rows = _ecos_items(stat)
    key = lambda x: x.replace(" ", "")  # noqa: E731
    for n in names:  # 이름이 정확히 같은 항목 우선, 없으면 포함
        for r in rows:
            if key(r["ITEM_NAME"]) == key(n):
                return r["ITEM_CODE"]
    for n in names:
        for r in rows:
            if key(n) in key(r["ITEM_NAME"]):
                return r["ITEM_CODE"]
    raise RuntimeError(f"ECOS {stat}에서 '{names[0]}' 항목을 찾지 못함")


def _ecos_series(stat, names, start, end):
    """start~end 일별 값. sample 키는 요청당 10건이라 열흘 단위로 끊어 받는다."""
    code = _ecos_item_code(stat, names)
    out = {}
    s = start
    while s <= end:
        e = min(s + timedelta(days=9), end)
        url = (f"{ECOS_URL}/StatisticSearch/{_ecos_key()}/json/kr/1/10/{stat}/D/"
               f"{s:%Y%m%d}/{e:%Y%m%d}/{code}")
        data = json.loads(_get(url))
        for r in data.get("StatisticSearch", {}).get("row", []):
            try:
                out[date(int(r["TIME"][:4]), int(r["TIME"][4:6]), int(r["TIME"][6:]))] = float(r["DATA_VALUE"])
            except (ValueError, KeyError):
                pass
        s = e + timedelta(days=1)
    return out


_fred_cache = {}


def _fred_series(sid, start, end):
    # 날짜 범위 파라미터(cosd/coed)를 붙이면 FRED 방화벽이 막는 경우가 있어 전체 시계열을 받아 거른다
    key = os.environ.get("FRED_API_KEY", "").strip()
    if key:  # 공식 API(무료 키)가 있으면 우선 사용: 방화벽 차단이 덜하다
        url = (f"https://api.stlouisfed.org/fred/series/observations?series_id={sid}&api_key={key}"
               f"&file_type=json&observation_start={start}&observation_end={end}")
        out = {}
        for o in json.loads(_get(url)).get("observations", []):
            try:
                out[date.fromisoformat(o["date"])] = float(o["value"])
            except ValueError:
                pass
        return out
    if sid not in _fred_cache:
        _fred_cache[sid] = _get(FRED_CSV.format(sid=sid)).decode("utf-8")
    out = {}
    for row in csv.reader(io.StringIO(_fred_cache[sid])):
        if len(row) < 2 or row[0] in ("DATE", "observation_date"):
            continue
        try:
            d = date.fromisoformat(row[0])
            if start <= d <= end:
                out[d] = float(row[1])
        except ValueError:  # 휴장일은 '.' 로 옴
            pass
    return out


def _latest(series, on_or_before):
    ds = [d for d in series if d <= on_or_before]
    return (max(ds), series[max(ds)]) if ds else (None, None)


def _year_ago(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 2월 29일
        return d.replace(year=d.year - 1, day=28)


def collect_indicators(base_day, items=None):
    """base_day(date) 기준 지표 목록. 지표마다 실패해도 나머지는 계속한다."""
    ya = _year_ago(base_day)
    rows = []
    for name, src, ref, kind in (items or INDICATORS):
        row = {"name": name, "kind": kind, "error": None}
        try:
            if src == "ecos":
                stat, names = ref
                series = _ecos_series(stat, names, base_day - timedelta(days=13), base_day)
                series.update(_ecos_series(stat, names, ya - timedelta(days=9), ya))
            else:
                series = _fred_series(ref, ya - timedelta(days=10), base_day)
            d, v = _latest(series, base_day)
            if v is None:
                raise RuntimeError("기준일 이전 값 없음")
            pd_, pv = _latest(series, d - timedelta(days=1))
            yd, yv = _latest(series, ya)
            row.update(date=d, value=v, prev_date=pd_, prev=pv, year_date=yd, year=yv)
        except Exception as e:  # noqa: BLE001
            row["error"] = str(e)[:120]
        print(f"[지표] {name}: {row.get('value', '실패: ' + str(row['error']))}")
        rows.append(row)
    return rows
