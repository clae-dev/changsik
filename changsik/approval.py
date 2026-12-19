"""승인 받아야 하는 행동 (주최 측 문의 글)

비서는 초안만 만들고 pending/ 에 넣어둠. 사람이 approve 하면 outbox/ 로,
deny 하면 기록만 남기고 같은 항목은 다시 제안 안 함
실제 사이트에 자동으로 올리지는 않음 (로그인 · 사이트 정책 문제). 올리는 건 사람이 함
"""
import json
from datetime import datetime

from . import paths, store


def _pending_dir(contest):
    """승인 기다리는 문의 초안 두는 폴더 (없으면 만듦)"""
    d = paths.state_dir(contest) / "pending"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _denied(contest) -> dict:
    """전에 거부한 문의 목록. 항목 번호가 열쇠라 같은 항목은 다시 못 올림"""
    p = paths.state_dir(contest) / "denied.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def propose(contest: str, item_id: str, draft: str) -> dict:
    """문의 초안 올리기. 체크리스트에 없는 항목 · 거부했던 항목 · 이미 대기 중인 항목은 여기서 막음"""
    items = {i["id"]: i for i in store.load_checklist(contest)["items"]}
    if item_id not in items:
        return {"ok": False, "why": "체크리스트에 없는 항목"}
    if item_id in _denied(contest):
        return {"ok": False, "why": "사용자가 전에 거부한 문의라 다시 제안하지 않음"}
    for p in _pending_dir(contest).glob("*.json"):
        if json.loads(p.read_text(encoding="utf-8"))["item_id"] == item_id:
            return {"ok": False, "why": "같은 항목 문의가 이미 승인 대기 중"}
    # 문의 번호는 시각으로. 근거 공고 문장도 같이 넣어서 승인할 때 뭘 보고 묻는지 보이게
    qid = f"Q-{datetime.now():%m%d%H%M%S}"
    rec = {"id": qid, "item_id": item_id, "item": items[item_id]["title"], "quote": items[item_id]["quote"],
           "draft": draft, "status": "pending", "at": store.now()}
    (_pending_dir(contest) / f"{qid}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "id": qid, "status": "승인 대기"}


def list_pending(contest: str) -> list[dict]:
    """승인 대기 중인 문의 전부"""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(_pending_dir(contest).glob("*.json"))]


def decide(contest: str, qid: str, approve: bool, reason: str = "") -> dict | None:
    """승인이면 outbox/ 에 게시용 글 만들고, 거부면 denied.json 에 적어둠. 둘 다 questions.jsonl 에 기록 남김"""
    p = _pending_dir(contest) / f"{qid}.json"
    if not p.exists():
        return None
    rec = json.loads(p.read_text(encoding="utf-8"))
    rec.update(status="approved" if approve else "denied", decided_at=store.now(), reason=reason)
    if approve:
        # 승인해도 사이트에 올리진 않음. 붙여넣기만 하면 되는 글을 outbox/ 에 남김
        paths.OUTBOX.mkdir(parents=True, exist_ok=True)
        out = paths.OUTBOX / f"{contest}_{qid}.md"
        out.write_text(f"# 문의 ({rec['item']})\n\n{rec['draft']}\n\n> 근거 공고 문장: \"{rec['quote']}\"\n",
                       encoding="utf-8")
        rec["outbox"] = str(out.relative_to(paths.HOME).as_posix())
    else:
        # 거부한 항목 번호를 적어둠 → propose 가 다음에 같은 항목을 막음
        d = _denied(contest)
        d[rec["item_id"]] = {"qid": qid, "reason": reason, "at": rec["decided_at"]}
        (paths.state_dir(contest) / "denied.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    p.unlink()
    # 처리한 건 기록으로 옮겨둠
    h = paths.state_dir(contest) / "questions.jsonl"
    with open(h, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec
