"""카카오톡 '나에게 보내기' — 매일 브리프 요약 카드 + '브리프 보기' 버튼(그날 웹페이지 링크).

필요한 GitHub Secrets
- KAKAO_REST_KEY        카카오디벨로퍼스 앱의 REST API 키
- KAKAO_REFRESH_TOKEN   한 번 로그인해서 받은 리프레시 토큰 ('카카오 연결' 워크플로가 자동 저장)
- KAKAO_CLIENT_SECRET   (선택) 앱에서 Client Secret을 켰을 때만

리프레시 토큰은 2달짜리이고 만료 1달 전부터 새 토큰으로 바뀐다. 바뀐 토큰은 out/kakao_refresh_token 파일에 쓰고,
워크플로가 GH_PAT로 KAKAO_REFRESH_TOKEN Secret을 덮어쓴다(토큰 값은 로그에 찍지 않는다).

사용법
  python kakao.py exchange <인가코드>   # 첫 연결: 인가 코드 → 리프레시 토큰 (파일로 저장)
  python kakao.py test                  # 연결 확인용 메시지 발송
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import time
import urllib.request
from pathlib import Path

AUTH = "https://kauth.kakao.com/oauth/token"
MEMO = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
TOKEN_FILE = Path("out/kakao_refresh_token")
MAX_TEXT = 200  # 텍스트 템플릿 최대 글자 수


def _post(url, data, headers=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
                                          **(headers or {})})
    for i in range(4):  # 해외(GitHub) 서버에서 카카오 접속이 가끔 멈춤 → 재시도
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if i == 3:
                raise RuntimeError(f"카카오 서버 접속 실패(4회 시도): {e}") from None
            print(f"[카톡] 접속 지연, {10 * (i + 1)}초 후 재시도 ({e})", flush=True)
            time.sleep(10 * (i + 1))


def _client():
    d = {"client_id": os.environ["KAKAO_REST_KEY"].strip()}
    if os.environ.get("KAKAO_CLIENT_SECRET", "").strip():
        d["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"].strip()
    return d


def _save_refresh(token):
    TOKEN_FILE.parent.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(token, encoding="utf-8")


def exchange(code, redirect_uri):
    """첫 연결: 인가 코드로 토큰을 받아 리프레시 토큰을 파일에 저장."""
    c = _client()
    k = c["client_id"]
    # 점검용: 키 앞 4자리·뒤 4자리·길이만 표시 (전체 값은 찍지 않음)
    print(f"[카톡] REST 키 {k[:4]}…{k[-4:]} ({len(k)}자), 시크릿 {'보냄' if 'client_secret' in c else '안 보냄'}, "
          f"redirect_uri {redirect_uri}", flush=True)
    out = _post(AUTH, {"grant_type": "authorization_code", "redirect_uri": redirect_uri, "code": code, **_client()})
    _save_refresh(out["refresh_token"])
    return out["access_token"]


def access_token():
    """리프레시 토큰으로 액세스 토큰 발급. 리프레시 토큰이 새로 나오면 파일에 저장."""
    out = _post(AUTH, {"grant_type": "refresh_token",
                       "refresh_token": os.environ["KAKAO_REFRESH_TOKEN"].strip(), **_client()})
    if out.get("refresh_token"):
        _save_refresh(out["refresh_token"])
        print("[카톡] 리프레시 토큰 갱신됨 (Secret 저장 예정)")
    return out["access_token"]


def send_memo(token, text, url):
    link = {"web_url": url, "mobile_web_url": url} if url else {}
    template = {"object_type": "text", "text": text[:MAX_TEXT], "link": link,
                "button_title": "브리프 보기"}
    out = _post(MEMO, {"template_object": json.dumps(template, ensure_ascii=False)},
                {"Authorization": f"Bearer {token}"})
    if out.get("result_code") != 0:
        raise RuntimeError(f"발송 실패 응답: {out}")


def build_text(subject, sections, indicators):
    """200자 안의 요약: 제목 / 코스피·환율 / 기사 수와 많은 키워드."""
    lines = [subject]
    pick = {r["name"]: r for r in (indicators or []) if not r.get("error")}
    parts = []
    for name, short in (("코스피(KOSPI)", "코스피"), ("원/달러 환율", "원/달러")):
        r = pick.get(name)
        if r:
            chg = ""
            if r.get("prev"):
                pct = (r["value"] - r["prev"]) / r["prev"] * 100
                chg = f" {'▲' if pct > 0 else '▼' if pct < 0 else '-'}{abs(pct):.2f}%"
            parts.append(f"{short} {r['value']:,.2f}{chg}")
    if parts:
        lines.append(" · ".join(parts))
    total = sum(len(s["articles"]) for s in sections)
    lines.append(f"오늘 기사 {total}건")
    # 앞 키워드부터 1위 기사 제목을 들어가는 만큼만 (제목은 34자로 자름)
    for s in sections:
        if not s["articles"]:
            continue
        t = s["articles"][0]["title"]
        line = f"• [{s['name']}] {t if len(t) <= 34 else t[:33] + '…'}"
        if len("\n".join(lines + [line])) > MAX_TEXT:
            break
        lines.append(line)
    return "\n".join(lines)[:MAX_TEXT]


def notify(subject, sections, indicators, url):
    """브리프 발송 후 호출. 설정이 없으면 건너뛰고, 실패해도 메일 발송에는 영향 없음."""
    if not (os.environ.get("KAKAO_REST_KEY", "").strip() and os.environ.get("KAKAO_REFRESH_TOKEN", "").strip()):
        print("[카톡] 설정 없음 — 건너뜀")
        return
    try:
        send_memo(access_token(), build_text(subject, sections, indicators), url)
        print("[카톡] 나에게 보내기 완료")
    except Exception as e:  # noqa: BLE001
        print(f"[카톡] 실패: {e}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "exchange":
        tok = exchange(sys.argv[2].strip(), os.environ["KAKAO_REDIRECT_URI"].strip())
        send_memo(tok, "[프로본부 모닝 브리프] 카카오톡 연결이 완료됐어요. 내일 아침부터 브리프가 여기로 와요.",
                  os.environ.get("SITE_URL", "").strip() or None)
        print("[카톡] 연결 완료, 확인 메시지 발송")
    elif cmd == "test":
        send_memo(access_token(), "[프로본부 모닝 브리프] 카카오톡 발송 테스트", os.environ.get("SITE_URL", "").strip() or None)
        print("[카톡] 테스트 발송 완료")
    else:
        print(__doc__)
