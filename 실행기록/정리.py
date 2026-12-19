"""실행 기록(log.jsonl)을 사람이 읽는 표로 정리

  python 실행기록/정리.py        → 실행기록/README.md

log.jsonl · 터미널출력.txt · 메모/ 는 전체 흐름 재생을 한 번 돌리고 그대로 복사해 둔 것
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
recs = [json.loads(l) for l in (HERE / "log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
NAME = {"checklist": "체크리스트 만듦", "memo": "점검 메모 남김", "silent": "침묵", "briefing": "마감 브리핑",
        "rejected": "거절 반영", "denied": "문의 거부 반영", "error": "오류 (다시 시도)"}


def ev(r):
    e = r.get("event", {})
    if e.get("kind") == "E4":
        return "E4 마감 24시간 전 (시계)"
    return f"{e.get('kind', '')} {e.get('path', '')}"


L = ["# 실행 기록", "",
     f"`python -m changsik replay examples/replay_00_full.json` 한 번 돌린 기록 그대로임 ({recs[0]['at'][:10]}).",
     "원본은 `log.jsonl`, 화면에 찍힌 건 `터미널출력.txt`, 그때 나온 점검 메모는 `메모/`.",
     "trace 주소는 LangSmith 로그인해야 열림.", "",
     "| # | 단계 | 입력 이벤트 | 사전 차단 | 최종 결정 | 말한 것 | 도구 호출 | 토큰(in/out) | trace |",
     "|---:|---:|---|---|---|---|---|---:|---|"]
for n, r in enumerate(recs, 1):
    tc, t, said = r.get("tool_calls") or [], r.get("tokens") or {}, r.get("said") or []
    trace = f"[{r['trace_id'][:8]}]({r['trace_url']})" if r.get("trace_url") else "-"
    L.append(f"| {n} | {r.get('step', '')} | {ev(r)} | {r.get('prefilter', '-')} | {NAME.get(r.get('decision'), r.get('decision'))} "
             f"| {', '.join(said) if said else '-'} | {' → '.join(tc) if tc else '모델 안 부름'} "
             f"| {str(t.get('in')) + ' / ' + str(t.get('out')) if t else '-'} | {trace} |")
L += ["", "## 건별로 보면", ""]
LABEL = [("reason", "이유"), ("answer", "에이전트 답"), ("resolved_now", "이번에 해결된 것 (말 안 함)"), ("candidates", "말할 후보"),
         ("said", "실제로 말한 것"), ("diff", "공고 차이"), ("pending", "승인 대기"), ("fallback_question", "코드가 대신 올린 문의"),
         ("memo_path", "메모 파일"), ("tail", "남은 상태")]
for n, r in enumerate(recs, 1):
    L += [f"### {n}. {ev(r)} → {NAME.get(r.get('decision'), r.get('decision'))}", ""]
    for k, lab in LABEL:
        v = r.get(k)
        if v in (None, "", [], {}):
            continue
        L.append(f"- {lab}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
        if k == "said":
            L += ["  - " + x for x in r.get("said_lines", [])]
    L.append("")
(HERE / "README.md").write_text("\n".join(L), encoding="utf-8")
print(len(recs), "건 정리")
