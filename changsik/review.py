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
        hit = sum(1 for k in p.get("keywords", []) if norm(k) and norm(k) in text)
        if hit >= 2 or (hit == 1 and len(p.get("keywords", [])) <= 2):
            return p["name"]
    return None

# 예상 점수 범위. 확정 점수처럼 보이면 안 돼서 일부러 넓게 잡음
RANGE = {"채움": (0.7, 1.0), "부족": (0.3, 0.7), "빠짐": (0.0, 0.3)}


def score_range(checklist: list[dict], assess: dict) -> tuple[int, int] | None:
    lo = hi = 0.0
    total = 0
    for it in checklist:
        if it["kind"] != "심사" or not it.get("points"):
            continue
        p = it["points"]
        total += p
        a, b = RANGE[assess.get(it["id"], {}).get("status", "빠짐")]
        lo += a * p
        hi += b * p
    if not total:
        return None  # 공고에 배점 없으면 점수 범위도 안 냄 (지어내지 않기)
    return round(lo), round(hi)


def apply(contest: str, assess: dict, version: int, prefs: dict | None = None,
          patterns: list[dict] | None = None) -> dict:
    """채점 결과로 지적 기록 갱신. 돌려주는 것: 말할 후보, 해결된 것 등"""
    findings = store.load_findings(contest)
    idx = store.by_item(findings)
    cl = {i["id"]: i for i in store.load_checklist(contest)["items"]}
    resolved_now, reopened = [], []

    for item_id, a in assess.items():
        if item_id not in cl:
            continue
        f = idx.get(item_id)
        missing = a["status"] in ("빠짐", "부족")
        if missing:
            if f is None:
                f = {"id": store.next_finding_id(findings), "item_id": item_id, "status": "open",
                     "first_ver": version, "told_count": 0}
                findings.append(f)
                idx[item_id] = f
            elif f["status"] == "resolved":
                # 고쳤다가 다시 빠진 경우. 이건 새로운 변화라 다시 말할 후보
                f["status"] = "open"
                f["told_count"] = 0
                reopened.append(f["id"])
            f.update(last_ver=version, level=a["status"], fix=a.get("fix", ""), why=a.get("why", ""),
                     past_pattern=match_pattern(cl[item_id], patterns or []))
        elif f and f["status"] == "open":
            f.update(status="resolved", resolved_ver=version,
                     evidence={"file": a.get("file"), "quote": a.get("quote")})
            resolved_now.append(f["id"])

    store.save_findings(contest, findings)
    candidates = [f for f in findings if f["status"] == "open" and f["told_count"] == 0]
    # 배점 큰 항목, 필수 조건 먼저
    focus = [norm(x) for x in (prefs or {}).get("focus", [])]
    candidates.sort(key=lambda f: priority(cl.get(f["item_id"], {}), f, focus), reverse=True)
    return {"candidates": candidates, "resolved_now": resolved_now, "reopened": reopened,
            "findings": findings, "checklist": cl}


def priority(item: dict, f: dict | None = None, focus: list[str] | None = None) -> float:
    base = {"필수": 50, "심사": 0, "제출물": 30, "마감": 40}.get(item.get("kind"), 0)
    score = base + (item.get("points") or 0)
    # 개인화: 내가 신경 쓴다고 한 항목, 지난 대회에서도 빠뜨린 항목은 앞으로
    if focus and any(x and x in norm(item.get("title", "")) for x in focus):
        score += 100
    if f and f.get("past_pattern"):
        score += 40
    return score


def mark_told(contest: str, finding_ids: list[str]):
    findings = store.load_findings(contest)
    for f in findings:
        if f["id"] in finding_ids:
            f["told_count"] = f.get("told_count", 0) + 1
    store.save_findings(contest, findings)


def counts(findings: list[dict]) -> dict:
    c = {"open_told": 0, "open_untold": 0, "resolved": 0, "rejected": 0, "dropped": 0}
    for f in findings:
        if f["status"] == "open":
            c["open_told" if f["told_count"] else "open_untold"] += 1
        else:
            c[f["status"]] = c.get(f["status"], 0) + 1
    return c


def reject(contest: str, finding_id: str, reason: str) -> dict | None:
    findings = store.load_findings(contest)
    for f in findings:
        if f["id"] == finding_id:
            f.update(status="rejected", reject_reason=reason, rejected_at=store.now())
            store.save_findings(contest, findings)
            return f
    return None


def unreject(contest: str, finding_id: str) -> dict | None:
    findings = store.load_findings(contest)
    for f in findings:
        if f["id"] == finding_id and f["status"] == "rejected":
            # 거절 취소. 다시 말할 후보로 돌림
            f.update(status="open", told_count=0)
            f.pop("reject_reason", None)
            store.save_findings(contest, findings)
            return f
    return None
