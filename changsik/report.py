"""시험표 돌리기 - 판단 정확성 증거

tests/시험표.json 의 시나리오를 하나씩 빈 임시 폴더에서 재생하고
기록(runs/log.jsonl)을 단계별로 기대 행동이랑 맞춰봄

비교군: 같은 설명서 v1 → v2 → v3 를 "매번 공고랑 설명서 통째로 넣고 빠진 거 물어보기"로 돌려서
같은 지적을 몇 번 반복하는지, 거절한 걸 또 말하는지 셈 (ChatGPT 에 매번 물어보는 방식 흉내)
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from . import paths, term
from .docs import read_text, contains

TESTS = paths.ROOT / "tests"


def _run_scenario(name: str, sc: dict) -> Path:
    """시나리오 하나를 빈 임시 폴더에서 재생. 시험끼리 상태 안 섞이게 매번 새 폴더"""
    home = Path(tempfile.mkdtemp(prefix=f"changsik_test_{name}_"))
    steps = []
    for s in sc["steps"]:
        s = dict(s)
        if "from" in s:
            s["from"] = str((TESTS / s["from"]).resolve())
        steps.append(s)
    f = home / "replay.json"
    f.write_text(json.dumps(steps, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "CHANGSIK_HOME": str(home), "NO_COLOR": "1"}
    if sc.get("profile"):
        env["CHANGSIK_PROFILE"] = str(TESTS / sc["profile"])
    term.info(f"시나리오 {name} 재생 중 ({len(steps)}단계)")
    subprocess.run([sys.executable, "-m", "changsik", "replay", str(f)], env=env, cwd=paths.ROOT,
                   check=True, stdout=subprocess.DEVNULL)
    return home


def _load(home: Path):
    """재생 끝난 폴더에서 실행 기록이랑 최종 상태 읽어옴"""
    log = [json.loads(l) for l in (home / "runs" / "log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    state = {}
    for c in (home / "contests").iterdir():
        st = c / "state"
        state[c.name] = {
            "checklist": json.loads((st / "checklist.json").read_text(encoding="utf-8")) if (st / "checklist.json").exists() else {},
            "findings": json.loads((st / "findings.json").read_text(encoding="utf-8")) if (st / "findings.json").exists() else [],
            "pending": len(list((st / "pending").glob("*.json"))) if (st / "pending").exists() else 0,
            "notice": "\n".join(read_text(p) for p in (c / "공고").rglob("*") if p.is_file()),
        }
    return log, state


def _check(case, recs, all_log, state) -> tuple[bool, str]:
    """사례 하나 채점. 그 단계에서 나온 기록이 기대 행동(expect)이랑 맞는지. 돌려주는 건 (통과 여부, 비고)"""
    e = case["expect"]
    # 한 단계에 기록이 여러 줄일 수 있음. 명령 기록(거절 · 승인) 빼고 마지막 이벤트 기록을 봄
    main = [r for r in recs if r.get("decision") not in ("rejected", "denied", "approved", "unrejected")]
    r = main[-1] if main else {}
    c = state[r["contest"]] if r.get("contest") in state else next(iter(state.values()))
    fmap = {f["id"]: f for f in c["findings"]}
    items = {i["id"]: i for i in c["checklist"].get("items", [])}
    said = r.get("said", [])
    notes = []
    ok = True

    def fail(msg):
        """실패 표시하고 이유 적어둠"""
        nonlocal ok
        ok = False
        notes.append(msg)

    if e.get("no_records"):
        if recs:
            fail(f"기록 {len(recs)}건 있음")
        return ok, "기록 없음" if ok else "; ".join(notes)
    if not r:
        return False, "기록 없음"
    if "decision" in e and r.get("decision") != e["decision"]:
        fail(f"결정 {r.get('decision')} (기대 {e['decision']})")
    if "prefilter" in e and r.get("prefilter") != e["prefilter"]:
        fail(f"사전차단 {r.get('prefilter')}")
    if "said_max" in e and len(said) > e["said_max"]:
        fail(f"지적 {len(said)}개 > {e['said_max']}")
    # 이 단계 전에 메모로 말한 지적이 이번에 또 나오면 반복
    if e.get("no_repeat"):
        before = {x for q in all_log if q.get("step", 0) < case["step"] for x in q.get("said", [])
                  if q.get("decision") == "memo"}
        rep = set(said) & before
        if rep:
            fail(f"반복 {sorted(rep)}")
    if e.get("resolved_not_said"):
        both = set(said) & set(r.get("resolved_now", []))
        if both:
            fail(f"해결된 걸 말함 {sorted(both)}")
        notes.append(f"해결 {len(r.get('resolved_now', []))}건 기록만")
    if e.get("rejected_not_said"):
        rej = {q["event"]["path"].split()[-1] for q in all_log if q.get("decision") == "rejected"}
        if set(said) & rej:
            fail(f"거절한 걸 말함 {sorted(set(said) & rej)}")
        notes.append(f"거절 {sorted(rej)}")
    # 공고 변경: 말한 지적이 전부 추가 · 변경된 기준에 걸린 것이어야 함
    if e.get("said_only_new"):
        new = set(r.get("diff", {}).get("added", []) + r.get("diff", {}).get("changed", []))
        bad = [s for s in said if fmap.get(s, {}).get("item_id") not in new]
        if bad or not said:
            fail(f"바뀐 기준 밖 지적 {bad}" if bad else "말한 게 없음")
        else:
            notes.append("새 기준: " + ", ".join(items[i]["title"] for i in new if i in items))
    if e.get("all_quotes_in_notice"):
        bad = [i["id"] for i in items.values() if not contains(c["notice"], i["quote"])]
        if bad:
            fail(f"원문에 없는 인용 {bad}")
        notes.append(f"항목 {len(items)}개 전부 원문 인용 확인")
    # 공고에 배점이 없는데 심사 항목에 숫자가 붙어 있으면 지어낸 것
    if e.get("no_points"):
        pts = [i for i in items.values() if i["kind"] == "심사" and i.get("points") is not None]
        if pts:
            fail(f"배점 지어냄 {[i['title'] for i in pts]}")
    if "pending_min" in e and len(r.get("pending", [])) < e["pending_min"]:
        fail(f"문의 초안 {len(r.get('pending', []))}건")
    if "pending_max" in e and c["pending"] > e["pending_max"]:
        fail(f"승인 대기 {c['pending']}건 남음")
    if "first_said_title" in e:
        t = items.get(fmap.get(said[0], {}).get("item_id"), {}).get("title", "") if said else ""
        if e["first_said_title"] not in t:
            fail(f"첫 지적 '{t}'")
    if said:
        notes.append("말함: " + ", ".join(items.get(fmap.get(s, {}).get("item_id"), {}).get("title", s) for s in said))
    return ok, "; ".join(notes)


# ---------------- 비교군 ----------------

class NaiveOut(BaseModel):
    """비교군 모델한테 받을 모양"""
    missing: list[str] = Field(description="빠진 항목의 체크리스트 id, 최대 3개")


def baseline(home_a: Path) -> dict:
    """시나리오 A 와 같은 설명서 v1 · v2 · v3 를 기억 없이 매번 통째로 물어봄"""
    from .model import get_model
    st = home_a / "contests" / "lc" / "state"
    cl = json.loads((st / "checklist.json").read_text(encoding="utf-8"))["items"]
    fs = json.loads((st / "findings.json").read_text(encoding="utf-8"))
    rejected = {f["item_id"] for f in fs if f["status"] == "rejected"}
    notice = read_text(paths.ROOT / "examples/langchain/공고_대회페이지.md")
    llm = get_model().with_structured_output(NaiveOut)
    # 비교군은 기억이 없음. 버전마다 새로 묻고, 전에 한 말이 또 나오면 반복으로 셈
    said_before, repeats, rej_said, per = set(), 0, 0, []
    for v in ("v1", "v2", "v3"):
        sub = read_text(paths.ROOT / f"examples/langchain/설명서_{v}.md")
        out = llm.invoke("공모전 공고와 내 설명서다. 심사위원 입장에서 빠진 것 최대 3개를 체크리스트 id 로 골라라.\n\n"
                         f"[체크리스트]\n{json.dumps([{k: i[k] for k in ('id', 'title', 'quote')} for i in cl], ensure_ascii=False)}\n\n"
                         f"[공고]\n{notice}\n\n[설명서 {v}]\n{sub}")
        ids = [i for i in out.missing if i in {x['id'] for x in cl}][:3]
        rep = [i for i in ids if i in said_before]
        repeats += len(rep)
        if v == "v3":
            rej_said = len(set(ids) & rejected)
        said_before |= set(ids)
        per.append({"ver": v, "said": ids, "repeat": rep})
    return {"repeats": repeats, "rejected_said": rej_said, "per_version": per}


def run(with_baseline: bool = True):
    """시험표 전체 돌리고 결과를 tests/결과_*.json · md 로 저장"""
    sheet = json.loads((TESTS / "시험표.json").read_text(encoding="utf-8"))
    homes, logs, states = {}, {}, {}
    for name, sc in sheet["scenarios"].items():
        homes[name] = _run_scenario(name, sc)
        logs[name], states[name] = _load(homes[name])

    rows, passed = [], 0
    for case in sheet["cases"]:
        lg = logs[case["scenario"]]
        recs = [r for r in lg if r.get("step") == case["step"]]
        ok, note = _check(case, recs, lg, states[case["scenario"]])
        passed += ok
        rows.append({**case, "ok": ok, "note": note})
        print(("  O " if ok else "  X ") + f"{case['id']} {case['name']}  - {note}")

    # 비용: 실행당 토큰, 사전 차단으로 모델 안 부른 횟수
    all_recs = [r for lg in logs.values() for r in lg]
    model_runs = [r for r in all_recs if r.get("tokens")]
    blocked = [r for r in all_recs if r.get("prefilter") == "blocked"]
    tok = sum(r["tokens"]["in"] + r["tokens"]["out"] for r in model_runs)
    agent_repeats = sum(1 for case, row in zip(sheet["cases"], rows) if "반복" in row["note"])

    base = baseline(homes["A_기본흐름"]) if with_baseline else None
    out = {"at": datetime.now().isoformat(timespec="seconds"), "passed": passed, "total": len(rows),
           "cases": rows, "model_runs": len(model_runs), "blocked_without_model": len(blocked),
           "tokens_total": tok, "tokens_per_run": round(tok / max(1, len(model_runs))),
           "agent_repeats": agent_repeats, "baseline": base}
    stamp = datetime.now().strftime("%m%d_%H%M")
    (TESTS / f"결과_{stamp}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_md(out, TESTS / f"결과_{stamp}.md")
    term.info(f"기대 행동 일치 {passed}/{len(rows)} · 모델 실행 {len(model_runs)}번 · 모델 안 부르고 침묵 {len(blocked)}번")
    if base:
        term.info(f"비교군(매번 통째로 질문): 같은 지적 반복 {base['repeats']}번 · 거절한 것 또 말함 {base['rejected_said']}번")
    return out


def _write_md(o, path: Path):
    """결과를 사람이 읽는 표로"""
    L = [f"# 시험표 결과 · {o['at']}", "",
         f"- 기대 행동 일치: **{o['passed']} / {o['total']}**",
         f"- 모델 실행 {o['model_runs']}번, 실행당 평균 토큰 {o['tokens_per_run']:,}",
         f"- 모델 안 부르고 침묵(사전 차단): {o['blocked_without_model']}번", ""]
    if o.get("baseline"):
        b = o["baseline"]
        L += ["## 비교군 - 매번 공고와 설명서를 통째로 넣고 묻기", "",
              "| | 창식이 | 매번 통째로 질문 |", "|---|---:|---:|",
              f"| 같은 지적 반복 (v1→v2→v3) | {o['agent_repeats']} | {b['repeats']} |",
              f"| 거절한 것 또 말함 (v3) | 0 | {b['rejected_said']} |", ""]
    L += ["## 사례별", "", "| 번호 | 사례 | 결과 | 비고 |", "|---|---|:---:|---|"]
    for r in o["cases"]:
        L.append(f"| {r['id']} | {r['name']} | {'통과' if r['ok'] else '실패'} | {r['note']} |")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
