"""승인 받아야 하는 행동 (주최 측 문의 글)

비서는 초안만 만들고 pending/ 에 넣어둠. 사람이 approve 하면 outbox/ 로,
deny 하면 기록만 남기고 같은 항목은 다시 제안 안 함
실제 사이트에 자동으로 올리지는 않음 (로그인 · 사이트 정책 문제). 올리는 건 사람이 함
"""
import json
from datetime import datetime

from . import paths, store


def _pending_dir(contest):
    d = paths.state_dir(contest) / "pending"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _denied(contest) -> dict:
    p = paths.state_dir(contest) / "denied.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def propose(contest: str, item_id: str, draft: str) -> dict:
    items = {i["id"]: i for i in store.load_checklist(contest)["items"]}
    if item_id not in items:
        return {"ok": False, "why": "체크리스트에 없는 항목"}
    if item_id in _denied(contest):
        return {"ok": False, "why": "사용자가 전에 거부한 문의라 다시 제안하지 않음"}
    for p in _pending_dir(contest).glob("*.json"):
        if json.loads(p.read_text(encoding="utf-8"))["item_id"] == item_id:
            return {"ok": False, "why": "같은 항목 문의가 이미 승인 대기 중"}
    qid = f"Q-{datetime.now():%m%d%H%M%S}"
    rec = {"id": qid, "item_id": item_id, "item": items[item_id]["title"], "quote": items[item_id]["quote"],
           "draft": draft, "status": "pending", "at": store.now()}
    (_pending_dir(contest) / f"{qid}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "id": qid, "status": "승인 대기"}


def list_pending(contest: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(_pending_dir(contest).glob("*.json"))]


def decide(contest: str, qid: str, approve: bool, reason: str = "") -> dict | None:
    p = _pending_dir(contest) / f"{qid}.json"
    if not p.exists():
        return None
    rec = json.loads(p.read_text(encoding="utf-8"))
    rec.update(status="approved" if approve else "denied", decided_at=store.now(), reason=reason)
    if approve:
        paths.OUTBOX.mkdir(parents=True, exist_ok=True)
        out = paths.OUTBOX / f"{contest}_{qid}.md"
        out.write_text(f"# 문의 ({rec['item']})\n\n{rec['draft']}\n\n> 근거 공고 문장: \"{rec['quote']}\"\n",
                       encoding="utf-8")
        rec["outbox"] = str(out.relative_to(paths.HOME).as_posix())
    else:
        d = _denied(contest)
        d[rec["item_id"]] = {"qid": qid, "reason": reason, "at": rec["decided_at"]}
        (paths.state_dir(contest) / "denied.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    p.unlink()
    # 처리한 건 기록으로 옮겨둠
    h = paths.state_dir(contest) / "questions.jsonl"
    with open(h, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec
