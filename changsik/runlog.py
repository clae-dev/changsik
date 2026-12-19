"""실행 기록. 이벤트 하나 처리할 때마다 runs/log.jsonl 에 한 줄씩 남김

나중에 "왜 말했는지 / 왜 가만있었는지" 거꾸로 따라가려고 남기는 거라
결정(decision)이랑 그 이유(reason)는 꼭 같이 적음
"""
import json
import uuid
from datetime import datetime

from . import paths


# 재생할 때 몇 번째 단계에서 나온 기록인지 붙이려고 (시험표가 이걸로 단계별 채점함)
CONTEXT: dict = {}


def new_run_id() -> str:
    """실행 번호. 날짜시간 + 짧은 난수"""
    return datetime.now().strftime("%m%d-%H%M%S-") + uuid.uuid4().hex[:4]


def write(record: dict) -> dict:
    """기록 한 줄 추가 (jsonl). 재생 중이면 몇 번째 단계인지도 같이 들어감"""
    paths.RUNS.mkdir(parents=True, exist_ok=True)
    rec = {"run_id": record.pop("run_id", None) or new_run_id(),
           "at": datetime.now().isoformat(timespec="seconds"), **CONTEXT, **record}
    with open(paths.RUNS / "log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_all() -> list[dict]:
    """기록 전부 읽기"""
    p = paths.RUNS / "log.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
