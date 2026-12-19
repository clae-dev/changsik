"""이벤트 종류별로 뭘 할지

E1 공고 도착       → 기준정리가한테 체크리스트 맡김
E2 제출물 새 버전  → 채점가한테 맡기고, 아직 안 말한 빠진 것만 메모로
E3 공고 변경       → 체크리스트 다시 만들고 '진짜 새 기준'만 제출물에 대봄
E4 마감 24시간 전  → 남은 필수 항목 한 번만 다시 (모델 안 씀)

돌려주는 dict 가 그대로 실행 기록(runs/log.jsonl) 한 줄이 됨. decision 이 최종 결정
"""
from . import agent, store, tools, review, memo, events, approval, paths
from .events import _files
from .docs import contains
from .dispatch import HANDLERS


def on_notice(event):
    """E1 공고 도착 → 기준정리가한테 체크리스트 맡김. 체크리스트 버전이 안 올랐으면 저장 실패로 봄"""
    # SESSION 은 이번 실행 동안만 쓰는 메모장. 전 실행 찌꺼기 안 남게 비우고 시작
    tools.SESSION.clear()
    before = store.load_checklist(event.contest)["version"]
    out = agent.run(event.contest, "공고가 새로 들어왔다. 기준정리가에게 체크리스트를 만들라고 맡겨라.")
    cl = store.load_checklist(event.contest)
    if cl["version"] == before:
        return {"decision": "error", "reason": "체크리스트가 저장 안 됨", **out}
    # 화면에 "심사 5 · 필수 6" 처럼 종류별 개수 보여주려고
    kinds = {}
    for it in cl["items"]:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    summary = " · ".join(f"{k} {v}" for k, v in kinds.items())
    fb = _ensure_question(event.contest, cl)
    q = approval.list_pending(event.contest)
    if fb:
        out = {**out, "fallback_question": fb}
    if q:
        summary += f" · 문의 초안 {len(q)}건 승인 대기"
    return {"decision": "checklist", "pending": [x["id"] for x in q], "reason": f"체크리스트 v{cl['version']} {len(cl['items'])}개 ({summary})", **out}


def _ensure_question(contest, cl):
    """배점 없는 심사 항목이 있는데 에이전트가 문의 초안을 안 올렸으면 코드가 대신 올림

    문의 제안을 에이전트한테만 맡겼더니 시험 4번 중 1번은 빼먹음. 꼭 해야 하는 일이라 코드로 받침
    거부했던 항목 · 이미 대기 중인 항목은 approval.propose 가 알아서 막음
    """
    no_pts = [i for i in cl["items"] if i["kind"] == "심사" and i.get("points") is None]
    if not no_pts or approval.list_pending(contest):
        return None
    it = no_pts[0]
    draft = (f"심사 기준 '{it['title']}'의 배점이 공고에 나와 있지 않습니다. "
             f"항목별 배점(또는 비중)을 알려 주실 수 있을까요?")
    res = approval.propose(contest, it["id"], draft)
    return res.get("id") if res.get("ok") else None


def on_submission(event, only_items=None, note=""):
    """E2 제출물 새 버전 → 채점가한테 맡기고, 말할 게 있으면 메모 / 없으면 침묵

    only_items 가 있으면 공고 변경(E3) 때문에 다시 보는 것. 그 항목만 말할 수 있음"""
    c = event.contest
    if not store.load_checklist(c)["items"]:
        return {"decision": "silent", "reason": "체크리스트가 아직 없음 (공고부터 넣어야 함)"}
    meta = events.contest_meta(c)
    if only_items is None or not meta.get("sub_version"):
        # 공고 변경 때문에 다시 보는 거면 제출물 버전은 안 올림
        meta["sub_version"] = meta.get("sub_version", 0) + 1
    events.save_contest_meta(c, meta)
    tools.SESSION.clear()
    tools.SESSION["version"] = meta["sub_version"]
    tools.SESSION["only_items"] = only_items
    # 점검하는 동안에는 체크리스트 못 고치게 잠금 (번호 흔들리면 '바뀐 기준만 말함'이 깨짐)
    tools.SESSION["lock_checklist"] = True

    # only_items 는 도구 쪽(read_findings, write_memo)에서 후보 거를 때 봄
    msg = note or f"제출물이 새로 저장됐다 ({event.path}, v{meta['sub_version']}). 점검해라."
    bumped = only_items is None

    def undo_version():
        # 실패하면 올려둔 제출물 버전 도로 내림 (다시 시도할 때 v2 를 건너뛰고 v3 가 되면 안 되니까)
        if bumped:
            m = events.contest_meta(c)
            m["sub_version"] = max(0, m.get("sub_version", 1) - 1)
            events.save_contest_meta(c, m)

    try:
        out = agent.run(c, msg)
    except Exception:
        undo_version()
        raise
    # 채점가가 save_assessment 를 부르면 review.apply 결과가 SESSION["review"] 에 들어와 있음
    S = tools.SESSION
    res = S.get("review")
    if res is None:
        undo_version()
        return {"decision": "error", "reason": "채점 결과가 저장 안 됨", **out}
    rng = review.score_range(list(res["checklist"].values()), S.get("assess", {}))
    c_ = review.counts(store.load_findings(c))
    base = {"version": S["version"], "score_range": rng, "resolved_now": res["resolved_now"],
            "reopened": res["reopened"], "candidates": [f["id"] for f in res["candidates"]],
            "dropped_picks": S.get("dropped_picks", []),
            # 항목별 판정도 기록에 남김. 사람이 단 정답이랑 나중에 비교하려고 (tests/판정시험.py)
            "assess": {k: v.get("status") for k, v in sorted(S.get("assess", {}).items())}, **out}
    if S.get("truncated"):
        # 너무 길어서 앞부분만 읽은 파일이 있으면 기록에 남김 (뒤쪽 증거를 못 봤을 수 있음)
        base["truncated"] = sorted(S["truncated"])
    if not S.get("memo_decided") and res["candidates"]:
        # 에이전트가 메모 결정을 안 하고 끝난 경우. 말할 후보가 있는데 그냥 넘어가면 안 돼서 코드가 대신 고름
        from .tools import load_profile
        lim = int(load_profile().get("prefs", {}).get("max_findings", 3))
        only = S.get("only_items")
        cands = [f for f in res["candidates"] if only is None or f["item_id"] in only][:lim]
        if cands:
            picks = [{"finding_id": f["id"], "message": f.get("why") or "증거가 없음"} for f in cands]
            S["picks"] = picks
            S["memo_path"] = memo.write(c, S, picks)
            review.mark_told(c, [p["finding_id"] for p in picks])
            base["fallback"] = True
    tail = f"남은 {c_['open_told'] + c_['open_untold']} · 해결 {c_['resolved']} · 거절 {c_['rejected']}"
    if not S.get("picks"):
        # 침묵해도 점수 범위는 이력에 남김 (다음 메모에 '이전 v2: ...' 로 나옴)
        memo.push_score(c, S["version"], rng)
        why = "새로 말할 것 없음"
        if res["resolved_now"]:
            why += f" (해결 {len(res['resolved_now'])}건은 기록만)"
        return {"decision": "silent", "reason": f"{why} · {tail}", **base}
    # 터미널 · 기록에 "F-0009 [항목 이름] 한 말" 꼴로 남김
    fmap = {f["id"]: f for f in store.load_findings(c)}
    lines = [f'{p["finding_id"]} [{res["checklist"][fmap[p["finding_id"]]["item_id"]]["title"]}] {p["message"]}'
             for p in S["picks"]]
    return {"decision": "memo", "reason": f"지적 {len(lines)}개", "memo_path": S["memo_path"],
            "said": [p["finding_id"] for p in S["picks"]], "said_lines": lines, "tail": tail, **base}


def on_notice_change(event):
    """공고가 바뀜 → 체크리스트 다시 만들고 차이만 봄. 내 제출물에 걸리는 게 있을 때만 말함"""
    c = event.contest
    # 다시 만들기 전에 옛 체크리스트랑 옛 공고 본문을 잡아둠 (비교용)
    old = {i["id"]: i for i in store.load_checklist(c)["items"]}
    tp = paths.state_dir(c) / "notice_text.txt"
    old_text = tp.read_text(encoding="utf-8") if tp.exists() else ""
    tools.SESSION.clear()
    out = agent.run(c, "공고 사본이 새로 들어왔다(공고 변경). 기준정리가에게 체크리스트를 다시 만들라고 맡겨라.")
    new = {i["id"]: i for i in store.load_checklist(c)["items"]}
    # 모델이 같은 공고에서도 항목을 조금씩 다르게 뽑아서, 인용문이 옛 공고에도 있던 거면 새 기준 아님
    added = [k for k in new if k not in old and not contains(old_text, new[k]["quote"])]
    removed = [k for k in old if k not in new]
    # 같은 항목인데 배점이나 종류가 바뀐 것
    changed = [k for k in new if k in old and (new[k].get("points") != old[k].get("points") or new[k]["kind"] != old[k]["kind"])]
    diff = {"added": added, "removed": removed, "changed": changed}
    if removed:
        # 공고에서 빠진 기준에 걸린 지적은 닫음
        fs = store.load_findings(c)
        for f in fs:
            if f["item_id"] in removed and f["status"] == "open":
                f["status"] = "dropped"
        store.save_findings(c, fs)
    if not (added or changed):
        why = "공고 사본은 바뀌었지만 기준은 그대로" if not removed else f"빠진 기준 {len(removed)}개만 정리 (말할 것 없음)"
        return {"decision": "silent", "reason": why, "diff": diff, **out}
    # 제출물이 아직 없으면 대볼 게 없으니 기록만
    if not _files(c, paths.SUBMIT_DIR):
        return {"decision": "checklist", "reason": f"기준 변경 (추가 {len(added)} · 변경 {len(changed)}) · 제출물 없어서 기록만",
                "diff": diff, **out}
    names = ", ".join(new[k]["title"] for k in added + changed)
    rec = on_submission(event, only_items=set(added + changed),
                        note=f"공고가 바뀌어 기준이 추가/변경됐다: {names}. 바뀐 기준만 보고 내 제출물에 걸리는지 점검해라.")
    rec["diff"] = diff
    # 체크리스트 다시 만드는 데 쓴 토큰은 따로 적어둠 (점검 토큰이랑 안 섞이게)
    rec["tokens_e3_rebuild"] = out["tokens"]
    return rec


def on_deadline(event):
    """마감 24시간 전. 아직 안 풀린 필수 · 제출물 항목만 한 번 더. 없으면 침묵 (모델 안 씀)"""
    c = event.contest
    cl = {i["id"]: i for i in store.load_checklist(c)["items"]}
    left = [f for f in store.load_findings(c)
            if f["status"] == "open" and cl.get(f["item_id"], {}).get("kind") in ("필수", "제출물")]
    if not left:
        return {"decision": "silent", "reason": "마감 24시간 전인데 남은 필수 항목 없음"}
    d = paths.contest_dir(c) / paths.MEMO_DIR
    d.mkdir(parents=True, exist_ok=True)
    lines = [f"# 마감 브리핑 · {c} · 마감 {event.detail.get('deadline')}", "",
             f"아직 안 풀린 필수 항목 {len(left)}개 (이번 한 번만 다시 알림)", ""]
    for f in left:
        it = cl[f["item_id"]]
        lines.append(f"- [{it['title']}] {f.get('fix') or f.get('why') or ''}  ({f['id']})")
    # 브리핑은 날짜별 파일 하나. 한 번만 울리는 건 events.check_deadline 쪽에서 막음
    out = d / f"briefing_{event.at[:10]}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"decision": "briefing", "reason": f"남은 필수 {len(left)}개 재알림",
            "memo_path": str(out.relative_to(paths.HOME).as_posix()), "said": [f["id"] for f in left]}


# 이벤트 종류 → 처리기 연결. dispatch.handle 이 이 표 보고 부름
HANDLERS["E1"] = on_notice
HANDLERS["E3"] = on_notice_change
HANDLERS["E4"] = on_deadline
HANDLERS["E2"] = on_submission
