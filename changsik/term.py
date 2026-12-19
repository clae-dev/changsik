"""터미널 출력 모양 - 영상에서 한눈에 읽히게

침묵은 회색 한 줄, 지적은 주황, 해결/거절은 숫자만
윈도우 터미널도 ANSI 색 먹음 (안 먹으면 NO_COLOR=1 주면 됨)
"""
import os
import sys

if sys.platform == "win32":
    os.system("")  # 옛날 콘솔에서 ANSI 켜는 꼼수
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

_NO = bool(os.getenv("NO_COLOR"))


def _c(code, s):
    """색 입히기. NO_COLOR 면 그냥 글자"""
    return s if _NO else f"\033[{code}m{s}\033[0m"


GRAY = lambda s: _c("90", s)
ORANGE = lambda s: _c("38;5;208", s)
NAVY = lambda s: _c("38;5;31", s)
BOLD = lambda s: _c("1", s)
GREEN = lambda s: _c("32", s)

KIND_NAME = {"E1": "공고 도착", "E2": "제출물 새 버전", "E3": "공고 변경", "E4": "마감 24시간 전"}


def info(msg):
    """안내 한 줄"""
    print(NAVY("· ") + msg)


def silent(msg):
    """침묵한 것. 일부러 회색으로 흐리게"""
    print(GRAY(f"  ·· 침묵  {msg}"))


def step(i, n, s):
    """재생 중 몇 번째 단계인지"""
    what = s.get("to") or s.get("now") or s.get("deadline") or ""
    print(GRAY(f"\n[{i:>2}/{n}] {s['do']:<8} {what}"))


def event(e):
    """들어온 이벤트 한 줄"""
    print(BOLD(f"{e.kind} {KIND_NAME.get(e.kind, ''):<10}") + f" {e.contest} · {e.path or ''}")


def result(rec):
    """처리 결과. 말한 게 있으면 주황으로 띄우고 그 밑에 지적 줄들"""
    d = rec.get("decision")
    if d in ("silent", "pending"):
        print(GRAY(f"  ·· {d:<7} {rec.get('reason', '')}"))
    elif d == "memo":
        n = len(rec.get("said", []))
        print(ORANGE(f"  ▶ 지적 {n}개") + f"  {rec.get('memo_path', '')}")
        for line in rec.get("said_lines", []):
            print(ORANGE("    - ") + line)
        tail = rec.get("tail")
        if tail:
            print(GRAY("    " + tail))
    else:
        print(GREEN(f"  ▶ {d}") + f"  {rec.get('reason', '')}")


def logline(r):
    """log 명령에서 기록 한 줄 보여주기"""
    ev = r.get("event", {})
    print(f"{r['at']}  {r.get('contest', ''):<18} {ev.get('kind', '-'):<3} "
          f"{r.get('prefilter', ''):<8} {r.get('decision', ''):<9} {r.get('reason', '')[:60]}")
