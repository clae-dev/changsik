"""이벤트 종류별로 뭘 할지

E1 공고 도착 → 기준정리가한테 체크리스트 맡김
(E2 ~ E4 는 다음 단계에서 붙임)
"""
from . import agent, store, tools, review, memo, events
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


def on_submission(event):
    c = event.contest
    if not store.load_checklist(c)["items"]:
        return {"decision": "silent", "reason": "체크리스트가 아직 없음 (공고부터 넣어야 함)"}
    meta = events.contest_meta(c)
    meta["sub_version"] = meta.get("sub_version", 0) + 1
    events.save_contest_meta(c, meta)
    tools.SESSION.clear()
    tools.SESSION["version"] = meta["sub_version"]

    out = agent.run(c, f"제출물이 새로 저장됐다 ({event.path}, v{meta['sub_version']}). 점검해라.")
    S = tools.SESSION
    res = S.get("review")
    if res is None:
        return {"decision": "error", "reason": "채점 결과가 저장 안 됨", **out}
    rng = review.score_range(list(res["checklist"].values()), S.get("assess", {}))
    c_ = review.counts(store.load_findings(c))
    base = {"version": S["version"], "score_range": rng, "resolved_now": res["resolved_now"],
            "reopened": res["reopened"], "candidates": [f["id"] for f in res["candidates"]],
            "dropped_picks": S.get("dropped_picks", []), **out}
    tail = f"남은 {c_['open_told'] + c_['open_untold']} · 해결 {c_['resolved']} · 거절 {c_['rejected']}"
    if not S.get("picks"):
        memo.push_score(c, S["version"], rng)
        why = "새로 말할 것 없음"
        if res["resolved_now"]:
            why += f" (해결 {len(res['resolved_now'])}건은 기록만)"
        return {"decision": "silent", "reason": f"{why} · {tail}", **base}
    fmap = {f["id"]: f for f in store.load_findings(c)}
    lines = [f'{p["finding_id"]} [{res["checklist"][fmap[p["finding_id"]]["item_id"]]["title"]}] {p["message"]}'
             for p in S["picks"]]
    return {"decision": "memo", "reason": f"지적 {len(lines)}개", "memo_path": S["memo_path"],
            "said": [p["finding_id"] for p in S["picks"]], "said_lines": lines, "tail": tail, **base}


HANDLERS["E1"] = on_notice
HANDLERS["E2"] = on_submission
