"""이벤트 만드는 곳 - 폴더 보고 뭐가 새로 들어왔는지 / 바뀌었는지 판단

이벤트 4개
  E1 공고 도착    : 공고/ 에 처음으로 파일 들어옴
  E2 제출물 새 버전: 제출물/ 에 파일 추가되거나 내용 바뀜
  E3 공고 변경    : 공고가 이미 있는데 새 사본이 또 들어옴
  E4 마감 24시간 전: 시계 기준 (contest.json 의 deadline)

사전 차단: 파일 해시가 지난번이랑 같으면 이벤트 자체를 안 만듦
→ 저장만 다시 눌렀다거나 같은 파일 또 복사한 경우 모델 안 부르고 끝
"""
import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path

from . import paths

# 읽을 수 있는 파일만 봄. 영상은 대본(.md/.txt)으로 대신함
WATCH_EXT = {".md", ".txt", ".pdf", ".html", ".htm", ".docx", ".pptx", ".json"}


@dataclass
class Event:
    """이벤트 하나. kind 는 E1 공고 도착 / E2 제출물 새 버전 / E3 공고 변경 / E4 마감 24시간 전"""
    kind: str                 # E1 ~ E4
    contest: str
    path: str | None = None   # 대회 폴더 기준 상대경로
    at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    detail: dict = field(default_factory=dict)

    def to_dict(self):
        """실행 기록에 넣으려고 dict 로"""
        return asdict(self)


def file_hash(p: Path) -> str:
    """글자 파일은 띄어쓰기 · 줄바꿈 빼고 해시. 빈 줄 하나 넣고 저장한 건 바뀐 걸로 안 봄"""
    if p.suffix.lower() in (".md", ".txt", ".html", ".htm", ".json"):
        from .docs import norm
        data = norm(p.read_text(encoding="utf-8", errors="replace")).encode("utf-8")
    else:
        data = p.read_bytes()
    return hashlib.sha256(data).hexdigest()[:16]


def _snapshot_path(contest: str) -> Path:
    """지난번에 본 파일 목록(해시) 저장 위치"""
    return paths.state_dir(contest) / "files.json"


def load_snapshot(contest: str) -> dict:
    """지난번에 본 파일 목록. 처음이면 빈 것"""
    p = _snapshot_path(contest)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_snapshot(contest: str, snap: dict):
    """이번에 본 파일 목록 저장"""
    _snapshot_path(contest).write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")


def _files(contest: str, sub: str) -> list[Path]:
    """폴더 안에서 볼 파일만. 오피스 임시파일(~$)은 건너뜀"""
    d = paths.contest_dir(contest) / sub
    if not d.exists():
        return []
    # ~$ 로 시작하는 건 워드 임시파일이라 뺌
    return sorted(p for p in d.rglob("*")
                  if p.is_file() and p.suffix.lower() in WATCH_EXT and not p.name.startswith("~$"))


def scan(contest: str) -> tuple[list[Event], list[str]]:
    """폴더 한 번 훑고 (이벤트 목록, 사전 차단된 파일 목록) 돌려줌

    스냅샷은 여기서 바로 갱신함. 같은 변경으로 두 번 깨지 않게
    """
    base = paths.contest_dir(contest)
    snap = load_snapshot(contest)
    had_notice = any(k.startswith(paths.NOTICE_DIR + "/") for k in snap)
    events, blocked = [], []
    new_snap = dict(snap)

    for sub in (paths.NOTICE_DIR, paths.SUBMIT_DIR):
        for p in _files(contest, sub):
            rel = p.relative_to(base).as_posix()
            try:
                h = file_hash(p)
            except OSError:
                # 파워포인트 · 워드가 쥐고 있거나 저장 중인 파일. 이번엔 건너뛰고 다음 훑기 때 다시 봄
                continue
            old = snap.get(rel)
            if old == h:
                continue                      # 그대로임, 볼 것도 없음
            new_snap[rel] = h
            # 내용은 같은데 이름만 다른 사본 = 이미 본 내용 → 차단
            if h in snap.values():
                blocked.append(rel)
                continue
            if sub == paths.NOTICE_DIR:
                kind = "E3" if had_notice else "E1"
            else:
                kind = "E2"
            events.append(Event(kind, contest, rel, detail={"hash": h, "prev_hash": old}))

    # 공고가 여러 개 한꺼번에 들어와도 E1 은 한 번만 (기준정리가가 공고 폴더 통째로 읽음). E2 도 마찬가지
    events = _merge_notice_events(events)
    save_snapshot(contest, new_snap)
    return events, blocked


def rollback(event: Event):
    """처리 실패한 이벤트를 '안 본 것'으로 되돌림. 다음 scan 에서 같은 이벤트가 다시 나옴"""
    if event.kind == "E4":
        # 마감 브리핑은 '했다' 표시만 지우면 됨
        meta = contest_meta(event.contest)
        meta.pop("briefed", None)
        save_contest_meta(event.contest, meta)
        return
    snap = load_snapshot(event.contest)
    prev = event.detail.get("prev_hash")
    if prev:
        snap[event.path] = prev
    else:
        snap.pop(event.path, None)
    save_snapshot(event.contest, snap)


def _merge_notice_events(events: list[Event]) -> list[Event]:
    """같은 종류 이벤트가 한 번에 여러 개면 하나로 묶고, 공고를 제출물보다 먼저 처리하게 정렬"""
    out, seen = [], set()
    for e in events:
        # 같은 종류가 한 번에 여러 개면 하나로 묶음 (제출물 폴더는 통째로 보니까 한 번이면 됨)
        if e.kind in ("E1", "E2", "E3"):
            if e.kind in seen:
                out_e = next(x for x in out if x.kind == e.kind)
                out_e.detail.setdefault("more", []).append(e.path)
                continue
            seen.add(e.kind)
        out.append(e)
    # 공고 먼저 처리해야 체크리스트 갖고 제출물 볼 수 있음
    return sorted(out, key=lambda e: 0 if e.kind in ("E1", "E3") else 1)


# ---------------- 마감 (E4) ----------------

def contest_meta(contest: str) -> dict:
    """대회별 설정 (마감 시각, 제출물 버전, 브리핑 했는지)"""
    p = paths.state_dir(contest) / "contest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_contest_meta(contest: str, meta: dict):
    """대회별 설정 저장"""
    p = paths.state_dir(contest) / "contest.json"
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def check_deadline(contest: str, now: datetime | None = None) -> Event | None:
    """마감 24시간 안으로 들어왔고 아직 브리핑 안 했으면 E4 한 번만"""
    meta = contest_meta(contest)
    dl = meta.get("deadline")
    if not dl or meta.get("briefed"):
        return None
    now = now or datetime.now()
    deadline = datetime.fromisoformat(dl)
    if deadline - timedelta(hours=24) <= now < deadline:
        meta["briefed"] = now.isoformat(timespec="seconds")
        save_contest_meta(contest, meta)
        return Event("E4", contest, at=now.isoformat(timespec="seconds"), detail={"deadline": dl})
    return None


def list_contests() -> list[str]:
    """contests/ 밑 대회 폴더 이름들"""
    if not paths.CONTESTS.exists():
        return []
    return sorted(d.name for d in paths.CONTESTS.iterdir() if d.is_dir())
