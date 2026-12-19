"""대회별 상태 파일 읽고 쓰기 (state/ 폴더)

checklist.json  심사표 체크리스트 + 이전 판들
findings.json   지적 기록. open(아직 빠짐) / resolved(고침) / rejected(내가 거절)
pending/        승인 기다리는 것들
"""
import json
from datetime import datetime
from pathlib import Path

from . import paths


def _p(contest: str, name: str) -> Path:
    """state/ 안 파일 경로"""
    return paths.state_dir(contest) / name


def _load(contest, name, default):
    """json 읽기. 없으면 기본값"""
    p = _p(contest, name)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _save(contest, name, data):
    """json 쓰기"""
    _p(contest, name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def now():
    """지금 시각 (초까지)"""
    return datetime.now().isoformat(timespec="seconds")


# ---------------- 체크리스트 ----------------

def load_checklist(contest: str) -> dict:
    """체크리스트 읽기. 없으면 버전 0 짜리 빈 것"""
    return _load(contest, "checklist.json", {"version": 0, "items": [], "history": []})


def save_checklist(contest: str, items: list[dict]) -> dict:
    """체크리스트 저장. 버전 하나 올리고 예전 것은 history 에 남김 (공고 변경 때 비교하려고)"""
    cl = load_checklist(contest)
    if cl["items"]:
        # 이전 판은 지우지 않고 history 에 쌓아둠 (공고 바뀌었을 때 차이 보려고)
        cl["history"].append({"version": cl["version"], "items": cl["items"]})
    cl["version"] += 1
    cl["items"] = items
    cl["updated"] = now()
    _save(contest, "checklist.json", cl)
    return cl


# ---------------- 지적 기록 ----------------

def load_findings(contest: str) -> list[dict]:
    """지적 기록 읽기"""
    return _load(contest, "findings.json", [])


def save_findings(contest: str, findings: list[dict]):
    """지적 기록 저장"""
    _save(contest, "findings.json", findings)


def next_finding_id(findings: list[dict]) -> str:
    """다음 지적 번호 F-0001 ..."""
    n = max([int(f["id"].split("-")[1]) for f in findings] or [0]) + 1
    return f"F-{n:04d}"


def by_item(findings: list[dict]) -> dict:
    """체크리스트 항목 하나당 지적은 하나만. 중복 판단 기준이 item_id 임"""
    return {f["item_id"]: f for f in findings}
