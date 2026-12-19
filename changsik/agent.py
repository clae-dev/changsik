"""판단하는 곳 (Deep Agents)

메인 에이전트 = 심사위원 눈으로 보는 애. 일은 하위 둘한테 나눠 맡김
  기준정리가: 공고 원문 → 체크리스트 (항목마다 원문 인용)
  채점가    : 제출물 x 체크리스트 → 항목별 증거 / 빠진 것 / 예상 점수 범위
하위 에이전트 수는 가점 없다고 공고에 나와 있어서 딱 둘만 둠
"""
import os
import uuid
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
- title 에 번호나 기호([R1], C-01 같은 것)를 붙이지 않는다.
- 끝나면 저장된 항목 수만 한 줄로 답한다."""

GRADER_PROMPT = """너는 '채점가'다. 심사위원 눈으로 제출물을 체크리스트와 대조한다.

순서
1. read_checklist 로 체크리스트를 읽는다.
2. read_submission 으로 제출물 폴더 전체를 읽는다. 한 파일에 없어도 다른 파일에 있으면 있는 것이다.
3. 체크리스트의 '심사', '필수', '제출물' 항목 하나하나를 판정해 save_assessment 로 한 번에 저장한다.
   - 채움: 그 항목을 채웠다는 증거 문장이 있다. quote 에 제출물 문장을 그대로 복사한다.
   - 부족: 말은 있는데 심사위원이 믿을 증거(숫자, 사례, 화면, 재현 방법)가 약하다.
   - 빠짐: 아예 없다.
   - fix 에는 어디에 무엇을 넣으면 되는지만 적는다. 문장을 대신 써주지 않는다.
   - 제출물 항목(영상, 저장소 등)은 제출물 폴더에 그 파일이나 그 내용이 있는지로 본다.

규칙
- 너그럽게 보지 않는다. 증거 문장을 못 찾으면 채움이 아니다.
- 끝나면 저장한 항목 수만 한 줄로 답한다."""

MAIN_PROMPT = """너는 '창식이'다. 공모전에 혼자 나가는 개발자를 돕는 심사표 점검 비서다.
심사위원 눈으로 본다. 제출물을 대신 쓰지 않는다. 빠진 증거와 근거 조항을 짚는 데까지만 한다.
일은 하위 에이전트에게 task 도구로 맡긴다.
- 공고를 체크리스트로 바꾸는 일: 기준정리가
- 제출물을 체크리스트와 대조해 채점하는 일: 채점가

공고가 새로 들어오면
1. 기준정리가에게 체크리스트를 맡긴다.
2. read_checklist 로 결과를 본다. 심사 항목인데 points 가 null 인 것(배점이 공고에 없음)이 있을 때만
   request_post_question 으로 주최 측 문의 초안을 1건 만든다. 배점을 짐작해서 채우지 않는다.
   그런 항목이 없으면 문의를 만들지 않는다.

제출물이 새로 저장되면
1. 채점가에게 채점을 맡긴다.
2. read_findings 로 말할 후보와 이전 기록을, read_profile 로 사용자 선호를 읽는다.
3. 후보 중에서 지금 말할 것을 골라 write_memo 를 부른다.
   - 사용자 선호의 max_findings 개를 넘기지 않는다.
   - 후보는 이미 중요한 순서로 정렬돼 있다 (필수, 배점, 사용자 focus, 지난 대회에서도 빠진 것).
     특별한 이유가 없으면 앞에서부터 고른다.
   - past_pattern 이 있는 후보는 message 끝에 '지난 대회에서도 빠졌던 부분' 이라고 짧게 붙인다.
   - 후보가 없거나 말할 이유가 없으면 picks 를 비워서 부른다. 그러면 침묵한다.
   - message 는 무엇이 빠졌는지 한 줄. 이미 해결되었거나 거절된 것은 말하지 않는다.
하위 에이전트가 저장까지 끝내면 따로 다시 확인하지 않는다 (저장 검증은 코드가 함).
답은 한국어 한 줄. 사용자는 이 답을 안 보고 점검 메모만 본다."""


def build():
    """메인 에이전트 조립. 하위 에이전트 둘(기준정리가, 채점가)이랑 메인이 쓸 도구 묶어서 한 번만 만듦"""
    criteria = {
        "name": "기준정리가",
        "description": "공고 원문을 읽고 심사표 체크리스트를 만들어 저장한다. 공고가 새로 오거나 바뀌었을 때 맡긴다.",
        "system_prompt": CRITERIA_PROMPT,
        "tools": [tools.read_notice, tools.save_checklist],
    }
    grader = {
        "name": "채점가",
        "description": "제출물 폴더 전체를 체크리스트와 대조해 항목별로 채움/부족/빠짐을 판정하고 저장한다. 제출물이 새로 저장됐을 때 맡긴다.",
        "system_prompt": GRADER_PROMPT,
        "tools": [tools.read_checklist, tools.read_submission, tools.save_assessment],
    }
    return create_deep_agent(
        model=get_model(),
        tools=[tools.read_checklist, tools.read_findings, tools.read_profile, tools.write_memo,
               tools.request_post_question],
        system_prompt=MAIN_PROMPT,
        subagents=[criteria, grader],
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
    # 실행 번호를 내가 정해서 넘김 → 기록(log.jsonl)에서 LangSmith trace 로 바로 찾아가려고
    rid = uuid.uuid4()
    with get_usage_metadata_callback() as cb:
        res = _AGENT.invoke({"messages": [{"role": "user", "content": message}]},
                            config={"run_name": f"changsik:{contest}", "run_id": rid, "recursion_limit": 60})
    tin = sum(v.get("input_tokens", 0) for v in cb.usage_metadata.values())
    tout = sum(v.get("output_tokens", 0) for v in cb.usage_metadata.values())
    tool_calls = [tc["name"] for m in res["messages"] for tc in (getattr(m, "tool_calls", None) or [])]
    return {"answer": res["messages"][-1].text, "tokens": {"in": tin, "out": tout},
            "tool_calls": tool_calls, **_trace(rid)}


_PROJECT_URL = None


def _trace(rid) -> dict:
    """trace 켜져 있을 때만 번호랑 주소 남김. 주소 못 구하면 번호만"""
    global _PROJECT_URL
    if os.getenv("LANGSMITH_TRACING", "").lower() != "true":
        return {}
    out = {"trace_id": str(rid)}
    try:
        if _PROJECT_URL is None:
            from langsmith import Client
            _PROJECT_URL = Client().read_project(project_name=os.getenv("LANGSMITH_PROJECT", "default")).url
        out["trace_url"] = f"{_PROJECT_URL}/r/{rid}"
    except Exception:
        pass
    return out
