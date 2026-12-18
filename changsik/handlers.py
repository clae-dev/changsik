"""이벤트 종류별로 뭘 할지

E1 공고 도착 → 기준정리가한테 체크리스트 맡김
(E2 ~ E4 는 다음 단계에서 붙임)
"""
from . import agent, store
from .dispatch import HANDLERS


def on_notice(event):
    before = store.load_checklist(event.contest)["version"]
    out = agent.run(event.contest, "공고가 새로 들어왔다. 기준정리가에게 체크리스트를 만들라고 맡겨라.")
    cl = store.load_checklist(event.contest)
    if cl["version"] == before:
        return {"decision": "error", "reason": "체크리스트가 저장 안 됨", **out}
    kinds = {}
    for it in cl["items"]:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    summary = " · ".join(f"{k} {v}" for k, v in kinds.items())
    return {"decision": "checklist", "reason": f"체크리스트 v{cl['version']} {len(cl['items'])}개 ({summary})", **out}


HANDLERS["E1"] = on_notice
