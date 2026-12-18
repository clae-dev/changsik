"""파일에서 글자만 뽑는 곳 (md, txt, html, pdf, docx)

영상은 못 읽으니까 대본 파일로 대신 넣는 걸로 함
"""
import html
import re
import zipfile
from pathlib import Path


def read_text(p: Path) -> str:
    ext = p.suffix.lower()
    if ext in (".md", ".txt", ".json"):
        return p.read_text(encoding="utf-8", errors="replace")
    if ext in (".html", ".htm"):
        raw = p.read_text(encoding="utf-8", errors="replace")
        raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
        raw = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</tr>", "\n", raw)
        return html.unescape(re.sub(r"<[^>]+>", " ", raw))
    if ext == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(p))
        return "\n".join(f"[{i}쪽]\n{pg.extract_text() or ''}" for i, pg in enumerate(r.pages, 1))
    if ext == ".docx":
        x = zipfile.ZipFile(p).read("word/document.xml").decode("utf-8")
        x = re.sub(r"</w:p>", "\n", x)
        return html.unescape(re.sub(r"<[^>]+>", "", x))
    return ""


def norm(s: str) -> str:
    """인용 대조용. 띄어쓰기·줄바꿈·따옴표 모양 차이는 무시"""
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    s = s.replace("·", "·").replace("ㆍ", "·")
    return re.sub(r"\s+", "", s)


def contains(haystack: str, quote: str) -> bool:
    q = norm(quote)
    return len(q) >= 4 and q in norm(haystack)
