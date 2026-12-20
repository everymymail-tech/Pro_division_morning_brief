"""같은 소식 묶기와 '많이 본 뉴스' 대용 순위 매기기.

구글뉴스는 조회수를 주지 않으므로 두 가지로 대신한다.
1. 확산도: 같은 소식을 다룬 언론사 수 (많은 언론이 다룬 소식 = 많이 읽히는 소식)
2. 주요 언론사: 대표 기사는 독자가 많은 주요 언론사 기사를 우선
"""
import math
import re

_BRACKETS = re.compile(r"\[[^\]]*\]|\([^)]*\)|【[^】]*】|<[^>]*>")
_NON_WORD = re.compile(r"[^0-9A-Za-z가-힣]+")


def norm_title(title):
    t = _BRACKETS.sub(" ", title)
    return _NON_WORD.sub("", t).lower()


def bigrams(s):
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}


class Weights:
    """그날 수집한 전체 제목에서 글자쌍이 얼마나 흔한지 세어 가중치를 매긴다.
    '재건축'처럼 모든 제목에 나오는 글자쌍은 가중치가 낮고,
    '속초', '중앙동'처럼 특정 소식에만 나오는 글자쌍은 가중치가 높다."""

    def __init__(self, titles):
        self.n = len(titles)
        self.df = {}
        for t in titles:
            for g in bigrams(norm_title(t)):
                self.df[g] = self.df.get(g, 0) + 1

    def w(self, g):
        return math.log((self.n + 1) / (self.df.get(g, 0) + 1)) + 0.1


_W = None


def set_weights(titles):
    global _W
    _W = Weights(titles)


def similar(a, b, threshold):
    """가중 글자쌍 겹침 비율(짧은 제목 기준)이 threshold 이상이면 같은 소식."""
    if not a or not b:
        return False
    w = _W.w if _W else (lambda g: 1.0)
    inter = sum(w(g) for g in a & b)
    return inter / min(sum(w(g) for g in a), sum(w(g) for g in b)) >= threshold


def cluster(articles, threshold):
    """articles(관련도순)를 같은 소식끼리 묶는다. 각 묶음은 관련도순 목록.
    묶음의 첫 기사(가장 관련도 높은 기사)와 비슷할 때만 넣는다. 아무 기사와나 비교하면
    '[리포트 브리핑] …' 같은 정형 제목이 줄줄이 이어 붙어 엉뚱한 기사까지 한 묶음이 된다."""
    groups = []  # [(첫 기사 글자쌍, [기사...])]
    for a in articles:
        bg = bigrams(norm_title(a["title"]))
        a["_bg"] = bg
        for seed, members in groups:
            if similar(bg, seed, threshold):
                members.append(a)
                break
        else:
            groups.append((bg, [a]))
    return [members for _, members in groups]


NO_TIER = 99


def _tier(m, major_sources):
    return major_sources.get(m["source"], NO_TIER)


def rank_clusters(groups, major_sources):
    """① 주요 언론사가 다룬 소식 우선 → ② 그 소식을 다룬 언론사 수 많은 순
    → ③ (동점이면) 주요 언론사 등급(경제지 > 종합일간지 > 부동산 전문지 > 통신사 > 방송) → ④ 구글 관련도."""
    def key(members):
        outlets = {m["source"] for m in members}
        best_tier = min(_tier(m, major_sources) for m in members)
        best_rank = min(m["rank"] for m in members)
        return (best_tier == NO_TIER, -len(outlets), best_tier, best_rank)

    return sorted(groups, key=key)


def pick_representative(members, major_sources):
    """묶음 안에서 등급이 가장 높은 주요 언론사 기사(같은 등급이면 관련도 최상위), 없으면 관련도 최상위."""
    return min(members, key=lambda m: (_tier(m, major_sources), m["rank"]))
