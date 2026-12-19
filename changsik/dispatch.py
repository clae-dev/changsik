"""이벤트 받아서 처리하고 실행 기록 남기는 곳

지금은 1단계라 판단(에이전트)은 안 붙어 있음. 이벤트가 제대로 들어오는지,
사전 차단이 제대로 먹는지까지만 확인하는 용도
다음 단계에서 HANDLERS 에 E1(체크리스트), E2(점검 메모) 붙일 예정
"""
from . import runlog
from .events import Event

# kind -> 처리 함수. 함수는 dict 돌려줌 {decision, reason, ...}
HANDLERS: dict = {}


def handle(event: Event) -> dict:
    """이벤트 종류에 맞는 처리기 불러주고 결과를 실행 기록에 한 줄 남김"""
    fn = HANDLERS.get(event.kind)
    if fn is None:
        out = {"decision": "pending", "reason": "아직 판단 단계 안 붙음"}
    else:
        out = fn(event)
    rec = runlog.write({"contest": event.contest, "event": event.to_dict(), "prefilter": "pass", **out})
    return rec


def log_blocked(contest: str, rel_paths: list[str]):
    """사전 차단된 것도 기록은 남김. 침묵도 판단이니까"""
    for rel in rel_paths:
        runlog.write({"contest": contest, "event": {"kind": "-", "path": rel},
                      "prefilter": "blocked", "decision": "silent",
                      "reason": "이미 본 내용이랑 똑같음 (해시 같음) - 모델 안 부름"})
