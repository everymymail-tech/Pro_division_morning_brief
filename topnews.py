"""오늘의 핵심 뉴스 3건 — 가장 많은 언론이 다룬 소식 3개, 키가 있으면 AI 요약.

선정: 모든 키워드 섹션의 대표 기사 중 '같은 소식을 다룬 언론사 수'가 많은 순 (동점은 주요 언론사 우선).
요약: GitHub Secret `ANTHROPIC_API_KEY`가 있으면 Claude API로 2문장 요약을 만든다.
      기사 본문은 구글뉴스 링크 너머에 있어 가져오지 않고, 같은 소식을 다룬 여러 언론의 제목만 근거로 쓴다.
      키가 없거나 호출이 실패하면 요약 없이 제목만 싣는다.
"""
import json
import os
import urllib.request

MODEL = "claude-haiku-5-5"
API = "https://api.anthropic.com/v1/messages"

PROMPT = """아래는 같은 소식을 다룬 한국 언론 기사 제목들이다. 이 제목들에 나온 사실만으로 이 소식을 한국어 2문장(합쳐서 120자 안팎)으로 요약하라.
- 제목에 없는 숫자·이름·평가를 지어내지 말 것
- 서로 다른 제목에 다른 숫자가 있으면 가장 많이 나온 것을 쓰거나 숫자를 빼라
- 요약 문장만 출력하라 (머리말·따옴표·목록 없이)

{titles}"""


def pick_top(sections, major_sources, n=3):
    reps = [a for s in sections for a in s["articles"]]
    reps.sort(key=lambda a: (-a.get("coverage", 1), a["source"] not in major_sources))
    return [dict(a) for a in reps[:n]]


def _summarize(titles, key):
    body = json.dumps({
        "model": MODEL,
        "max_tokens": 300,
        "messages": [{"role": "user", "content": PROMPT.format(
            titles="\n".join(f"- {t} ({s})" for t, s in titles))}],
    }).encode()
    req = urllib.request.Request(API, data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read())
    return "".join(c.get("text", "") for c in out.get("content", [])).strip()


def build_top(sections, major_sources):
    top = pick_top(sections, major_sources)
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        for a in top:
            try:
                a["summary"] = _summarize(a.get("titles") or [(a["title"], a["source"])], key)
            except Exception as e:  # noqa: BLE001
                print(f"[핵심 뉴스] 요약 실패: {e}")
    print(f"[핵심 뉴스] {len(top)}건 (요약 {'사용' if key else '없음: ANTHROPIC_API_KEY 미설정'})")
    return top
