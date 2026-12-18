"""판단하는 곳 (Deep Agents)

메인 에이전트 = 심사위원 눈으로 보는 애. 일은 하위 둘한테 나눠 맡김
  기준정리가: 공고 원문 → 체크리스트 (항목마다 원문 인용)
  채점가    : 제출물 x 체크리스트 → 항목별 증거 / 빠진 것 / 예상 점수 범위
하위 에이전트 수는 가점 없다고 공고에 나와 있어서 딱 둘만 둠
"""
from deepagents import create_deep_agent
from langchain_core.callbacks import get_usage_metadata_callback

from . import tools
from .model import get_model

CRITERIA_PROMPT = """너는 '기준정리가'다. 공모전 공고를 심사표 체크리스트로 바꾼다.

순서
1. read_notice 로 공고 원문을 읽는다.
2. 아래를 빠짐없이 항목으로 뽑는다.
   - 심사: 배점 있는 심사 항목 하나하나
   - 필수: 꼭 지켜야 하는 조건 (최소 구현 범위 같은 것) 하나하나
   - 제출물: 내야 하는 것 하나하나
   - 가점없음: 점수 안 주는 것이라고 적힌 것
   - 마감: 제출 마감
3. save_checklist 로 저장한다. dropped 가 있으면 원문을 다시 보고 quote 를 고쳐 한 번 더 저장한다.

규칙
- quote 는 공고 원문을 한 글자도 바꾸지 말고 복사한다. 요약하거나 다듬지 않는다.
- 배점은 공고에 숫자가 있을 때만 적는다. 없으면 null.
- 공고에 없는 기준은 절대 만들지 않는다.
- 끝나면 저장된 항목 수만 한 줄로 답한다."""

MAIN_PROMPT = """너는 '창식이'다. 공모전에 혼자 나가는 개발자를 돕는 심사표 점검 비서다.
심사위원 눈으로 본다. 제출물을 대신 쓰지 않는다. 빠진 증거와 근거 조항을 짚는 데까지만 한다.
일은 하위 에이전트에게 task 도구로 맡긴다.
- 공고를 체크리스트로 바꾸는 일: 기준정리가
하위 에이전트가 저장까지 끝내면 따로 다시 확인하지 않는다 (저장 검증은 코드가 함).
답은 한국어 한 줄. 사용자는 이 답을 안 보고 점검 메모만 본다."""


def build():
    criteria = {
        "name": "기준정리가",
        "description": "공고 원문을 읽고 심사표 체크리스트를 만들어 저장한다. 공고가 새로 오거나 바뀌었을 때 맡긴다.",
        "system_prompt": CRITERIA_PROMPT,
        "tools": [tools.read_notice, tools.save_checklist],
    }
    return create_deep_agent(
        model=get_model(),
        tools=[tools.read_checklist],
        system_prompt=MAIN_PROMPT,
        subagents=[criteria],
        name="changsik",
    )


_AGENT = None


def run(contest: str, message: str) -> dict:
    """에이전트 한 번 돌리고 마지막 답 + 쓴 토큰 돌려줌"""
    global _AGENT
    if _AGENT is None:
        _AGENT = build()
    tools.CURRENT["contest"] = contest
    # 하위 에이전트가 쓴 토큰까지 다 세려고 콜백으로 받음
    with get_usage_metadata_callback() as cb:
        res = _AGENT.invoke({"messages": [{"role": "user", "content": message}]},
                            config={"run_name": f"changsik:{contest}", "recursion_limit": 60})
    tin = sum(v.get("input_tokens", 0) for v in cb.usage_metadata.values())
    tout = sum(v.get("output_tokens", 0) for v in cb.usage_metadata.values())
    tool_calls = [tc["name"] for m in res["messages"] for tc in (getattr(m, "tool_calls", None) or [])]
    return {"answer": res["messages"][-1].text, "tokens": {"in": tin, "out": tout},
            "tool_calls": tool_calls}
