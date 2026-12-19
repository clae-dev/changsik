"""점검 메모 쓰는 곳 (md). 비서가 내놓는 결과물이 이거 하나

한 번에 읽히게 짧게: 예상 점수 범위, 빠진 것 최대 N개, 나머지는 숫자만
"""
import json
from datetime import datetime

from . import paths, store, review, memo_html


def _scores_path(contest):
    """예상 점수 범위 이력 파일"""
    return paths.state_dir(contest) / "scores.json"


def last_score(contest):
    """바로 전 버전 점수 범위 (메모에 '이전 v1: ...' 적으려고)"""
    p = _scores_path(contest)
    hist = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    return hist[-1] if hist else None


def push_score(contest, ver, rng):
    """이번 버전 점수 범위 이력에 추가"""
    p = _scores_path(contest)
    hist = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    hist.append({"ver": ver, "range": rng, "at": store.now()})
    p.write_text(json.dumps(hist, ensure_ascii=False), encoding="utf-8")


def write(contest: str, session: dict, picks: list[dict]) -> str:
    """점검 메모 한 장 씀 (md + 같은 내용 html). picks 는 메인 에이전트가 고른 지적들"""
    ver = session.get("version", 1)
    res = session["review"]
    cl = res["checklist"]
    fmap = {f["id"]: f for f in store.load_findings(contest)}
    # 점수 범위는 공고에 배점이 있을 때만 나옴 (없으면 None → 메모에서 그 줄 뺌)
    rng = review.score_range(list(cl.values()), session.get("assess", {}))
    total = sum(i.get("points") or 0 for i in cl.values() if i["kind"] == "심사")
    prev = last_score(contest)
    when = datetime.now().strftime("%m/%d %H:%M")

    L = [f"# 점검 메모 · {contest} · 제출물 v{ver} · {when}", ""]
    if rng:
        s = f"예상 점수 범위: {rng[0]}~{rng[1]} / {total}"
        if prev and prev.get("range"):
            s += f"  (이전 v{prev['ver']}: {prev['range'][0]}~{prev['range'][1]})"
        L += [s, ""]
    L += [f"## 빠진 것 ({len(picks)})", ""]
    html_items = []
    for n, p in enumerate(picks, 1):
        f = fmap[p["finding_id"]]
        it = cl.get(f["item_id"], {})
        tag = f'{it.get("title")} {it.get("points") or ""}'.strip()
        # 눈에 띄어야 하는 사정 두 가지만 꼬리표로
        flags = []
        if f["id"] in res.get("reopened", []):
            flags.append("고쳤다가 다시 빠짐")
        if f.get("past_pattern"):
            flags.append("지난 대회에서도 빠짐")
        flag = f"  ({', '.join(flags)})" if flags else ""
        # html 판에도 같은 내용 넣으려고 모아둠
        html_items.append({"id": f["id"], "title": it.get("title", ""), "points": it.get("points"), "flags": flags,
                           "message": p["message"], "quote": it.get("quote", ""), "fix": f.get("fix", "")})
        L.append(f"{n}. [{tag}] {p['message']}{flag}")
        L.append(f'   근거: "{it.get("quote")}"')
        if f.get("fix"):
            L.append(f"   고칠 곳: {f['fix']}")
        # 거절 명령을 메모에 같이 적어둠. 복사해서 바로 치면 됨
        L.append(f"   ({f['id']} · 거절하려면 `python -m changsik reject {contest} {f['id']} \"이유\"`)")
        L.append("")
    told = {p["finding_id"] for p in picks}
    c = review.counts(store.load_findings(contest))
    # 이 메모에 적은 것 빼고 남은 것. 이미 말한 건 또 안 적고 숫자로만
    rest = c["open_told"] + c["open_untold"] - len(told)
    L.append(f"그 밖에 남은 항목 {rest}개 (이미 알린 것 {c['open_told']}개) · 해결 {c['resolved']}개 · 거절 {c['rejected']}개")
    L += ["", "> 예상 점수는 체크리스트 대비 추정 범위다. 실제 점수가 아니다."]

    d = paths.contest_dir(contest) / paths.MEMO_DIR
    d.mkdir(parents=True, exist_ok=True)
    # 파일 이름에 시각 붙임. 같은 버전에서 메모가 두 번 나올 수 있어서 (공고 변경 때)
    out = d / f"memo_v{ver}_{datetime.now():%m%d_%H%M%S}.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    # 같은 내용 HTML 한 장도 (영상 · 설명서용)
    out.with_suffix(".html").write_text(memo_html.render({
        "contest": contest, "ver": ver, "when": when, "range": rng, "total": total, "prev": prev,
        "items": html_items,
        "counts": {"rest": rest, "told": c["open_told"], "resolved": c["resolved"], "rejected": c["rejected"]},
    }), encoding="utf-8")
    push_score(contest, ver, rng)
    return str(out.relative_to(paths.HOME).as_posix())
