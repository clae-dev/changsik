"""명령줄 입구. python -m changsik <명령>

  scan   [대회]          폴더 한 번 훑고 끝
  watch  [대회] [--every 초]  계속 지켜봄 (Ctrl+C 로 끔)
  replay <이벤트 파일.json>   기록해 둔 이벤트를 순서대로 다시 흘림 (심사 재현용)
  log    [--last N]      실행 기록 보기
"""
import argparse
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import paths, events, dispatch, runlog, term, handlers  # noqa: F401 (handlers 는 등록용)


def _contests(name: str | None) -> list[str]:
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
    for c in _contests(a.contest):
        run_once(c)


def cmd_watch(a):
    term.info(f"지켜보는 중 · {a.every}초마다 · 끄려면 Ctrl+C")
    try:
        while True:
            for c in _contests(a.contest):
                run_once(c)
            time.sleep(a.every)
    except KeyboardInterrupt:
        term.info("그만 봄")


def cmd_replay(a):
    """이벤트 파일 형식 (리스트, 위에서부터 순서대로)

    {"do": "copy", "contest": "...", "from": "examples/..", "to": "제출물/설명서.md"}
       → 파일 갖다놓고 바로 폴더 훑음. 실제로 저장한 것처럼 흉내
    {"do": "clock", "contest": "...", "now": "2026-12-20T20:30"}
       → 시계를 그 시각으로 보고 마감 확인
    {"do": "deadline", "contest": "...", "deadline": "2026-12-21T20:00"}
    """
    steps = json.loads(Path(a.file).read_text(encoding="utf-8"))
    base = Path(a.file).resolve().parent
    for i, s in enumerate(steps, 1):
        c = s["contest"]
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
        elif s["do"] == "clock":
            run_once(c, now=datetime.fromisoformat(s["now"]))
        else:
            term.info(f"모르는 단계라 건너뜀: {s['do']}")


def cmd_log(a):
    for r in runlog.read_all()[-a.last:]:
        term.logline(r)


def main(argv=None):
    p = argparse.ArgumentParser(prog="changsik", description="창식이 - 심사표 점검 비서")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan"); s.add_argument("contest", nargs="?"); s.set_defaults(fn=cmd_scan)
    w = sub.add_parser("watch"); w.add_argument("contest", nargs="?")
    w.add_argument("--every", type=float, default=3.0); w.set_defaults(fn=cmd_watch)
    r = sub.add_parser("replay"); r.add_argument("file"); r.set_defaults(fn=cmd_replay)
    l = sub.add_parser("log"); l.add_argument("--last", type=int, default=20); l.set_defaults(fn=cmd_log)

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
