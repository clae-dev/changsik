"""명령줄 입구. python -m changsik <명령>

  scan   [대회]          폴더 한 번 훑고 끝
  watch  [대회] [--every 초]  계속 지켜봄 (Ctrl+C 로 끔)
  replay <이벤트 파일.json>   기록해 둔 이벤트를 순서대로 다시 흘림 (심사 재현용)
  reject   <대회> <지적번호> <이유>   그 지적 거절. 이 대회에서 다시 말 안 함
  unreject <대회> <지적번호>          거절 취소
  pending  [대회]                     승인 기다리는 문의 초안 보기
  approve  <대회> <문의번호>          승인 → outbox/ 에 게시용 글
  deny     <대회> <문의번호> [이유]   거부 → 같은 문의 다시 제안 안 함
  history                            지난 대회 다시 점검해서 '자주 빠뜨리는 것' 뽑기
  report                             시험표 돌리기 (기대 행동 일치율 + 비교군)
  log    [--last N]      실행 기록 보기
"""
import argparse
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import paths, events, dispatch, runlog, term, review, store, approval, handlers  # noqa: F401 (handlers 는 등록용)


def _contests(name: str | None) -> list[str]:
    """대회 이름 안 주면 contests/ 밑에 있는 대회 전부"""
    return [name] if name else events.list_contests()


def run_once(contest: str, now: datetime | None = None) -> list[dict]:
    """한 대회 폴더 한 번 보고 나온 이벤트 다 처리"""
    evs, blocked = events.scan(contest)
    dispatch.log_blocked(contest, blocked)
    for rel in blocked:
        term.silent(f"{contest} · {rel} · 이미 본 내용이라 넘어감")
    dl = events.check_deadline(contest, now)
    if dl:
        evs.append(dl)
    recs = [{"decision": "blocked", "path": r} for r in blocked]
    for e in evs:
        term.event(e)
        rec = dispatch.handle(e)
        term.result(rec)
        recs.append(rec)
    return recs


def cmd_scan(a):
    """한 번만 훑기"""
    for c in _contests(a.contest):
        run_once(c)


def cmd_watch(a):
    """N초마다 훑으면서 계속 지켜봄. Ctrl+C 로 끝냄"""
    term.info(f"지켜보는 중 · {a.every}초마다 · 끄려면 Ctrl+C")
    try:
        while True:
            for c in _contests(a.contest):
                run_once(c)
            time.sleep(a.every)
    except KeyboardInterrupt:
        term.info("그만 봄")


def _find_by_title(contest, match, status):
    """재생 파일에서는 지적 번호를 미리 모르니까 항목 이름으로 지적 찾음"""
    cl = {i["id"]: i for i in store.load_checklist(contest)["items"]}
    hits = [f for f in store.load_findings(contest)
            if f["status"] == status and match in cl.get(f["item_id"], {}).get("title", "")]
    # 이미 말한 지적을 먼저 (거절은 보통 들은 걸 보고 하니까)
    hits.sort(key=lambda f: -f.get("told_count", 0))
    return hits[0] if hits else None


def cmd_replay(a):
    """이벤트 파일 형식 (리스트, 위에서부터 순서대로)

    {"do": "copy", "contest": "...", "from": "examples/..", "to": "제출물/설명서.md"}
       → 파일 갖다놓고 바로 폴더 훑음. 실제로 저장한 것처럼 흉내
    {"do": "clock", "contest": "...", "now": "2026-12-20T20:30"}
       → 시계를 그 시각으로 보고 마감 확인
    {"do": "deadline", "contest": "...", "deadline": "2026-12-21T20:00"}
       → 그 대회 마감 시각 정해둠
    {"do": "reject", "contest": "...", "match": "항목 이름 일부", "reason": "..."}   (unreject 도 같음)
       → 이름에 맞는 지적 중 이미 들은 것부터 골라 거절. match 가 "" 면 아무거나 하나
    {"do": "approve" | "deny", "contest": "...", "reason": "..."}
       → 승인 대기 중인 문의 초안 맨 앞 것을 승인 / 거부
    """
    steps = json.loads(Path(a.file).read_text(encoding="utf-8"))
    base = Path(a.file).resolve().parent
    for i, s in enumerate(steps, 1):
        c = s["contest"]
        runlog.CONTEXT["step"] = i
        term.step(i, len(steps), s)
        if s["do"] == "copy":
            src = (base / s["from"]).resolve()
            dst = paths.contest_dir(c) / s["to"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            if not run_once(c):
                # 저장은 했는데 내용이 그대로인 경우. 이것도 침묵 기록으로 남김
                term.silent(f"{c} · {s['to']} · 다시 저장됐지만 내용 그대로")
                runlog.write({"contest": c, "event": {"kind": "-", "path": s["to"]},
                              "prefilter": "blocked", "decision": "silent",
                              "reason": "다시 저장됐지만 내용 그대로 (해시 같음) - 모델 안 부름"})
        elif s["do"] == "deadline":
            meta = events.contest_meta(c)
            meta["deadline"] = s["deadline"]
            events.save_contest_meta(c, meta)
        elif s["do"] in ("reject", "unreject"):
            # 재생 파일 만들 때는 지적 번호를 모르니까 항목 이름 일부로 찾음
            f = _find_by_title(c, s["match"], "open" if s["do"] == "reject" else "rejected")
            if not f:
                term.info(f"'{s['match']}' 에 맞는 지적 없음")
                continue
            ns = argparse.Namespace(contest=c, id=f["id"], reason=s.get("reason", ""))
            (cmd_reject if s["do"] == "reject" else cmd_unreject)(ns)
        elif s["do"] in ("approve", "deny"):
            q = approval.list_pending(c)
            if not q:
                term.info("승인 대기 중인 게 없음")
                continue
            cmd_decide(argparse.Namespace(contest=c, id=q[0]["id"], reason=s.get("reason", "")), s["do"] == "approve")
        elif s["do"] == "clock":
            run_once(c, now=datetime.fromisoformat(s["now"]))
        else:
            term.info(f"모르는 단계라 건너뜀: {s['do']}")


def cmd_reject(a):
    """지적 거절. 이 대회 끝날 때까지 다시 안 꺼냄"""
    f = review.reject(a.contest, a.id, a.reason)
    term.info(f"{a.id} 거절함 · 이 대회에서 다시 말 안 함" if f else f"{a.id} 못 찾음")
    runlog.write({"contest": a.contest, "event": {"kind": "cmd", "path": f"reject {a.id}"},
                  "decision": "rejected" if f else "error", "reason": a.reason})


def cmd_unreject(a):
    """거절 취소. 다시 말할 후보로 돌아감"""
    f = review.unreject(a.contest, a.id)
    term.info(f"{a.id} 거절 취소 · 다음 점검 때 다시 후보로" if f else f"{a.id} 거절된 게 아님")
    runlog.write({"contest": a.contest, "event": {"kind": "cmd", "path": f"unreject {a.id}"},
                  "decision": "unrejected" if f else "error", "reason": "거절 취소"})


def cmd_pending(a):
    """승인 기다리는 문의 초안 보기"""
    for c in _contests(a.contest):
        for q in approval.list_pending(c):
            print(f"{q['id']}  {c}  [{q['item']}]\n    {q['draft']}\n")


def cmd_decide(a, ok):
    """approve / deny 둘 다 여기로 옴"""
    rec = approval.decide(a.contest, a.id, ok, getattr(a, "reason", "") or "")
    if not rec:
        term.info(f"{a.id} 승인 대기 목록에 없음")
        return
    term.info(f"{a.id} {'승인 → ' + rec['outbox'] if ok else '거부 · 같은 문의는 다시 제안 안 함'}")
    runlog.write({"contest": a.contest, "event": {"kind": "cmd", "path": f"{'approve' if ok else 'deny'} {a.id}"},
                  "decision": "approved" if ok else "denied", "reason": rec.get("reason") or rec["item"]})


def cmd_history(a):
    """지난 대회 다시 점검해서 패턴 뽑기. --patterns-only 면 점검은 건너뛰고 패턴만 다시"""
    from . import history
    history.rebuild_patterns() if a.patterns_only else history.build()


def cmd_report(a):
    """시험표 돌리기"""
    from . import report
    report.run(with_baseline=not a.no_baseline)


def cmd_log(a):
    """실행 기록 뒤에서 N줄 보기"""
    for r in runlog.read_all()[-a.last:]:
        term.logline(r)


def main(argv=None):
    """명령 나누는 곳. python -m changsik <명령>"""
    p = argparse.ArgumentParser(prog="changsik", description="창식이 - 심사표 점검 비서")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan"); s.add_argument("contest", nargs="?"); s.set_defaults(fn=cmd_scan)
    w = sub.add_parser("watch"); w.add_argument("contest", nargs="?")
    w.add_argument("--every", type=float, default=3.0); w.set_defaults(fn=cmd_watch)
    r = sub.add_parser("replay"); r.add_argument("file"); r.set_defaults(fn=cmd_replay)
    rj = sub.add_parser("reject"); rj.add_argument("contest"); rj.add_argument("id")
    rj.add_argument("reason"); rj.set_defaults(fn=cmd_reject)
    ur = sub.add_parser("unreject"); ur.add_argument("contest"); ur.add_argument("id"); ur.set_defaults(fn=cmd_unreject)
    pe = sub.add_parser("pending"); pe.add_argument("contest", nargs="?"); pe.set_defaults(fn=cmd_pending)
    ap = sub.add_parser("approve"); ap.add_argument("contest"); ap.add_argument("id")
    ap.set_defaults(fn=lambda a: cmd_decide(a, True))
    dn = sub.add_parser("deny"); dn.add_argument("contest"); dn.add_argument("id"); dn.add_argument("reason", nargs="?", default="")
    dn.set_defaults(fn=lambda a: cmd_decide(a, False))
    hi = sub.add_parser("history"); hi.add_argument("--patterns-only", action="store_true")
    hi.set_defaults(fn=cmd_history)
    rp = sub.add_parser("report"); rp.add_argument("--no-baseline", action="store_true"); rp.set_defaults(fn=cmd_report)
    l = sub.add_parser("log"); l.add_argument("--last", type=int, default=20); l.set_defaults(fn=cmd_log)

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
