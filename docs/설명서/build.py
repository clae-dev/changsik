"""설명서 10쪽 만드는 곳 (HTML → PDF)

  python docs/설명서/build.py        ← playwright 깔린 파이썬으로 돌림

숫자는 손으로 안 적고 파일에서 읽어옴. 시험표 다시 돌리면 설명서 숫자도 같이 바뀜
  - tests/결과_*.json        시험표 결과 (여러 번 돌린 것 전부)
  - 실행기록/log.jsonl       전체 흐름 재생 기록
  - 실행기록/터미널출력.txt   그때 화면에 찍힌 것
  - 실행기록/메모/*.html      그때 나온 점검 메모 (화면 캡처해서 넣음)
"""
import glob
import html
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
e = html.escape

# ---------- 자료 읽기 ----------
runs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in sorted(glob.glob(str(ROOT / "tests" / "결과_*.json")))]
N = len(runs)
passed = [r["passed"] for r in runs]
total = runs[0]["total"]
base_rep = [r["baseline"]["repeats"] for r in runs if r.get("baseline")]
agent_rep = [r["agent_repeats"] for r in runs]
tok = round(sum(r["tokens_total"] for r in runs) / max(1, sum(r["model_runs"] for r in runs)))
blocked = runs[0]["blocked_without_model"]
# 사례별로 몇 번 통과했는지
case_pass = {}
for r in runs:
    for c in r["cases"]:
        d = case_pass.setdefault(c["id"], {"name": c["name"], "ok": 0})
        d["ok"] += 1 if c["ok"] else 0
# 고치기 전에 돌린 결과. 실패가 나왔던 걸 숨기지 않고 같이 적으려고 따로 읽음
# 판정 시험 (tests/판정시험.py) 결과. 초안을 여러 번 점검시켜서 없는 걸 있다고 하는지 본 것
J = json.loads((ROOT / "tests" / "판정시험_자료" / "결과.json").read_text(encoding="utf-8"))
# 내가 직접 단 판정이랑 비교한 것 (tests/정답표/)
H = json.loads((ROOT / "tests" / "정답표" / "일치.json").read_text(encoding="utf-8"))
pre = [json.loads(Path(p).read_text(encoding="utf-8")) for p in sorted(glob.glob(str(ROOT / "tests" / "수정전" / "결과_*.json")))]
pre_pass, pre_total = sum(r["passed"] for r in pre), sum(r["total"] for r in pre)
log = [json.loads(l) for l in (ROOT / "실행기록" / "log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
term_lines = (ROOT / "실행기록" / "터미널출력.txt").read_text(encoding="utf-8").splitlines()


def rng(xs):
    """[13, 13, 12] → '12~13', 다 같으면 '13'"""
    return str(xs[0]) if len(set(xs)) == 1 else f"{min(xs)}~{max(xs)}"


def cut(ln, width):
    """터미널 한 줄을 폭에 맞게 자름. 한글은 두 칸으로 셈"""
    w, out = 0, ""
    for ch in ln:
        w += 2 if ord(ch) > 0x2E7F else 1
        if w > width:
            return out + "…"
        out += ch
    return out


def term(a, b, skip=()):
    """터미널 출력에서 [a/13] 단계부터 [b/13] 단계 끝까지 잘라옴. 말한 줄은 주황, 침묵은 회색

    skip 에 넣은 단계는 '…' 한 줄로 줄임 (쪽에 다 안 들어가서)
    """
    out, on = [], False
    for ln in term_lines:
        if ln.startswith("["):
            n = int(ln[1:ln.index("/")])
            on = a <= n <= b
            if on and n in skip:
                out.append(f'<div class="st">{e(ln)}</div><div class="mute">  … (지적 3개, 3쪽 표의 v2 줄)</div>')
                on = False
        if not on:
            continue
        cls = "say" if "▶" in ln or ln.strip().startswith("- F-") else "mute" if "침묵" in ln or ln.startswith("·") else "st" if ln.startswith("[") else ""
        ln = cut(ln, 118)
        out.append(f'<div class="{cls}">{e(ln)}</div>')
    return '<div class="term">' + "".join(out) + "</div>"


def page(n, kicker, title, body, lead=""):
    lead = f'<p class="lead">{lead}</p>' if lead else ""
    return f"""<section class="page"><div class="kick">{kicker}</div><h1>{title}</h1>{lead}
{body}<div class="foot"><span>창식이 · 심사표 점검 비서</span><span>{n} / 10</span></div></section>"""


def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


# ---------- 쪽별 내용 ----------
P = []

# 1 표지
P.append(f"""<section class="page cover">
<div class="kick">2026 LangChain Personal Agent Hackathon · 설명서</div>
<img class="cimg" src="cover.jpg"><div class="ctitle">창식이</div>
<div class="csub">심사표 점검 비서</div>
<p class="cone">공고를 심사표로 바꾸고, 제출물이 바뀔 때마다<br><b>빠진 것만</b> 짚는다. 고친 건 말하지 않는다.</p>
<div class="cnum">
  <div><b>{sum(passed)}<small> / {N * total}</small></b><span>정답을 정해 둔 시험 {total}건을<br>{N}회 돌려 기대대로 동작</span></div>
  <div><b class="o">{rng(agent_rep)} 대 {rng(base_rep)}</b><span>같은 지적을 반복한 횟수<br>창식이 대 매번 통째로 질문</span></div>
  <div><b>{blocked}번</b><span>모델을 부르지 않고 침묵<br>(내용이 같은 저장)</span></div>
</div>
<div class="creq"><h2>공고가 요구한 것 → 이 설명서 어디에 있나</h2>
{table(["요구", "창식이에서는", "쪽"], [
["사용자", "공모전에 혼자 나가는 개발자. 목표 · 선호 · 지난 대회 이력을 파일에 적어 둔다", "4 · 8"],
["입력", "공고 도착, 제출물 새 버전, 공고 변경, 마감 24시간 전", "4"],
["판단", "Deep Agents 메인 하나와 하위 에이전트 둘. 인용 대조와 반복 금지는 코드가 맡는다", "6 · 7"],
["결과", "점검 메모 한 장. 빠진 것, 공고 원문 근거, 고칠 곳", "5"],
["통제", "바뀐 게 없으면 침묵한다. 주최 측 문의는 초안만 만들고 승인을 기다린다", "9"],
["기록", f"실행 {len(log)}건 기록과 LangSmith trace, 실행별 토큰", "9 · 10"]], "t rq")}</div>
<div class="cmeta"><div><span>작품 · 팀</span>창식이 · 아기창식</div><div><span>대상 사용자</span>공모전에 혼자 나가는 개발자</div><div><span>모델 · 틀</span>claude-haiku-5-5 · Deep Agents</div><div><span>저장소</span>github.com/clae-dev/changsik</div></div>
<div class="foot"><span>창식이 · 심사표 점검 비서</span><span>1 / 10</span></div></section>""")

# 2 문제
P.append(page(2, "해결하는 문제", "혼자 나가면, 심사위원 눈으로 봐 줄 사람이 없다",
f"""<div class="two">
<div><h2>누구의 어떤 수고인가</h2>
<p>공모전에 혼자 나가는 개발자는 공고 해석, 심사 기준 파악, 제출물 점검을 전부 혼자 한다. 만드는 데 시간을 다 쓰고, 제출 직전에야 심사표와 대조한다. 그때 꼭 하나씩 빠져 있다.</p>
<p>빠지는 것은 기능이 아니라 <b>증거</b>다. 만들어 놓고도 설명서에 실행 화면을 안 넣거나, 수치 없이 "잘 된다"고만 쓴다.</p></div>
<div><h2>지난 대회 3건을 다시 점검해 보니</h2>
<p>창식이로 예전 제출물을 그때 심사표에 다시 대 봤다. 두 대회 이상에서 같이 빠진 습관이 4개 나왔다.</p>
{table(["자주 빠뜨린 것", "나온 대회"], [["정량 근거 없음", "SVC 하나투어 · 청년 AI무역"], ["증빙 파일 누락", "KAMP · SVC 하나투어 · 청년 AI무역"], ["출처 · 근거 표기 부족", "청년 AI무역 · SVC 하나투어"], ["주장과 판단 연결 누락", "청년 AI무역 · KAMP"]], "t")}</div></div>
<h2>왜 기존 방법으로는 안 되는가</h2>
{table(["지금 하는 방법", "막히는 곳"], [
["제출 직전에 직접 대조", "시간이 없을 때 하는 일이라 대충 본다. 내가 쓴 글이라 빠진 게 안 보인다"],
["ChatGPT에 공고와 파일을 올려 질문", "버전이 바뀔 때마다 다시 올리고 다시 설명한다. 이미 고친 것, 이미 들은 것을 또 지적한다"],
["팀원 · 멘토에게 검토 부탁", "혼자 나가면 없다. 있어도 버전마다 부탁하기 어렵다"]], "t")}
<p class="key">필요한 것은 더 똑똑한 답이 아니라, <b>내가 뭘 이미 들었고 뭘 고쳤는지 기억하는 점검자</b>다.</p>"""))

# 3쪽에 넣을 버전별 요약. 전체 흐름 재생 기록에서 그대로 가져옴
def titles(r):
    return " · ".join(x[x.index("[") + 1:x.index("]")] for x in r.get("said_lines", []))


e2 = [r for r in log if r["event"].get("kind") == "E2"]
ver_rows = []
for r in e2:
    extra = []
    if r.get("resolved_now"):
        extra.append(f"고친 {len(r['resolved_now'])}건은 말하지 않음")
    if any(x["decision"] == "rejected" and x["step"] < r["step"] for x in log):
        extra.append("거절한 1건은 제외")
    ver_rows.append([f"설명서 v{r['version']}", f"지적 {len(r['said'])}개: {e(titles(r))}" + (f"<br><span class='sub'>{' · '.join(extra)}</span>" if extra else "")])
ver_rows.insert(1, ["v1 다시 저장", "<span class='mute'>침묵 (내용이 그대로라 모델을 부르지 않음)</span>"])

# 3 사용 전후
bv = runs[0]["baseline"]["per_version"] if runs[0].get("baseline") else []
P.append(page(3, "사용 전후", "전에는 매번 다시 물었다. 이제는 저장만 한다",
f"""<div class="ba">
<div class="b"><div class="tag">전</div><h2>매번 통째로 질문</h2>
<p>공고와 설명서를 대화창에 올리고 빠진 것을 묻는다. 고치고 나면 처음부터 다시 한다.</p>
<p class="m">버전 3개에서 같은 지적이 <b>{rng(base_rep)}번</b> 되풀이됐다.</p></div>
<div class="a"><div class="tag">후</div><h2>창식이</h2>
<p>공고는 한 번만 넣는다. 설명서를 평소처럼 저장하면, 빠진 것이 있을 때만 메모가 나온다.</p>
<p class="m">같은 버전 3개에서 반복은 <b>{rng(agent_rep)}번</b>이다.</p></div></div>
<h2>버전마다 창식이가 실제로 한 말</h2>
{table(["저장한 것", "창식이가 한 일"], ver_rows, "t")}
<h2>같은 설명서 v1 → v2 → v3 를 양쪽에 넣은 결과</h2>
{table(["", "창식이", "매번 통째로 질문"], [
["같은 지적 반복", f"<b>{rng(agent_rep)}번</b>", f"<b>{rng(base_rep)}번</b>"],
["내용이 그대로인 저장", "모델을 부르지 않고 침묵", "다시 올리면 다시 전부 답함"],
["고친 항목", "해결로 기록, 말하지 않음", "기억이 없어 구분하지 못함"]], "t c3")}
<p class="note">비교군은 같은 모델에 공고, 체크리스트, 설명서를 매번 통째로 주고 "빠진 것 최대 3개"를 물은 것이다. {N}회 실행. 거절한 지적을 다시 말한 횟수는 양쪽 모두 0이었다. 버전별 표는 전체 흐름 재생 기록이다. 재현: <code>python -m changsik report</code></p>"""))

# 4 사용법
P.append(page(4, "사용자와 입력", "폴더에 저장하면, 그게 입력이다",
f"""<div class="two"><div><h2>사용자 정의 (profile/profile.yaml)</h2>
{table(["", ""], [["대상", "공모전에 혼자 나가는 개발자"], ["목표", "제출 전에 심사표 기준으로 빠진 증거를 없앤다"], ["선호", "지적은 한 번에 3개까지, 고친 건 말하지 않는다"], ["이력", "지난 대회 3건에서 뽑은 '자주 빠뜨리는 것' 4개"]], "t kv")}</div>
<div><h2>대회 폴더 하나</h2>
<pre class="tree">contests/langchain-hackathon/
  공고/     ← 공고문, 심사 기준
  제출물/   ← 설명서, 발표 자료
  메모/     → 점검 메모가 생기는 곳
  state/    → 체크리스트, 지적 기록</pre></div></div>
<h2>입력 이벤트 네 가지</h2>
{table(["이벤트", "언제", "하는 일", "모델"], [
["E1 공고 도착", "공고 폴더에 첫 파일", "심사표 체크리스트를 만든다. 항목마다 공고 원문 인용", "사용"],
["E2 제출물 새 버전", "제출물 파일 추가 · 변경", "폴더를 통째로 점검하고, 아직 말하지 않은 빠진 것만 메모", "사용"],
["E3 공고 변경", "공고 새 사본", "새로 생긴 기준만 골라 제출물에 대 본다", "사용"],
["E4 마감 24시간 전", "시계", "남은 필수 항목을 한 번만 다시 알린다", "미사용"]], "t ev")}
<h2>모델을 부르기 전에 코드가 먼저 거른다</h2>
<div class="flow"><span>파일 저장</span><i>→</i><span>공백을 뺀 내용의 해시 비교</span><i>→</i><span class="g">같으면 침묵<small>모델 미사용</small></span><i>/</i><span class="o">다르면 에이전트 호출</span></div>
<p class="note">읽는 형식: pdf · pptx · docx · md · txt · html. 띄어쓰기만 바뀐 저장, 이름만 다른 사본은 여기서 끝난다. 실제 파일 감시(<code>watch</code>)와 기록해 둔 이벤트 재생(<code>replay</code>) 모두 같은 길을 탄다.</p>"""))

# 5쪽: 메모가 그림으로만 들어가 있으면 글자로 읽는 쪽(창식이 포함)은 내용을 못 봄
# 내 제출물을 창식이로 돌렸더니 이걸 짚어서, 메모 첫 지적을 글자로도 같이 넣음
_md = sorted((ROOT / "실행기록" / "메모").glob("memo_v2_*.md"))[0].read_text(encoding="utf-8").splitlines()
_i = next(i for i, l in enumerate(_md) if l.startswith("1. "))
memo_txt = "<br>".join(e(l.strip()) for l in _md[_i:_i + 3] if l.strip())

_v2 = (ROOT / "examples" / "langchain" / "설명서_v2.md").read_text(encoding="utf-8").splitlines()
v2_heads = " · ".join(l[3:].strip() for l in _v2 if l.startswith("## "))
_j = next(i for i, l in enumerate(_v2) if l.startswith("## 해결하는 문제"))
v2_txt = "<br>".join(e(l) for l in _v2[_j:_j + 3] if l.strip())

# 5 결과물
P.append(page(5, "결과물", "점검 메모 한 장. 빠진 것, 근거, 고칠 곳",
f"""<div class="shot"><img src="memo.png"><div class="cap">
<div><b>1</b>예상 점수는 <b>범위</b>로만 낸다. 공고에 배점이 없으면 이 줄 자체가 없다</div>
<div><b>2</b>한 번에 최대 3개 (선호에서 바꿈). 필수 조건과 배점 큰 항목이 먼저</div>
<div><b>3</b>지적마다 <b>공고 원문 인용</b>. 인용이 공고에 실제로 있는지 코드가 대조한다</div>
<div><b>4</b>고칠 곳은 위치만 짚는다. 대신 써 주지 않는다</div>
<div><b>5</b>이미 알린 것, 해결, 거절은 숫자로만. 다시 적지 않는다</div>
<div class="inp"><span>입력 · 그때 저장한 설명서 v2</span>{v2_txt}<br>…<em>적혀 있던 장: {e(v2_heads)}</em></div>
</div></div>
<p class="note">전체 흐름 재생에서 설명서 v2를 저장했을 때 실제로 나온 메모다 (실행기록/메모/). 같은 내용이 md 파일로도 남는다.</p>
<div class="mtxt"><span>메모 원문 (첫 지적, 글자 그대로)</span>{memo_txt}</div>"""))

_r5 = next(r for r in log if r["step"] == 5)
call_order = " → ".join(_r5["tool_calls"])

# 6 판단
P.append(page(6, "판단 · Deep Agents", "판정은 에이전트가, 말할지 말지는 코드가 정한다",
f"""<div class="tight"><div class="arch">
<div class="col"><div class="box main">메인 에이전트<small>create_deep_agent</small></div>
<div class="tools">read_checklist · read_findings · read_profile<br>write_memo · request_post_question</div></div>
<div class="arrow">task →</div>
<div class="col subs"><div class="box">기준정리가<small>공고 원문 → 체크리스트<br>read_notice · save_checklist</small></div>
<div class="box">채점가<small>제출물 × 체크리스트 → 채움 · 부족 · 빠짐<br>read_submission · save_assessment</small></div></div></div>
<h2>수행 단계 (제출물 새 버전이 들어왔을 때)</h2>
{table(["단계", "누가", "하는 일"], [
["1", "메인", "채점가에게 점검을 맡긴다 (task)"],
["2", "채점가", "체크리스트와 제출물 원문을 읽고 항목마다 판정과 증거 문장을 저장한다"],
["3", "코드", "증거 문장이 제출물에 실제로 있는지 대조한다. 없으면 '채움'을 '부족'으로 내린다"],
["4", "코드", "이전 지적 기록과 비교해 새 지적 · 해결 · 다시 빠짐을 정하고, 말할 후보를 순서대로 뽑는다"],
["5", "메인", "지적 기록과 내 선호를 읽고 후보 중에서 고른다. 고를 게 없으면 메모를 쓰지 않는다"]], "t st cp")}
<p class="note seq">실행 기록 4번에서 메인이 부른 순서: <code>{call_order}</code> (채점가 안쪽은 9쪽 trace)</p>
<h2>Deep Agents 에서 쓴 것과 안 쓴 것</h2>
{table(["기능", "어떻게 썼나", "이유"], [
["subagents", "기준정리가, 채점가 둘. 메인이 task 로 맡긴다", "공고 읽기와 채점을 나눴다. 메인은 원문을 읽는 도구가 없고 저장된 판정만 본다"],
["tools", "직접 만든 도구 10개. 메인 5 · 기준정리가 2 · 채점가 3", "저장 도구가 인용을 원문과 대조하고, 안 맞는 항목은 돌려보낸다"],
["안 쓴 것", "interrupt_on · memory · skills", "승인은 껐다 켜도 남아야 해서 파일로 둔다. 선호와 이력은 yaml 을 도구로 읽는다"]], "t cp f3")}
<h2>모델에 맡기지 않은 것</h2>
{table(["규칙", "이유"], [
["원문 인용 대조", "공고에 없는 기준, 제출물에 없는 증거를 지어내는 것을 막는다"],
["항목 번호 고정", "인용문이 같으면 같은 항목. 다시 뽑아도 '이미 말한 것'을 알아본다"],
["말할 후보 = 열려 있고 한 번도 말하지 않은 지적", "반복하지 않는다는 규칙이 실행마다 흔들리면 안 된다"],
["배점은 인용문이 있는 줄에 숫자가 있을 때만", "배점을 지어내지 않는다"]], "t cp")}</div>"""))

# 7 판단 정확성
rows7 = [[k, e(v["name"]), f'<b class="{"ok" if v["ok"] == N else "ng"}">{v["ok"]} / {N}</b>'] for k, v in case_pass.items()]
P.append(page(7, "판단 정확성", f"정답을 정해 둔 시험 {total}건, {N}회 실행",
f"""<p class="s">말해야 할 때 말하고, 침묵해야 할 때 침묵했는지를 본다. 빈 폴더에서 이벤트를 재생하고 실행 기록을 단계별로 기대 행동과 비교했다.</p>
{table(["번호", "사례 → 기대 행동", "통과"], rows7, "t ts")}
<div class="sum"><div><b>{sum(passed)} / {N * total}</b><span>{N}회 합계 (회차별 {rng(passed)} / {total})</span></div><div><b>{tok:,}</b><span>모델 실행 1회 평균 토큰</span></div><div><b>{blocked}번</b><span>회차마다 모델 없이 침묵</span></div></div>
<h2>처음에는 {pre_total}건 중 {pre_pass}건이었다</h2>
<p class="s">같은 시험을 {len(pre)}회 반복하니 실패가 {pre_total - pre_pass}건 나왔다. 원인을 찾아 코드로 막은 뒤의 결과가 위 표다.</p>
{table(["실패", "원인", "조치"], [
["T11 · T12 문의 초안 누락", "문의 제안을 에이전트 판단에만 맡김", "빠뜨리면 코드가 올린다"],
["T10 새 기준에 침묵", "점검 도중 체크리스트를 다시 만들어 항목 번호가 바뀜", "점검 중 잠금, 비슷한 인용문은 같은 항목으로 본다"]], "t fx")}
<p class="note">판정 자체는 따로 봤다. 세 문단짜리 초안을 {J["n"]}회 점검시켰을 때 없는 것을 있다고 한 판정은 {J["filled"][0]} / {J["filled"][1]}건, 핵심 낱말이 초안에 없는 항목을 빠짐으로 잡은 것은 {J["miss_ok"][0]} / {J["miss_ok"][1]}건, 반복해도 같은 판정은 {J["same"][0]} / {J["same"][1]}건이다. 내가 16개 항목에 직접 단 판정과는 {H["hit"][0]} / {H["hit"][1]}건이 같았다. 다른 {H["hit"][1] - H["hit"][0]}건은 전부 창식이가 나보다 엄하게 본 쪽이고, 너그럽게 본 것은 {H["loose"]}건이다. 재현은 <code>python -m changsik report</code>, <code>python tests/판정시험.py</code></p>"""))

# 8쪽 선호 변경 전후는 가장 최근 시험 회차의 T02(기본 선호) · T13(바꾼 선호) 결과를 그대로 씀
def said_of(cid):
    note = next(c["note"] for c in runs[-1]["cases"] if c["id"] == cid)
    return note.split("말함:")[-1].strip().replace(", ", " · ")


# 8 개인화
P.append(page(8, "개인화", "선호를 바꾸면 같은 입력에 다른 결과가 나온다",
f"""<h2>같은 공고, 같은 설명서 v1 (시험 T02 · T13)</h2>
<div class="ba pers">
<div class="b"><div class="tag">기본 선호</div><pre>max_findings: 3
focus: []</pre><p class="m">지적 3개: {e(said_of("T02"))}<br><small>필수 조건이 먼저 나온다</small></p></div>
<div class="a"><div class="tag">바꾼 선호</div><pre>max_findings: 1
focus: [개인화]</pre><p class="m">지적 1개: <b>{e(said_of("T13"))}</b><br><small>신경 쓴다고 한 항목이 맨 앞으로 온다</small></p></div></div>
<h2>세 가지가 행동을 바꾼다</h2>
{table(["", "어디에 적나", "달라지는 것"], [
["목표 · 선호", "profile/profile.yaml", "한 번에 듣는 지적 수, 먼저 듣고 싶은 항목"],
["이력", "profile/history/patterns.yaml", "지난 대회에서도 빠뜨린 종류의 항목이 앞으로 오고, 메모에 '지난 대회에서도 빠짐' 표시가 붙는다"],
["거절", "reject 명령", "그 지적은 그 대회에서 다시 나오지 않는다. 다음 후보가 대신 올라온다"]], "t")}
<h2>이력은 진짜 지난 대회에서 뽑았다</h2>
<p>KAMP 제조AI 경진대회, 청년 AI무역 경진대회, SVC 하나투어 AI 해커톤. 그때 공고와 그때 낸 제출물을 창식이가 다시 점검했고(<code>python -m changsik history</code>), 두 대회 이상에서 같이 빠진 것만 패턴으로 남겼다. 한 대회에만 나온 것은 버렸다.</p>
<p class="note">지난 대회 원본은 팀 작업물이라 저장소에 올리지 않았다. 올라간 것은 빠진 항목 요약과 패턴뿐이다. 이력 폴더에는 글자로 읽히는 문서만 넣었기 때문에 '증빙 파일 누락' 패턴은 실제보다 세게 잡혔을 수 있다.</p>"""))

# 9 통제 추적
kinds = {}
for r in log:
    kinds[r["decision"]] = kinds.get(r["decision"], 0) + 1
P.append(page(9, "통제 · 추적", "이유가 없으면 침묵하고, 밖으로 나가는 일은 묻는다",
f"""{term(4, 7, skip=(5,))}
<div class="two w64"><div><h2>이 화면에서 일어난 일</h2>
<ol class="tight"><li>같은 내용 다시 저장 → <b>침묵</b></li><li>v2 저장 → 새 지적 3개</li><li>지적 하나를 <b>거절</b></li><li>v3 저장 → 거절한 것은 빼고 3개</li></ol></div>
<div><h2>밖에 영향을 주는 행동</h2>
<p>주최 측 문의 글 하나뿐이다. 초안만 만들어 승인 대기로 두고, 게시는 사람이 한다. <b>거부하면 같은 문의를 다시 제안하지 않는다.</b></p></div></div>
<h2>실행 기록 {len(log)}건 (전체 흐름 재생 1회)</h2>
<div class="two tr"><div>{table(["최종 결정", "건수"], [
["점검 메모 남김", kinds.get("memo", 0)],
["체크리스트 만듦", kinds.get("checklist", 0)],
["침묵", kinds.get("silent", 0)],
["거절 · 거부 반영", kinds.get("rejected", 0) + kinds.get("denied", 0)],
["마감 브리핑", kinds.get("briefing", 0)]], "t rc")}</div>
<div class="trace"><img src="trace.png"><span>LangSmith trace 화면 (내 설명서 v2를 점검한 실행). 메인 → task → 채점가 순서와 단계마다 걸린 시간, 토큰이 남는다</span></div></div>
<p class="note">runs/log.jsonl 한 줄이 실행 한 번이다. 모델을 부른 실행은 LangSmith trace와 번호로 이어지고, 기록표의 trace 주소는 로그인 없이 열린다. 12건 전부 저장소 실행기록/ 폴더에 있고, 이 설명서 자체를 점검한 기록은 실행기록/내제출물점검/ 에 있다.</p>"""))

KIND = {"checklist": "체크리스트 만듦", "memo": "점검 메모 남김"}
tok_rows = [[str(i), f'{r["event"]["kind"]} {e(r["event"]["path"])}', KIND.get(r["decision"], r["decision"]),
             f'{len(r["tool_calls"])}회', f'{r["tokens"]["in"]:,}', f'{r["tokens"]["out"]:,}']
            for i, r in enumerate(log, 1) if r.get("tokens")]
_ti = sum(r["tokens"]["in"] for r in log if r.get("tokens")); _to = sum(r["tokens"]["out"] for r in log if r.get("tokens"))
tok_rows.append(["합계", f"모델을 부른 {len(tok_rows)}건", "", "", f"{_ti:,}", f"{_to:,}"])

# 10 재현 한계
P.append(page(10, "재현 · 범위 · 한계", "한 줄로 다시 돌려 볼 수 있다",
f"""<div class="tight"><pre class="cmd">git clone https://github.com/clae-dev/changsik && cd changsik
pip install -r requirements.txt          # 파이썬 3.12
copy .env.example .env                    # ANTHROPIC_API_KEY 채우기
python -m changsik replay examples/replay_00_full.json     # 전체 흐름 13단계
python -m changsik report                                  # 시험표 {total}건 + 비교군</pre>
<h2>실행별 토큰 (전체 흐름 재생 1회)</h2>
{table(["기록", "입력 이벤트", "최종 결정", "메인 도구 호출", "입력 토큰", "출력 토큰"], tok_rows, "t cp tk")}
<p class="note n2">나머지 {len(log) - len(tok_rows) + 1}건은 모델을 부르지 않아 0이다. 하위 에이전트가 쓴 토큰까지 합친 값이고, 번호는 실행기록/README.md 표의 번호다.</p>
<h2>기존 자산과 새로 만든 것</h2>
{table(["", ""], [
["기존 자산", "LangChain Deep Agents (create_deep_agent, 하위 에이전트 위임), LangSmith trace, pypdf"],
["새로 만든 것", "폴더 감시 · 이벤트 재생 · 사전 차단, 원문 인용 대조와 항목 번호 고정, 지적 기록과 침묵 · 반복 · 거절 규칙, 공고 변경 비교, 마감 브리핑, 문의 승인 흐름, 지난 대회 이력에서 패턴 뽑기, 시험표와 비교군, 점검 메모"]], "t kv cp w2")}
<h2>알려진 한계</h2>
{table(["한계", "지금 상태"], [
["판정 자체의 정확도", f"내가 단 판정과 {H['hit'][0]} / {H['hit'][1]}건 일치. 정답을 단 사람이 나 한 명이고 초안 하나뿐이다. 창식이 판정을 본 뒤에 적었다"],
["실행마다 흔들림", f"수정 전 시험에서 {pre_total}건 중 {pre_total - pre_pass}건이 실패했다. 같은 공고에서 체크리스트 항목 수가 18~21개로 달라졌다. 모델이 temperature를 받지 않아 코드 대조로 막았다"],
["읽지 못하는 것", "영상, 그림 속 글자. 영상은 대본 파일로 대신 넣어야 한다"],
["자동 게시", "하지 않는다. 승인한 문의는 outbox 폴더에 글로만 남는다"],
["예상 점수", "판정에 배점을 곱한 넓은 범위다. 실제 점수가 아니다"],
["비용", f"모델 실행 1회에 평균 {tok:,} 토큰. Deep Agents 기본 지시문이 크다"],
["대신 써 주기", "하지 않는다. 빠진 증거와 근거 조항을 짚는 데까지만 한다"]], "t cp")}</div>"""))

CSS = """
@page{size:A4;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Pretendard,"Noto Sans KR","Malgun Gothic",sans-serif;color:#14212b;word-break:keep-all;overflow-wrap:break-word;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.page{width:210mm;height:297mm;padding:17mm 18mm 15mm;background:#f7f5ef;position:relative;overflow:hidden;page-break-after:always}
.kick{font-size:10pt;font-weight:700;color:#e8801a;letter-spacing:.02em}
h1{font-size:25pt;font-weight:800;color:#0b3a57;line-height:1.32;margin:6pt 0 18pt;letter-spacing:-.015em;padding-bottom:11pt;border-bottom:1.6pt solid #0b3a57}
h2{font-size:13.5pt;font-weight:800;color:#0b3a57;margin:24pt 0 9pt}
p,li{font-size:11.4pt;line-height:1.75}
p+p{margin-top:8pt}
.lead{font-size:11pt}
b{font-weight:700}
ol,ul{padding-left:17pt}
ol.tight li{line-height:1.6}
code,pre{font-family:Consolas,Pretendard,monospace}
code{font-size:9.4pt;background:#ebe7da;padding:1pt 4pt;border-radius:3pt}
.note{font-size:9.4pt;color:#6b7780;line-height:1.65;margin-top:13pt}
.key{font-size:15pt;font-weight:500;color:#0b3a57;line-height:1.6;margin-top:26pt;padding-top:18pt;border-top:.8pt solid #d9d3c4}
.key b{font-weight:800;color:#e8801a}
.foot{position:absolute;left:18mm;right:18mm;bottom:8.5mm;display:flex;justify-content:space-between;font-size:8pt;color:#9aa3a9}
table{width:100%;border-collapse:collapse;margin-top:8pt}
th{font-size:9.4pt;font-weight:600;color:#6b7780;text-align:left;padding:0 8pt 5pt 0;border-bottom:1.2pt solid #0b3a57}
td{font-size:10.6pt;line-height:1.6;padding:9.5pt 10pt 9.5pt 0;border-bottom:.6pt solid #d9d3c4;vertical-align:top}
td:first-child{font-weight:700;color:#0b3a57;white-space:nowrap}
table.kv th{display:none} table.kv td:first-child{width:44pt;color:#6b7780;font-weight:600}
table.c3 td:nth-child(2),table.c3 td:nth-child(3){width:36%}
table.ev td:last-child,table.ev th:last-child{text-align:right;padding-right:0;white-space:nowrap}
table.st td:first-child{width:28pt} table.st td:nth-child(2){width:52pt;font-weight:700}
table.ts td{padding:3.3pt 8pt 3.3pt 0;font-size:10pt} table.fx td{font-size:9.8pt;padding:6pt 10pt 6pt 0} table.fx td:first-child{white-space:normal;width:118pt} p.s{font-size:10.4pt} table.ts td:first-child{width:34pt}
table.ts td:last-child,table.ts th:last-child,table.rc td:nth-child(2),table.rc th:nth-child(2){text-align:right;padding-right:0;white-space:nowrap;font-variant-numeric:tabular-nums}
table.rc td:nth-child(2){padding-right:14pt;width:44pt} table.rc th:nth-child(2){padding-right:14pt}
.sub{font-size:9.6pt;color:#6b7780}.mute{color:#6b7780}.ok{color:#1f5e3a}.ng{color:#c0392b}
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 22pt}.two.w64{grid-template-columns:1fr 1fr}
.two h2:first-child{margin-top:6pt}.term+.two h2{margin-top:18pt}
pre.tree,pre.cmd,.pers pre{font-size:9.6pt;line-height:1.8;background:#0b3a57;color:#e9eef2;padding:10pt 12pt;border-radius:5pt;white-space:pre-wrap}
pre.cmd{font-size:9.4pt;margin-bottom:4pt}
.ba{display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:.8pt solid #d9d3c4;border-bottom:.8pt solid #d9d3c4}
.ba>div{padding:16pt 16pt 18pt 0}.ba>div.a{padding-left:18pt;border-left:.8pt solid #d9d3c4}
.ba h2{margin-top:4pt}.ba .tag{font-size:10pt;font-weight:800;color:#6b7780}.ba .a .tag{color:#e8801a}
.ba .m{margin-top:10pt;font-size:11.4pt}.ba .m b{font-size:15pt;font-weight:800;color:#0b3a57}.ba .a .m b{color:#e8801a}
.ba small{font-size:9.6pt;color:#6b7780}
.pers pre{margin-top:6pt}
.flow{display:flex;align-items:center;gap:9pt;margin-top:4pt;flex-wrap:wrap}
.flow span{font-size:10.6pt;font-weight:700;color:#0b3a57;border:1pt solid #0b3a57;border-radius:20pt;padding:5pt 12pt;line-height:1.35}
.flow span small{display:block;font-size:8.4pt;font-weight:500}
.flow span.g{color:#6b7780;border-color:#9aa3a9}.flow span.o{background:#e8801a;border-color:#e8801a;color:#fff}
.flow i{font-style:normal;color:#6b7780;font-size:11pt}
.mtxt{margin-top:10pt;padding:9pt 12pt;border:.8pt solid #d9d3c4;border-radius:4pt;font-size:9.2pt;line-height:1.65;color:#14212b}.mtxt span{display:block;font-size:8.2pt;font-weight:700;color:#e8801a;margin-bottom:3pt}
.two.tr{grid-template-columns:58mm 1fr;align-items:start}.trace img{width:100%;border:.8pt solid #d9d3c4;border-radius:4pt;display:block}.trace span{display:block;font-size:8.2pt;line-height:1.5;color:#6b7780;margin-top:4pt}
.shot{display:grid;grid-template-columns:118mm 1fr;gap:16pt;align-items:start}
.shot img{width:118mm;border:.8pt solid #d9d3c4;border-radius:4pt;display:block}
.cap div{font-size:10.4pt;line-height:1.62;padding:12pt 0 12pt 22pt;border-bottom:.6pt solid #d9d3c4;position:relative}
.cap div>b:first-child{position:absolute;left:0;top:10pt;font-size:13pt;font-weight:800;color:#e8801a}
.arch{display:grid;grid-template-columns:1fr auto 1.25fr;gap:14pt;align-items:center;margin:2pt 0 4pt}
.box{border:1.2pt solid #0b3a57;border-radius:6pt;padding:12pt 14pt;font-size:13pt;font-weight:800;color:#0b3a57;background:#fff}
.box small{display:block;font-size:9.6pt;font-weight:500;color:#4a5660;line-height:1.5;margin-top:3pt}
.box.main{background:#0b3a57;color:#fff}.box.main small{color:#c9d6de}
.subs .box+.box{margin-top:8pt}
.tools{font-size:9pt;color:#6b7780;line-height:1.6;margin-top:6pt;font-family:Consolas,monospace}
.arrow{font-size:11pt;font-weight:700;color:#e8801a;white-space:nowrap}
.term{background:#10212c;border-radius:5pt;padding:12pt 14pt;font-family:Consolas,Pretendard,monospace;font-size:8pt;line-height:1.66;color:#aebbc4;white-space:pre;overflow:hidden}
.term .say{color:#ffb25e}.term .mute{color:#6f808c}.term .st{color:#e9eef2;font-weight:700;margin-top:3pt}
.sum{display:grid;grid-template-columns:repeat(3,1fr);margin-top:14pt;padding-top:10pt;border-top:1.2pt solid #0b3a57}
.sum b{display:block;font-size:22pt;font-weight:800;color:#0b3a57;font-variant-numeric:tabular-nums}.sum span{font-size:10pt;color:#6b7780}
table.cp td{padding:6pt 10pt 6pt 0;font-size:10pt;line-height:1.55}
table.f3 td:first-child{width:62pt} table.f3 td:nth-child(2){width:36%}
table.rq td:first-child{width:50pt} table.rq td:last-child,table.rq th:last-child{text-align:right;padding-right:0;white-space:nowrap;width:40pt;font-variant-numeric:tabular-nums}
table.rq td{padding:7pt 10pt 7pt 0;font-size:10.2pt}
table.tk td:nth-child(n+4),table.tk th:nth-child(n+4){text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
table.tk td:last-child,table.tk th:last-child{padding-right:0} table.tk td{padding:4.6pt 10pt 4.6pt 0;font-size:9.8pt}
table.tk tr:last-child td{border-bottom:none;border-top:1.2pt solid #0b3a57;font-weight:700}
table.w2 td:first-child{width:74pt;color:#0b3a57;font-weight:700}
.tight h2{margin:13pt 0 3pt}.tight table.cp td{padding:4.2pt 10pt 4.2pt 0;font-size:9.8pt;line-height:1.5}.tight table.tk td{padding:3.2pt 10pt 3.2pt 0}
.tight .arch{margin:0}.tight .box{padding:7pt 13pt}.tight .note{margin-top:7pt;line-height:1.5}.tight pre.cmd{line-height:1.6;padding:8pt 12pt}
.note.seq{margin-top:9pt}.note.n2{margin-top:7pt}
.inp{margin-top:14pt;padding:10pt 11pt !important;border:.8pt solid #d9d3c4 !important;border-radius:4pt;font-size:8.8pt !important;line-height:1.6 !important;color:#4a5660;background:#fff}
.inp span{display:block;font-size:8.2pt;font-weight:700;color:#e8801a;margin-bottom:3pt}.inp em{display:block;font-style:normal;margin-top:4pt;color:#6b7780}
.cimg{position:absolute;right:18mm;top:33mm;width:72mm;border-radius:5pt}.cmeta div{font-size:9.4pt !important}
.creq{margin-top:13mm}.creq h2{margin:0 0 4pt;font-size:12pt}
.cover{padding-top:24mm}
.ctitle{font-size:74pt;font-weight:800;color:#0b3a57;letter-spacing:-.03em;line-height:1.1;margin-top:13mm}
.csub{font-size:22pt;font-weight:700;color:#0b3a57;margin-top:4pt}
.cone{font-size:15pt;line-height:1.7;margin-top:10mm;color:#14212b}.cone b{color:#e8801a;font-weight:800}
.cnum{display:grid;grid-template-columns:repeat(3,1fr);gap:0 14pt;margin-top:13mm;padding-top:14pt;border-top:1.6pt solid #0b3a57}
.cnum b{display:block;font-size:34pt;font-weight:800;color:#0b3a57;letter-spacing:-.02em;font-variant-numeric:tabular-nums;white-space:nowrap}
.cnum b small{font-size:16pt;color:#6b7780}.cnum b.o{color:#e8801a}
.cnum span{display:block;font-size:9.4pt;color:#6b7780;line-height:1.55;margin-top:2pt}
.cmeta{position:absolute;left:18mm;right:18mm;bottom:20mm;display:grid;grid-template-columns:repeat(4,auto);justify-content:space-between;white-space:nowrap;gap:0 12pt;padding-top:10pt;border-top:.8pt solid #d9d3c4}
.cmeta div{font-size:10pt;font-weight:700;color:#0b3a57}.cmeta span{display:block;font-size:8.4pt;font-weight:500;color:#6b7780;margin-bottom:2pt}
"""

doc = f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>창식이 설명서</title><style>{CSS}</style></head><body>{"".join(P)}</body></html>'
(HERE / "설명서.html").write_text(doc, encoding="utf-8")

with sync_playwright() as p:
    b = p.chromium.launch()
    # 점검 메모 화면 캡처 (전체 흐름 재생에서 나온 v2 메모)
    memo = sorted((ROOT / "실행기록" / "메모").glob("memo_v2_*.html"))[0]
    pg = b.new_page(viewport={"width": 820, "height": 900}, device_scale_factor=2)
    pg.goto(memo.as_uri())
    pg.screenshot(path=str(HERE / "memo.png"), full_page=True)
    # PDF + 검수용 쪽별 그림
    pg = b.new_page()
    pg.goto((HERE / "설명서.html").as_uri())
    pg.pdf(path=str(HERE / "창식이_설명서.pdf"), format="A4", print_background=True)
    pg.set_viewport_size({"width": 794, "height": 1123})
    (HERE / "_검수").mkdir(exist_ok=True)
    for i, el in enumerate(pg.query_selector_all(".page"), 1):
        # 쪽 밖으로 넘친 게 있는지도 같이 봄
        over = el.evaluate("e => e.scrollHeight - e.clientHeight")
        el.screenshot(path=str(HERE / "_검수" / f"p{i:02}.png"))
        print(i, "넘침" if over > 1 else "ok", over)
    b.close()
