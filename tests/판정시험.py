"""채점가가 글에 없는 걸 있다고 하지 않는지, 돌릴 때마다 같은 답을 내는지 봄

  python tests/판정시험.py [횟수]     기본 5번

예제 설명서 v1 (세 문단짜리 초안) 을 같은 심사표로 여러 번 점검시킴.
정답은 사람 느낌으로 안 정하고 낱말 검색으로 정함: 항목의 핵심 낱말이 초안에 하나도 없으면
그 항목은 '빠짐' 이 나와야 맞음. 낱말이 일부라도 있는 항목은 맞다 틀리다를 안 따지고 판정만 적어둠.
심사표는 tests/판정시험_자료/심사표_고정.json 으로 고정 (돌릴 때마다 항목이 달라지면 비교가 안 되니까).
결과는 tests/판정시험_자료/결과.md
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "tests" / "판정시험_자료"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5

# 항목마다 핵심 낱말. 초안에 이 중 하나도 없으면 '글에 없는 항목' 으로 침
WORDS = {
    "C-01": ["수고", "혼자", "결과물", "알려준다"],
    "C-02": ["중복", "개입", "변화"],
    "C-03": ["조회", "재현", "체크리스트"],
    "C-04": ["개인화", "선호", "이력", "목표"],
    "C-05": ["추적", "근거", "거절", "취소"],
    "C-06": ["대상", "선호", "혼자"],
    "C-07": ["이벤트", "폴더에 넣", "저장할 때"],
    "C-08": ["Deep Agents", "에이전트", "도구"],
    "C-09": ["결과물", "알려준다"],
    "C-10": ["침묵", "승인"],
    "C-11": ["기록", "trace", "LangSmith", "도구 호출"],
    "C-12": ["작품명", "팀명", "해결하는 문제", "사용 전"],
    "C-13": ["영상"],
    "C-14": ["저장소", "커밋", "README", "실행 방법"],
    "C-15": ["실행 기록", "기록"],
    "C-16": ["수행 단계", "한계", "기존 자산"],
}

draft = (ROOT / "examples" / "langchain" / "설명서_v1.md").read_text(encoding="utf-8")
items = {it["id"]: it["title"] for it in json.loads((D / "심사표_고정.json").read_text(encoding="utf-8"))["items"]
         if it["id"] in WORDS}
absent = sorted(k for k in items if not any(w in draft for w in WORDS[k]))   # 낱말이 하나도 없는 항목
partial = sorted(set(items) - set(absent))

ev = [{"do": "copy", "contest": "langchain-hackathon", "from": "langchain/설명서_v1.md", "to": "제출물/설명서.md"}]
runs = []
for i in range(N):
    home = Path(tempfile.mkdtemp(prefix="changsik_judge_"))
    # 공고는 이미 본 걸로 해두고 고정 심사표를 넣어둠. 그래야 설명서 점검만 돎
    shutil.copytree(D / "_home" / "대회", home / "contests")
    shutil.copy(D / "심사표_고정.json", home / "contests" / "langchain-hackathon" / "state" / "checklist.json")
    rp = ROOT / "examples" / f"_judge_{i}.json"
    rp.write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    try:
        subprocess.run([sys.executable, "-m", "changsik", "replay", str(rp)], cwd=ROOT, check=True,
                       env={**os.environ, "CHANGSIK_HOME": str(home), "NO_COLOR": "1", "PYTHONUTF8": "1"},
                       stdout=subprocess.DEVNULL)
    finally:
        rp.unlink()
    rec = [json.loads(l) for l in (home / "runs" / "log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()][-1]
    runs.append(rec.get("assess") or {})
    print(f"{i + 1}/{N} 판정 {len(runs[-1])}개")
    shutil.rmtree(home, ignore_errors=True)

ids = sorted(items)
tot = len(ids) * N
filled = sum(r.get(k) == "채움" for r in runs for k in ids)            # 없는 걸 있다고 한 횟수 (초안이라 채움이 나오면 안 됨)
miss_ok = sum(r.get(k) == "빠짐" for r in runs for k in absent)
# 반복 일관성: 항목마다 제일 많이 나온 판정이랑 같은 횟수
same = sum(max([r.get(k) for r in runs].count(v) for v in {r.get(k) for r in runs}) for k in ids)
L = ["# 판정 시험 결과", "",
     f"예제 설명서 v1 (세 문단짜리 초안) 을 같은 심사표로 {N}번 점검시킨 것. `python tests/판정시험.py` 로 다시 돌릴 수 있음.", "",
     "| 본 것 | 결과 |", "|---|---:|",
     f"| 없는 걸 있다고 함 ('채움' 판정) | {filled} / {tot} |",
     f"| 핵심 낱말이 초안에 하나도 없는 항목 {len(absent)}개를 '빠짐' 으로 잡음 | {miss_ok} / {len(absent) * N} |",
     f"| 돌릴 때마다 같은 판정 | {same} / {tot} |", "",
     "정답은 낱말 검색으로 정함. 사람이 단 정답이랑 비교한 게 아니라서 '사람 판정과 일치율' 은 아님.",
     f"낱말이 일부 있는 항목 {len(partial)}개는 맞다 틀리다를 안 따지고 판정만 적음.", "",
     "| 번호 | 항목 | 초안에 낱말 | " + " | ".join(f"{i + 1}회" for i in range(N)) + " |",
     "|---|---|---|" + "---|" * N]
for k in ids:
    L.append(f"| {k} | {items[k]} | {'없음' if k in absent else '일부 있음'} | " + " | ".join(r.get(k) or "-" for r in runs) + " |")
(D / "결과.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
(D / "결과.json").write_text(json.dumps({"n": N, "absent": absent, "runs": runs, "filled": [filled, tot],
                                        "miss_ok": [miss_ok, len(absent) * N], "same": [same, tot]}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"채움 {filled}/{tot} · 없는 항목 빠짐 {miss_ok}/{len(absent) * N} · 같은 판정 {same}/{tot}")
