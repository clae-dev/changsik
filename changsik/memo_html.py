"""점검 메모 HTML 한 장 - 영상 · 설명서에 그대로 쓰려고

터미널 글자는 영상에서 안 읽혀서, 3초 안에 '뭐가 빠졌는지' 보이게 만든 화면
색은 기획 보드랑 맞춤: 크림 바탕, 남색 글자, 주황은 '빠진 것'에만
"""
import html

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#f7f5ef;color:#14212b;font-family:"Pretendard","Noto Sans KR","Apple SD Gothic Neo","Malgun Gothic",sans-serif;
  -webkit-font-smoothing:antialiased;line-height:1.6}
.page{max-width:820px;margin:0 auto;padding:72px 64px 64px}
.meta{font-size:14px;letter-spacing:.02em;color:#6b7780;font-weight:500}
.meta b{color:#e8801a;font-weight:700}
h1{font-size:34px;line-height:1.3;font-weight:800;color:#0b3a57;margin:14px 0 36px;letter-spacing:-.01em}
.score{display:flex;align-items:baseline;gap:18px;padding:28px 0;border-top:2px solid #0b3a57;border-bottom:1px solid #d9d3c4}
.score .label{font-size:15px;color:#6b7780;font-weight:600;width:140px}
.score .num{font-size:52px;font-weight:800;color:#0b3a57;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.score .num small{font-size:22px;color:#6b7780;font-weight:600;margin-left:6px}
.score .prev{margin-left:auto;font-size:15px;color:#6b7780;font-variant-numeric:tabular-nums}
.score .prev b{color:#14212b}
h2{font-size:15px;font-weight:700;color:#6b7780;margin:44px 0 6px;letter-spacing:.04em}
h2 b{color:#e8801a;font-size:20px;margin-left:6px}
.item{display:grid;grid-template-columns:44px 1fr;gap:0 12px;padding:26px 0;border-bottom:1px solid #d9d3c4}
.item .n{font-size:30px;font-weight:800;color:#e8801a;line-height:1.1;font-variant-numeric:tabular-nums}
.item .tag{font-size:13px;font-weight:700;color:#0b3a57;letter-spacing:.02em}
.item .tag .pts{color:#6b7780;font-weight:600;margin-left:6px}
.item .flag{display:inline-block;margin-left:10px;font-size:12px;font-weight:700;color:#8a4a08;background:#fbe7d0;
  padding:2px 9px;border-radius:999px}
.item .msg{font-size:21px;font-weight:700;line-height:1.5;margin:6px 0 12px;color:#14212b}
.item .q{font-size:14.5px;color:#4a5660;line-height:1.7}
.item .q span{color:#6b7780;font-weight:600;margin-right:8px}
.item .fix{font-size:14.5px;color:#14212b;margin-top:6px}
.item .fix span{color:#6b7780;font-weight:600;margin-right:8px}
.item .id{font-size:12px;color:#9aa3a9;margin-top:10px;font-family:Consolas,monospace}
.quiet{display:flex;gap:44px;padding:30px 0 0;font-variant-numeric:tabular-nums}
.quiet div{font-size:14px;color:#6b7780;font-weight:600}
.quiet div b{display:block;font-size:30px;color:#14212b;font-weight:800;line-height:1.2}
.foot{margin-top:40px;font-size:13px;color:#9aa3a9}
"""


def render(d: dict) -> str:
    """메모 내용(dict) → HTML 문자열. 사용자 글은 전부 escape 해서 넣음"""
    e = html.escape
    items = []
    for n, it in enumerate(d["items"], 1):
        flags = "".join(f'<span class="flag">{e(f)}</span>' for f in it.get("flags", []))
        pts = f'<span class="pts">{it["points"]}점</span>' if it.get("points") else ""
        fix = f'<div class="fix"><span>고칠 곳</span>{e(it["fix"])}</div>' if it.get("fix") else ""
        items.append(f"""<div class="item"><div class="n">{n}</div><div>
  <div class="tag">{e(it['title'])}{pts}{flags}</div>
  <div class="msg">{e(it['message'])}</div>
  <div class="q"><span>근거</span>“{e(it['quote'])}”</div>{fix}
  <div class="id">{e(it['id'])}</div></div></div>""")
    score = ""
    if d.get("range"):
        lo, hi = d["range"]
        prev = ""
        if d.get("prev"):
            pl, ph = d["prev"]["range"]
            prev = f'<div class="prev">이전 v{d["prev"]["ver"]} <b>{pl}~{ph}</b></div>'
        score = f"""<div class="score"><div class="label">예상 점수 범위</div>
  <div class="num">{lo}~{hi}<small>/ {d['total']}</small></div>{prev}</div>"""
    c = d["counts"]
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>점검 메모 · {e(d['contest'])} · v{d['ver']}</title>
<style>{CSS}</style></head><body><div class="page">
<div class="meta">창식이 점검 메모 · {e(d['contest'])} · <b>제출물 v{d['ver']}</b> · {e(d['when'])}</div>
<h1>지금 심사표 기준으로 빠진 것 {len(d['items'])}개</h1>
{score}
<h2>빠진 것<b>{len(d['items'])}</b></h2>
{''.join(items)}
<div class="quiet">
  <div><b>{c['rest']}</b>그 밖에 남은 항목</div>
  <div><b>{c['told']}</b>이미 알린 것</div>
  <div><b>{c['resolved']}</b>해결</div>
  <div><b>{c['rejected']}</b>거절</div>
</div>
<div class="foot">예상 점수는 체크리스트 대비 추정 범위다. 실제 점수가 아니다. 이미 알린 것 · 해결 · 거절은 다시 적지 않는다.</div>
</div></body></html>"""
