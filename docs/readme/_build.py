"""README 에 넣을 그림 뽑기 (배너, 터미널 화면).  python docs/readme/_build.py"""
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FONT = "Pretendard,'Malgun Gothic',sans-serif"

banner = f"""<html><body style="margin:0"><div style="width:1600px;height:560px;position:relative;overflow:hidden;font-family:{FONT};background:#0d1822">
<img src="_bg.jpg" style="position:absolute;right:0;top:-170px;width:1600px">
<div style="position:absolute;inset:0;background:linear-gradient(90deg,#f7f5ef 0%,rgba(247,245,239,.96) 30%,rgba(247,245,239,.55) 50%,rgba(247,245,239,0) 68%)"></div>
<div style="position:absolute;left:88px;top:96px;color:#0b3a57">
<div style="font-size:21px;font-weight:700;color:#e8801a;letter-spacing:.3px">2026 LangChain Personal Agent Hackathon</div>
<div style="font-size:150px;font-weight:900;letter-spacing:-5px;line-height:176px;margin-top:8px">창식이</div>
<div style="font-size:42px;font-weight:700;margin-top:2px">심사표 점검 비서</div>
<div style="font-size:25px;font-weight:500;color:#14212b;margin-top:34px;line-height:40px">공고를 심사표로 바꾸고, 제출물이 바뀔 때마다<br><b style="color:#e8801a">빠진 것만</b> 짚는다. 고친 건 말하지 않는다.</div>
</div></div></body></html>"""

# 터미널 화면은 실행기록/터미널출력.txt 에서 4~7단계를 그대로 가져옴
lines = (ROOT / "실행기록" / "터미널출력.txt").read_text(encoding="utf-8").splitlines()
a = next(i for i, l in enumerate(lines) if l.startswith("[ 3/13]"))
b = next(i for i, l in enumerate(lines) if l.startswith("[ 8/13]"))


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


rows = []
for l in lines[a:b]:
    c = "#7f97a6" if l.startswith("[") else "#f0942f" if l.strip().startswith(("▶", "··", "· F-")) else "#d6e0e6"
    w = "700" if c == "#f0942f" else "400"
    rows.append(f'<div style="color:{c};font-weight:{w};white-space:pre;overflow:hidden;text-overflow:ellipsis">{esc(l[:104])}</div>')
term = f"""<html><body style="margin:0;background:#f7f5ef"><div style="width:1500px;padding:36px;box-sizing:border-box">
<div style="background:#0d1822;border-radius:16px;padding:0 0 28px;box-shadow:0 18px 50px rgba(0,0,0,.25)">
<div style="padding:20px 24px 12px"><i style="display:inline-block;width:14px;height:14px;border-radius:7px;background:#ec6a5e;margin-right:9px"></i><i style="display:inline-block;width:14px;height:14px;border-radius:7px;background:#f4be4f;margin-right:9px"></i><i style="display:inline-block;width:14px;height:14px;border-radius:7px;background:#61c554"></i></div>
<div style="font-family:'D2Coding','Cascadia Mono',Consolas,monospace;font-size:21px;line-height:36px;padding:0 32px">{''.join(rows)}</div></div></div></body></html>"""

with sync_playwright() as p:
    br = p.chromium.launch()
    for name, html, w, h in (("banner", banner, 1600, 560), ("terminal", term, 1500, 400)):
        f = HERE / f"_{name}.html"; f.write_text(html, encoding="utf-8")
        pg = br.new_page(viewport={"width": w, "height": h})
        pg.goto(f.as_uri()); pg.wait_for_timeout(500)
        # 배너는 그림이라 jpg, 터미널은 글자라 png
        ext = "jpg" if name == "banner" else "png"
        pg.screenshot(path=str(HERE / f"{name}.{ext}"), full_page=True, **({"quality": 90} if ext == "jpg" else {}))
        f.unlink()
    br.close()
print("ok")
