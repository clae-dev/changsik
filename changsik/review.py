"""제출물 점검 결과를 지적 기록에 반영하는 곳 (여기는 전부 코드, 모델 안 씀)

말할지 말지의 규칙을 모델 기분에 맡기면 실행마다 달라져서 여기서 정해버림
  - 고친 항목       → resolved 로 바꾸고 말 안 함
  - 이미 말한 항목  → 안 바뀌었으면 다시 말 안 함 (숫자로만)
  - 거절한 항목     → 그 대회 끝날 때까지 말 안 함
  - 고쳤다가 다시 빠짐 → 다시 열고 말할 후보로
메인 에이전트는 '말할 후보' 중에서 고르기만 함
"""
from . import store
from .docs import norm


def match_pattern(item: dict, patterns: list[dict]) -> str | None:
    """체크리스트 항목이 지난 대회에서 자주 빠뜨린 패턴에 걸리는지 (낱말 2개 이상 맞으면)"""
    text = norm(f'{item.get("title", "")} {item.get("quote", "")} {item.get("check", "")}')
    for p in patterns:
        # 낱말 하나만 맞는 걸로 치면 아무 항목이나 다 걸려서 2개 이상일 때만
        hit = sum(1 for k in p.get("keywords", []) if norm(k) and norm(k) in text)
        if hit >= 2 or (hit == 1 and len(p.get("keywords", [])) <= 2):
            return p["name"]
    return None

# 예상 점수 범위. 확정 점수처럼 보이면 안 돼서 일부러 넓게 잡음
RANGE = {"채움": (0.7, 1.0), "부족": (0.3, 0.7), "빠짐": (0.0, 0.3)}


def score_range(checklist: list[dict], assess: dict) -> tuple[int, int] | None:
    """예상 점수 범위 (최저, 최고). 심사 항목 배점에 판정별 비율 곱해서 더함"""
    lo = hi = 0.0
    total = 0
    for it in checklist:
        # 배점 있는 심사 항목만 점수에 들어감 (필수 · 제출물은 점수가 아니라 조건)
        if it["kind"] != "심사" or not it.get("points"):
            continue
        p = it["points"]
        total += p
        # 채점가가 판정 안 한 항목은 빠짐으로 침
        a, b = RANGE[assess.get(it["id"], {}).get("status", "빠짐")]
        lo += a * p
        hi += b * p
    if not total:
        return None  # 공고에 배점 없으면 점수 범위도 안 냄 (지어내지 않기)
    return round(lo), round(hi)


# 제출물 문서로는 확인이 안 되는 항목 종류. 이건 지적으로 안 만듦
NOT_IN_DOCS = ("마감", "가점없음", "기타")


def apply(contest: str, assess: dict, version: int, prefs: dict | None = None,
          patterns: list[dict] | None = None, only_items: set | None = None) -> dict:
    """채점 결과로 지적 기록 갱신. 돌려주는 것: 말할 후보, 해결된 것 등"""
    findings = store.load_findings(contest)
    idx = store.by_item(findings)
    cl = {i["id"]: i for i in store.load_checklist(contest)["items"]}
    resolved_now, reopened = [], []

    for item_id, a in assess.items():
        if item_id not in cl:
            continue
        if only_items is not None and item_id not in only_items:
            # 공고만 바뀐 경우(E3). 제출물은 그대로니까 바뀐 기준 말고는 판정을 안 건드림
            # 안 그러면 같은 문서를 다시 채점하면서 이미 해결된 게 도로 열리는 일이 생김 (새 폴더 재현 때 실제로 나옴)
            continue
        if cl[item_id].get("kind") in NOT_IN_DOCS:
            # 마감 시각 · 심사 방식 같은 건 제출물 파일을 봐서는 알 수 없음
            # 내 제출물로 돌려보니 "제출 시각 증거가 없다" 같은 고칠 수 없는 지적이 나와서 뺌. 마감은 E4 가 시계로 챙김
            continue
        f = idx.get(item_id)   # 이 항목에 걸려 있던 지적 (없으면 None)
        missing = a["status"] in ("빠짐", "부족")
        if missing:
            if f is None:
                # 처음 빠진 것 → 지적 새로 만듦. told_count 0 이라 말할 후보
                f = {"id": store.next_finding_id(findings), "item_id": item_id, "status": "open",
                     "first_ver": version, "told_count": 0}
                findings.append(f)
                idx[item_id] = f
            elif f["status"] == "resolved":
                # 고쳤다가 다시 빠진 경우. 이건 새로운 변화라 다시 말할 후보
                f["status"] = "open"
                f["told_count"] = 0
                reopened.append(f["id"])
            # 거절(rejected)한 건 상태 안 건드림 → 계속 조용함. 내용만 최신으로 갱신
            f.update(last_ver=version, level=a["status"], fix=a.get("fix", ""), why=a.get("why", ""),
                     past_pattern=match_pattern(cl[item_id], patterns or []))
        elif f and f["status"] == "open":
            # 채움으로 바뀜 = 고친 것. 해결로 닫고 증거 문장만 남김. 이건 말 안 함
            f.update(status="resolved", resolved_ver=version,
                     evidence={"file": a.get("file"), "quote": a.get("quote")})
            resolved_now.append(f["id"])

    store.save_findings(contest, findings)
    # 말할 후보 = 아직 열려 있고 한 번도 안 말한 것. 이 한 줄이 '반복 안 함' 규칙
    candidates = [f for f in findings if f["status"] == "open" and f["told_count"] == 0]
    # 배점 큰 항목, 필수 조건 먼저. 거기에 내 선호(focus)랑 지난 대회 패턴 더함
    focus = [norm(x) for x in (prefs or {}).get("focus", [])]
    candidates.sort(key=lambda f: priority(cl.get(f["item_id"], {}), f, focus), reverse=True)
    return {"candidates": candidates, "resolved_now": resolved_now, "reopened": reopened,
            "findings": findings, "checklist": cl}


def priority(item: dict, f: dict | None = None, focus: list[str] | None = None) -> float:
    """말할 순서 점수. 클수록 먼저. 필수 > 마감 > 제출물 > 심사(배점순)"""
    base = {"필수": 50, "심사": 0, "제출물": 30, "마감": 40}.get(item.get("kind"), 0)
    score = base + (item.get("points") or 0)
    # 개인화: 내가 신경 쓴다고 한 항목, 지난 대회에서도 빠뜨린 항목은 앞으로
    if focus and any(x and x in norm(item.get("title", "")) for x in focus):
        score += 100
    if f and f.get("past_pattern"):
        score += 40
    return score


def mark_told(contest: str, finding_ids: list[str]):
    """말한 지적에 횟수 올림. told_count 가 1 이상이면 다음부터 후보에서 빠짐"""
    findings = store.load_findings(contest)
    for f in findings:
        if f["id"] in finding_ids:
            f["told_count"] = f.get("told_count", 0) + 1
    store.save_findings(contest, findings)


def counts(findings: list[dict]) -> dict:
    """지적 상태별 개수. 열린 건 말한 것 / 아직 안 말한 것으로 나눠 셈"""
    c = {"open_told": 0, "open_untold": 0, "resolved": 0, "rejected": 0, "dropped": 0}
    for f in findings:
        if f["status"] == "open":
            # 메모 끝줄 "남은 N개 (이미 알린 것 a개)" 가 이 숫자
            c["open_told" if f["told_count"] else "open_untold"] += 1
        else:
            c[f["status"]] = c.get(f["status"], 0) + 1
    return c


def reject(contest: str, finding_id: str, reason: str) -> dict | None:
    """지적 거절 처리. 이유랑 시각 같이 남김"""
    findings = store.load_findings(contest)
    for f in findings:
        if f["id"] == finding_id:
            f.update(status="rejected", reject_reason=reason, rejected_at=store.now())
            store.save_findings(contest, findings)
            return f
    return None


def unreject(contest: str, finding_id: str) -> dict | None:
    """거절 취소"""
    findings = store.load_findings(contest)
    for f in findings:
        if f["id"] == finding_id and f["status"] == "rejected":
            # 거절 취소. 다시 말할 후보로 돌림
            f.update(status="open", told_count=0)
            f.pop("reject_reason", None)
            store.save_findings(contest, findings)
            return f
    return None
