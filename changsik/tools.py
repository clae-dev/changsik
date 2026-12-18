"""에이전트가 쓰는 도구들

읽기 도구: 공고 원문, 제출물, 체크리스트, 지적 기록, 내 프로필
쓰기 도구: 로컬 state 저장만. 밖으로 나가는 건 승인 받아야 함 (request_post_question)

어느 대회 보고 있는지는 모델한테 맡기지 않고 여기서 들고 있음 (CURRENT)
→ 모델이 대회 이름 잘못 넣어서 엉뚱한 폴더 건드리는 일 없게
"""
import json
from typing import Literal

from langchain.tools import tool
from pydantic import BaseModel, Field

from . import paths, store
from .docs import read_text, contains
from .events import _files

CURRENT = {"contest": None}


def _c() -> str:
    return CURRENT["contest"]


def notice_text() -> str:
    parts = []
    for p in _files(_c(), paths.NOTICE_DIR):
        parts.append(f"===== 공고 파일: {p.name} =====\n{read_text(p)}")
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
    kind: Literal["심사", "필수", "제출물", "가점없음", "마감", "기타"] = Field(
        description="심사=배점 있는 심사 항목, 필수=최소 구현 범위 같은 꼭 지켜야 할 조건, 제출물=내야 하는 파일")
    title: str = Field(description="짧은 이름. 예: 판단 정확성")
    points: int | None = Field(None, description="배점. 공고에 숫자가 없으면 null. 절대 지어내지 않는다")
    quote: str = Field(description="공고 원문에서 그대로 복사한 문장. 바꿔 쓰지 않는다")
    check: str = Field(description="제출물에서 무엇이 보여야 이 항목을 채운 것인지 한 줄")


@tool
def save_checklist(items: list[ChecklistItem]) -> str:
    """체크리스트를 저장한다. quote 가 공고 원문에 없으면 그 항목은 버려지고 이유를 돌려준다."""
    src = notice_text()
    ok, bad = [], []
    for it in items:
        d = it.model_dump()
        # 공고에 없는 기준 지어내면 실패라서 코드로 한 번 더 걸러냄
        if not contains(src, d["quote"]):
            bad.append({"title": d["title"], "why": "quote 가 공고 원문에 없음"})
            continue
        if d["points"] is not None and str(d["points"]) not in d["quote"]:
            # 배점 숫자가 인용문에 없으면 지어낸 걸로 봄 → 원문 없음 처리
            d["points"] = None
            d["note"] = "배점 원문 없음"
        ok.append(d)
    # 번호는 코드가 매김. 공고 바뀌어도 같은 항목이면 같은 번호 유지
    old = {store_key(i): i["id"] for i in store.load_checklist(_c())["items"]}
    used = set(old.values())
    n = 1
    for d in ok:
        k = store_key(d)
        if k in old:
            d["id"] = old[k]
        else:
            while f"C-{n:02d}" in used:
                n += 1
            d["id"] = f"C-{n:02d}"
            used.add(d["id"])
    cl = store.save_checklist(_c(), ok)
    return json.dumps({"saved": len(ok), "version": cl["version"], "dropped": bad}, ensure_ascii=False)


def store_key(d: dict) -> str:
    return f'{d["kind"]}|{d["title"].replace(" ", "")}'
