"""지난 대회 이력으로 '내가 자주 빠뜨리는 것' 뽑는 곳

profile/history/<대회>/원본/ 에 그때 공고(심사표)랑 그때 낸 제출물을 넣어두고
  python -m changsik history
돌리면 대회마다 창식이가 그때 제출물을 다시 점검해 보고,
여러 대회에서 같이 빠진 걸 묶어 profile/history/patterns.yaml 로 저장함

원본은 팀 작업물이라 저장소에 안 올림. 올라가는 건 빠진 항목 요약(summary.json)이랑 패턴뿐
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from . import paths, term
from .model import get_model

HIST = paths.PROFILE / "history"


def _review_one(name: str, src: Path) -> dict:
    """임시 폴더에서 공고 → 제출물 순서로 한 번 돌려보고 빠진 항목만 가져옴"""
    tmp = Path(tempfile.mkdtemp(prefix=f"changsik_{name}_"))
    dst = tmp / "contests" / name
    # 공고 먼저 넣고 훑기 → 체크리스트, 그 다음 제출물 넣고 훑기 → 점검
    shutil.copytree(src / "공고", dst / "공고")
    env = {**os.environ, "CHANGSIK_HOME": str(tmp), "NO_COLOR": "1"}
    run = lambda: subprocess.run([sys.executable, "-m", "changsik", "scan", name], env=env,
                                 cwd=paths.ROOT, check=True)
    run()
    shutil.copytree(src / "제출물", dst / "제출물")
    run()
    state = dst / "state"
    cl = {i["id"]: i for i in json.loads((state / "checklist.json").read_text(encoding="utf-8"))["items"]}
    fs = json.loads((state / "findings.json").read_text(encoding="utf-8"))
    # 제출물 파일 유무 · 마감 시각은 뺌. 이력 폴더엔 글자로 읽을 수 있는 문서만 넣어서
    # (코드 zip, 영상은 그때 냈어도 여기엔 없음) '파일 없음'이 가짜로 잡힘
    skip = ("제출물", "마감")
    missing = [{"item": cl[f["item_id"]]["title"], "kind": cl[f["item_id"]]["kind"],
                "points": cl[f["item_id"]].get("points"), "level": f.get("level"), "why": f.get("why")}
               for f in fs if f["status"] == "open" and f["item_id"] in cl and cl[f["item_id"]]["kind"] not in skip]
    return {"contest": name, "checklist_size": len(cl), "missing": missing}


class Pattern(BaseModel):
    """여러 대회에서 같이 빠진 습관 하나"""
    name: str = Field(description="짧은 이름. 예: 정량 근거 없음")
    keywords: list[str] = Field(description="새 대회 체크리스트 항목에서 이 패턴을 알아볼 짧은 낱말 3~6개")
    seen_in: list[str] = Field(description="이 패턴이 나온 대회 이름들 (2개 이상)")
    examples: list[str] = Field(description="대회마다 실제로 빠졌던 항목 이름")


class Patterns(BaseModel):
    """모델한테 받을 모양 (패턴 목록)"""
    patterns: list[Pattern]


def _find_patterns(summaries: list[dict]) -> list[dict]:
    """대회별 빠진 항목을 모델한테 한 번 보여주고 공통 습관만 묶게 함. 결과는 코드로 한 번 더 거름"""
    llm = get_model().with_structured_output(Patterns)
    prompt = ("아래는 한 사람이 지난 공모전들에서 심사표 대비 빠뜨렸던 항목들이다.\n"
              "두 개 이상의 대회에서 공통으로 나타난 빠짐 습관만 패턴으로 묶어라. 한 대회에만 있는 건 버린다.\n"
              "대회 분야(제조 AI, 무역, 여행)와 상관없이 통하는 습관이어야 한다. 예: 정량 근거, 재현 절차, 한계 설명.\n"
              "없는 패턴을 지어내지 마라. 최대 5개.\n\n" + json.dumps(summaries, ensure_ascii=False, indent=1))
    res = llm.invoke(prompt)
    names = {s["contest"] for s in summaries}
    # 대회 이름 지어내면 안 되니까 실제 대회 이름만 남기고, 2곳 미만이면 버림
    out = []
    for p in res.patterns:
        d = p.model_dump()
        d["seen_in"] = [c for c in d["seen_in"] if c in names]
        if len(d["seen_in"]) >= 2:
            out.append(d)
    return out


def build():
    """이력 폴더의 대회를 하나씩 다시 점검하고 패턴까지 뽑음"""
    summaries = []
    for d in sorted(HIST.iterdir()):
        src = d / "원본"
        if not src.exists():
            continue
        term.info(f"지난 대회 다시 점검: {d.name}")
        s = _review_one(d.name, src)
        (d / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        term.info(f"  빠진 항목 {len(s['missing'])}개 / 체크리스트 {s['checklist_size']}개")
        summaries.append(s)
    return save_patterns(summaries)


def rebuild_patterns():
    """다시 점검은 안 하고 summary.json 들로 패턴만 다시 뽑기"""
    sums = []
    for d in sorted(HIST.iterdir()):
        f = d / "summary.json"
        if f.exists():
            s = json.loads(f.read_text(encoding="utf-8"))
            s["missing"] = [m for m in s["missing"] if m["kind"] not in ("제출물", "마감")]
            f.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            sums.append(s)
    return save_patterns(sums)


def save_patterns(summaries):
    """패턴 뽑아서 patterns.yaml 로 저장"""
    pats = _find_patterns(summaries)
    (HIST / "patterns.yaml").write_text(
        yaml.safe_dump({"patterns": pats}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for p in pats:
        term.info(f"패턴: {p['name']}  ({', '.join(p['seen_in'])})")
    return pats


def load_patterns() -> list[dict]:
    """저장해둔 패턴 읽기. 없으면 빈 목록"""
    p = HIST / "patterns.yaml"
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("patterns", []) if p.exists() else []
