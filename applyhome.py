"""청약홈 분양공고·청약 경쟁률 — 한국부동산원 공공데이터포털(odcloud) API.

필요: GitHub Secret `DATA_GO_KR_KEY` (공공데이터포털 일반 인증키, Decoding 값).
키가 없으면 None을 돌려주고 메일에서 이 섹션을 뺀다.

사용 API (모두 무료, 개발계정 자동승인)
- 한국부동산원_청약홈 분양정보 조회 서비스: /ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail
- 한국부동산원_청약홈 청약접수 경쟁률 및 특별공급 신청현황 조회 서비스: /ApplyhomeInfoCmpetRtSvc/v1/getAPTLttotPblancCmpet
응답 항목 이름은 한국부동산원 기술문서 기준이며, 첫 실행에서 다르면 오류 메시지에 실제 항목 이름이 찍힌다.
"""
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import timedelta

BASE = "https://api.odcloud.kr/api"
NOTICE = "/ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail"
CMPET = "/ApplyhomeInfoCmpetRtSvc/v1/getAPTLttotPblancCmpet"
UA = "ProMorningBrief/1.0 (+github actions)"
RECENT_DAYS = 3  # 기준일 포함 최근 며칠 안에 접수를 마친 단지의 경쟁률을 보여줌


def _get(path, cond, key):
    params = {"page": 1, "perPage": 200, "returnType": "JSON", "serviceKey": key}
    params.update({f"cond[{k}]": v for k, v in cond.items()})
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read()).get("data", [])
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{type(last).__name__}: {last}")


def _int(v):
    try:
        return int(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0


def _pick(row, *names):
    for n in names:
        if row.get(n) not in (None, ""):
            return row[n]
    return ""


def _region(row):
    r = _pick(row, "SUBSCRPT_AREA_CODE_NM")
    if r:
        return r
    addr = _pick(row, "HSSPLY_ADRES")
    return " ".join(addr.split()[:2])


def collect_applyhome(base_day):
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        return None
    try:
        day = f"{base_day:%Y-%m-%d}"
        notices_raw = _get(NOTICE, {"RCRIT_PBLANC_DE::EQ": day}, key)
        if notices_raw and "HOUSE_NM" not in notices_raw[0]:
            raise RuntimeError(f"응답 항목 이름이 예상과 다름: {sorted(notices_raw[0])[:15]}")
        notices = [{
            "name": _pick(n, "HOUSE_NM"),
            "region": _region(n),
            "units": _int(_pick(n, "TOT_SUPLY_HSHLDCO")),
            "period": f'{_pick(n, "RCEPT_BGNDE")[5:]} ~ {_pick(n, "RCEPT_ENDDE")[5:]}',
            "url": _pick(n, "PBLANC_URL"),
        } for n in notices_raw]

        since = f"{base_day - timedelta(days=RECENT_DAYS - 1):%Y-%m-%d}"
        closed = _get(NOTICE, {"RCEPT_ENDDE::GTE": since, "RCEPT_ENDDE::LTE": day}, key)
        competition = []
        for n in closed:
            rows = _get(CMPET, {"HOUSE_MANAGE_NO::EQ": _pick(n, "HOUSE_MANAGE_NO")}, key)
            if not rows:
                continue
            supply_by_type = {}
            req = 0
            for r in rows:
                t = _pick(r, "HOUSE_TY")
                supply_by_type[t] = max(supply_by_type.get(t, 0), _int(_pick(r, "SUPLY_HSHLDCO")))
                req += _int(_pick(r, "REQ_CNT"))
            supply = sum(supply_by_type.values())
            if supply:
                competition.append({"name": _pick(n, "HOUSE_NM"), "region": _region(n),
                                    "supply": supply, "req": req, "rate": req / supply})
        competition.sort(key=lambda x: -x["rate"])
        print(f"[청약홈] 공고 {len(notices)}건, 경쟁률 {len(competition)}건")
        return {"notices": notices, "competition": competition[:10], "error": None}
    except Exception as e:  # noqa: BLE001
        print(f"[청약홈] 실패: {e}")
        return {"notices": [], "competition": [], "error": str(e)[:200]}
