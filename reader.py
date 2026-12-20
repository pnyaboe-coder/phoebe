"""Read text from documents and images so Phoebe can read them aloud or summarize them."""
from pathlib import Path

TEXT = {".txt", ".md", ".csv", ".log", ".py", ".json", ".html", ".js", ".ini"}
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


def is_image(path):
    return Path(path).suffix.lower() in IMAGES


def read_text(path):
    p = Path(path)
    ext = p.suffix.lower()
    if ext in TEXT:
        return p.read_text(encoding="utf-8", errors="ignore")
    if ext == ".docx":
        from docx import Document
        d = Document(str(p))
        return "\n".join(par.text for par in d.paragraphs if par.text.strip())
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    raise ValueError(f"I cannot read {ext or 'this'} files yet. I can read text, Word, PDF and picture files.")


def image_bytes(path):
    p = Path(path)
    return IMAGES[p.suffix.lower()], p.read_bytes()


def chunks(text, size=700):
    """Split text into readable pieces at sentence ends."""
    text = " ".join(text.split())
    out, cur = [], ""
    for sentence in text.replace("? ", "?|").replace(". ", ".|").replace("! ", "!|").split("|"):
        if len(cur) + len(sentence) > size and cur:
            out.append(cur.strip())
            cur = ""
        cur += sentence + " "
    if cur.strip():
        out.append(cur.strip())
    return out
