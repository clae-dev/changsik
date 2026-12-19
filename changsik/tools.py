"""에이전트가 쓰는 도구들

읽기 도구: 공고 원문, 제출물, 체크리스트, 지적 기록, 내 프로필
쓰기 도구: 로컬 state 저장만. 밖으로 나가는 건 승인 받아야 함 (request_post_question)

어느 대회 보고 있는지는 모델한테 맡기지 않고 여기서 들고 있음 (CURRENT)
→ 모델이 대회 이름 잘못 넣어서 엉뚱한 폴더 건드리는 일 없게
"""
import json
import os
import re
from typing import Literal

import yaml

from langchain.tools import tool
from pydantic import BaseModel, Field

from . import paths, store, review, memo
from .docs import read_text, contains, norm
from .events import _files

CURRENT = {"contest": None}
# 한 번 돌 때 주고받는 것들 (채점 결과, 말할 후보, 메모 경로). 이벤트마다 새로 비움
SESSION: dict = {}


def _c() -> str:
    """지금 보고 있는 대회 이름"""
    return CURRENT["contest"]


# 파일 하나에서 읽는 글자 수 한도. 수백 쪽 PDF 를 통째로 넣으면 모델 한도를 넘겨서 실패함
MAX_CHARS = int(os.getenv("CHANGSIK_MAX_CHARS", "60000"))


def _safe_read(p) -> str:
    """파일 하나 읽기. 깨졌거나 잠긴 파일이어도 멈추지 않고 '못 읽음'이라고 적어서 넘김"""
    try:
        t = read_text(p)
    except Exception as ex:
        return f"(이 파일은 읽지 못함: {type(ex).__name__})"
    if len(t) > MAX_CHARS:
        SESSION.setdefault("truncated", set()).add(p.name)
        t = t[:MAX_CHARS] + f"\n(이 파일은 길어서 앞 {MAX_CHARS:,}자만 읽음. 뒤쪽 내용은 확인하지 못함)"
    return t


def notice_text() -> str:
    """공고 폴더 파일 전부 이어붙인 글. 인용 대조할 때 원문으로 씀"""
    parts = []
    for p in _files(_c(), paths.NOTICE_DIR):
        parts.append(f"===== 공고 파일: {p.name} =====\n{_safe_read(p)}")
    return "\n\n".join(parts)


# ---------------- 읽기 ----------------

@tool
def read_notice() -> str:
    """지금 대회의 공고 원문 전체를 읽는다. 체크리스트 항목의 quote 는 반드시 여기서 그대로 따온다."""
    t = notice_text()
    return t or "공고 파일 없음"


@tool
def read_checklist() -> str:
    """지금 체크리스트(심사 기준, 필수 조건, 제출물 목록 등)를 읽는다."""
    cl = store.load_checklist(_c())
    return json.dumps({"version": cl["version"], "items": cl["items"]}, ensure_ascii=False)


# ---------------- 쓰기 ----------------

class ChecklistItem(BaseModel):
    """기준정리가가 넘겨줄 체크리스트 항목 하나"""
    kind: Literal["심사", "필수", "제출물", "가점없음", "마감", "기타"] = Field(
        description="심사=배점 있는 심사 항목, 필수=최소 구현 범위 같은 꼭 지켜야 할 조건, 제출물=내야 하는 파일")
    title: str = Field(description="짧은 이름. 예: 판단 정확성")
    points: int | None = Field(None, description="배점. 공고에 숫자가 없으면 null. 절대 지어내지 않는다")
    quote: str = Field(description="공고 원문에서 그대로 복사한 문장. 바꿔 쓰지 않는다")
    check: str = Field(description="제출물에서 무엇이 보여야 이 항목을 채운 것인지 한 줄")


@tool
def save_checklist(items: list[ChecklistItem]) -> str:
    """체크리스트를 저장한다. quote 가 공고 원문에 없으면 그 항목은 버려지고 이유를 돌려준다."""
    if SESSION.get("lock_checklist"):
        # 제출물 점검 중에 체크리스트를 또 만들면 항목 번호가 흔들려서 막음
        # (공고 변경 때 메인이 기준정리가를 한 번 더 불러서 새 기준 번호가 바뀐 적 있음)
        return "지금은 제출물 점검 단계다. 체크리스트는 이미 저장돼 있으니 다시 만들지 말고 채점가에게 맡겨라."
    src = notice_text()
    ok, bad = [], []
    for it in items:
        d = it.model_dump()
        # 모델이 제목 앞에 [R3] 같은 자기 번호를 붙여서 떼어냄
        d["title"] = re.sub(r"^\s*(\[[^\]]{1,6}\]\s*)+", "", d["title"]).strip()
        # 공고에 없는 기준 지어내면 실패라서 코드로 한 번 더 걸러냄
        if not contains(src, d["quote"]):
            bad.append({"title": d["title"], "why": "quote 가 공고 원문에 없음"})
            continue
        if d["points"] is not None and not _points_in_notice(src, d["quote"], d["points"]):
            # 인용문이 있는 줄에 그 배점 숫자가 없으면 지어낸 걸로 봄 → 원문 없음 처리
            d["points"] = None
            d["note"] = "배점 원문 없음"
        ok.append(d)
    # 번호는 코드가 매김. 공고 바뀌어도 같은 항목이면 같은 번호 유지
    old = {store_key(i): i["id"] for i in store.load_checklist(_c())["items"]}
    used = set(old.values())
    taken = set()          # 옛 번호 하나를 새 항목 둘이 나눠 갖지 않게
    n = 1
    # 먼저 인용문이 글자 그대로 같은 것부터 번호를 줌. 그 다음에 '비슷한 것' 을 봄
    # 한 번에 하면 긴 인용문이 짧은 인용문 항목의 번호를 먼저 가져가서 서로 뒤바뀔 수 있음
    for d in ok:
        d.pop("id", None)
        same = old.get(store_key(d))
        if same and same not in taken:
            d["id"] = same
            taken.add(same)
    for d in ok:
        if "id" in d:
            continue
        same = _similar_id(store_key(d), old, taken)
        if same:
            d["id"] = same
            taken.add(same)
        else:
            while f"C-{n:02d}" in used:
                n += 1
            d["id"] = f"C-{n:02d}"
            used.add(d["id"])
    cl = store.save_checklist(_c(), ok)
    # 이번 체크리스트를 만든 공고 글자를 같이 저장. 공고 바뀌었을 때 '진짜 새 기준'인지 가리려고
    (paths.state_dir(_c()) / "notice_text.txt").write_text(src, encoding="utf-8")
    return json.dumps({"saved": len(ok), "version": cl["version"], "dropped": bad}, ensure_ascii=False)


def _points_in_notice(src: str, quote: str, points: int) -> bool:
    """배점 숫자가 인용문 자체나, 인용문이 들어 있는 줄(표 한 줄)에 있는지"""
    if str(points) in quote:
        return True
    q = norm(quote)
    for line in src.splitlines():
        if q and q in norm(line) and re.search(rf"(?<!\d){points}(?!\d)", line):
            return True
    # 인용문이 여러 줄에 걸친 경우: 인용문 첫 부분이 있는 줄 기준
    head = norm(quote)[:12]
    for line in src.splitlines():
        if head and head in norm(line) and re.search(rf"(?<!\d){points}(?!\d)", line):
            return True
    return False


def store_key(d: dict) -> str:
    """항목 번호 고정용 열쇠. 인용문(공백 뺀 것)이 같으면 같은 항목으로 봄 → 다시 뽑아도 번호 유지"""
    # 항목 이름은 모델이 매번 조금씩 다르게 붙여서, 원문 인용(안 바뀜)을 열쇠로 씀
    return norm(d["quote"])


def _similar_id(k: str, old: dict, taken: set) -> str | None:
    """인용문이 글자 그대로 같진 않아도 한쪽이 다른 쪽에 통째로 들어 있으면 같은 항목

    모델이 같은 줄을 어떤 때는 '1. 10쪽 설명서 - ...' 로, 어떤 때는 '10쪽 설명서 - ...' 로 잘라와서
    번호가 새로 매겨지고 지적 기록이 끊긴 적이 있음. 너무 짧은 건(10자 미만) 우연히 겹칠 수 있어 안 봄
    """
    best, best_len = None, 0
    for ok_, oid in old.items():
        if oid in taken:
            continue
        short, long_ = (k, ok_) if len(k) <= len(ok_) else (ok_, k)
        if len(short) >= 10 and short in long_ and len(short) > best_len:
            best, best_len = oid, len(short)
    return best


# ---------------- 제출물 점검 (E2) ----------------

def submission_text() -> str:
    """제출물 폴더 파일 전부 이어붙인 글. 증거 문장 대조할 때 씀"""
    parts = []
    for p in _files(_c(), paths.SUBMIT_DIR):
        parts.append(f"===== 제출물 파일: {p.name} =====\n{_safe_read(p)}")
    return "\n\n".join(parts)


@tool
def read_submission() -> str:
    """제출물 폴더의 파일 전부를 읽는다. 한 파일에 없어도 다른 파일에 있으면 있는 것이다."""
    return submission_text() or "제출물 없음"


def load_profile() -> dict:
    """내 선호(profile.yaml) + 지난 대회 패턴(patterns.yaml) 합쳐서 줌"""
    p = paths.PROFILE / "profile.yaml"
    prof = (yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None) or {}
    from .history import load_patterns
    prof["patterns"] = (prof.get("patterns") or []) + load_patterns()
    return prof


@tool
def read_profile() -> str:
    """사용자의 목표, 선호(한 번에 들을 지적 수, 신경 쓰는 항목), 지난 대회에서 자주 빠뜨린 것을 읽는다."""
    return json.dumps(load_profile(), ensure_ascii=False)


class Assessment(BaseModel):
    """채점가가 넘겨줄 판정 하나 (항목마다 채움 / 부족 / 빠짐)"""
    item_id: str = Field(description="체크리스트 항목 id. 예: C-03")
    status: Literal["채움", "부족", "빠짐"] = Field(description="채움=증거가 분명함, 부족=언급은 있는데 증거가 약함, 빠짐=없음")
    file: str | None = Field(None, description="증거가 있는 제출물 파일 이름")
    quote: str | None = Field(None, description="증거 문장. 제출물에서 그대로 복사. 채움이면 꼭 넣는다")
    why: str = Field(description="왜 그렇게 봤는지 한 줄")
    fix: str = Field("", description="부족/빠짐이면 어디에 무엇을 넣으면 되는지 한 줄. 대신 써주지 않는다")


@tool
def save_assessment(items: list[Assessment]) -> str:
    """항목별 채점 결과를 저장한다. 채움인데 증거 문장이 제출물에 없으면 부족으로 내린다."""
    sub = submission_text()
    cl_ids = {i["id"] for i in store.load_checklist(_c())["items"]}
    out, fixed = {}, []
    for a in items:
        d = a.model_dump()
        if d["item_id"] not in cl_ids:
            continue
        # "있다"고 하려면 증거가 실제로 제출물에 있어야 함. 없으면 있는 척 못 하게 내림
        if d["status"] == "채움" and not (d["quote"] and contains(sub, d["quote"])):
            d["status"] = "부족"
            d["why"] = "증거 문장이 제출물에서 확인 안 됨 - " + d["why"]
            fixed.append(d["item_id"])
        out[d["item_id"]] = d
    # 채점가가 빼먹은 항목은 '빠짐'이 아니라 그냥 안 본 걸로 둠 (괜히 지적 안 만들게)
    ver = SESSION.get("version", 1)
    prof = load_profile()
    res = review.apply(_c(), out, ver, prefs=prof.get("prefs", {}), patterns=prof.get("patterns", []),
                       only_items=SESSION.get("only_items"))
    # 채점가가 두 번에 나눠 저장해도 앞의 판정이 안 지워지게 합침 (점수 범위 계산에 전부 필요)
    SESSION.update(assess={**SESSION.get("assess", {}), **out}, review=res)
    return json.dumps({"saved": len(out), "downgraded": fixed,
                       "candidates": len(res["candidates"]), "resolved_now": res["resolved_now"]},
                      ensure_ascii=False)


@tool
def read_findings() -> str:
    """이전 지적 기록과 이번에 말할 수 있는 후보를 읽는다.
    후보는 아직 말 안 한 빠진 항목만이다. 해결된 것, 거절된 것, 이미 말한 것은 후보에 없다."""
    res = SESSION.get("review")
    if res is None and SESSION.get("version"):
        # 채점가랑 동시에 불렀을 때. 결과 나오기 전이라 후보가 비어 보이는 걸 막음
        return "아직 채점가 결과가 없다. 채점가 task 가 끝난 다음에 다시 불러라."
    findings = res["findings"] if res else store.load_findings(_c())
    cl = {i["id"]: i for i in store.load_checklist(_c())["items"]}
    cands = []
    only = SESSION.get("only_items")
    for f in (res["candidates"] if res else []):
        if only is not None and f["item_id"] not in only:
            continue
        it = cl.get(f["item_id"], {})
        cands.append({"finding_id": f["id"], "item": f'{it.get("title")} ({it.get("kind")} {it.get("points") or ""})'.strip(),
                      "quote": it.get("quote"), "level": f.get("level"), "why": f.get("why"), "fix": f.get("fix"),
                      "reopened": f["id"] in (res or {}).get("reopened", []),
                      "past_pattern": f.get("past_pattern")})
    rejected = [{"finding_id": f["id"], "item_id": f["item_id"], "reason": f.get("reject_reason")}
                for f in findings if f["status"] == "rejected"]
    return json.dumps({"candidates": cands, "counts": review.counts(findings), "rejected": rejected},
                      ensure_ascii=False)


class Pick(BaseModel):
    """메인 에이전트가 메모에 넣겠다고 고른 지적 하나"""
    finding_id: str
    message: str = Field(description="사용자에게 할 말 한 줄. 무엇이 빠졌는지만. 고친 문장을 대신 써주지 않는다")


@tool
def write_memo(picks: list[Pick]) -> str:
    """점검 메모를 쓴다. picks 가 비어 있으면 메모 없이 침묵한다.
    후보에 없는 것(이미 말한 것, 해결된 것, 거절된 것)은 코드가 빼고, 한도를 넘으면 잘린다."""
    if SESSION.get("review") is None:
        return "아직 채점가 결과가 없다. 채점가에게 먼저 맡기고, 끝난 다음 read_findings 를 본 뒤 다시 불러라."
    res = SESSION["review"]
    SESSION["memo_decided"] = True
    allowed = {f["id"] for f in res["candidates"]}
    if SESSION.get("only_items") is not None:
        # 공고 변경(E3) 때는 바뀐 기준에 걸린 것만 말함
        allowed = {f["id"] for f in res["candidates"] if f["item_id"] in SESSION["only_items"]}
    limit = int(load_profile().get("prefs", {}).get("max_findings", 3))
    good = [p.model_dump() for p in picks if p.finding_id in allowed][:limit]
    dropped = [p.finding_id for p in picks if p.finding_id not in allowed]
    SESSION["picks"] = good
    SESSION["dropped_picks"] = dropped
    if not good:
        return json.dumps({"memo": None, "dropped": dropped}, ensure_ascii=False)
    path = memo.write(_c(), SESSION, good)
    review.mark_told(_c(), [g["finding_id"] for g in good])
    SESSION["memo_path"] = path
    return json.dumps({"memo": path, "said": len(good), "dropped": dropped}, ensure_ascii=False)


# ---------------- 승인 필요한 행동 ----------------

@tool
def request_post_question(item_id: str, draft: str) -> str:
    """공고가 모호해서 판정이 갈리는 항목에 대해 주최 측 문의 글 초안을 만든다.
    바로 게시하지 않는다. 사용자가 approve 해야 outbox 에 게시용 글로 남는다.
    사용자가 전에 거부한 항목이면 다시 제안하지 않는다."""
    from . import approval
    return json.dumps(approval.propose(_c(), item_id, draft), ensure_ascii=False)
