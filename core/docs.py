"""PDF and document helpers: text extraction, page rendering, reading uploaded rubric/question files."""
from __future__ import annotations

import io

import pypdfium2 as pdfium
import streamlit as st
from pypdf import PdfReader


def clean(text: str) -> str:
    """Drop NUL characters: some PDFs contain them, and Postgres cannot store them in text."""
    return text.replace("\x00", "")


def pdf_text_and_pages(data: bytes) -> tuple[str, int]:
    try:
        r = PdfReader(io.BytesIO(data))
        pages = [clean(p.extract_text() or "") for p in r.pages]
        return "\n\n".join(f"[Page {i + 1}]\n{t}" for i, t in enumerate(pages)), len(pages)
    except Exception:
        return "", 0


@st.cache_resource(show_spinner=False, max_entries=200)
def render_pages(file_id: int, _load, scale: float = 1.3) -> list[bytes]:
    """Render each page to JPEG once per file, shared by all users. _load() returns the PDF bytes
    and is only called the first time a file is shown."""
    out = []
    pdf = pdfium.PdfDocument(_load())
    for i in range(len(pdf)):
        img = _trim(pdf[i].render(scale=scale).to_pil()).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82)
        out.append(buf.getvalue())
    pdf.close()
    return out


def _trim(img, pad: int = 24):
    """Crop the blank page margins so the text fills the viewer."""
    from PIL import ImageOps
    g = ImageOps.invert(img.convert("L")).point(lambda v: 255 if v > 18 else 0)
    box = g.getbbox()
    if not box:
        return img
    l, t, r, b = box
    return img.crop((max(0, l - pad), max(0, t - pad), min(img.width, r + pad), min(img.height, b + pad)))


def read_any(name: str, data: bytes) -> str:
    """Plain text from an uploaded .pdf, .docx, .txt or .md file."""
    low = name.lower()
    if low.endswith(".pdf"):
        return pdf_text_and_pages(data)[0]
    if low.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                cells = []
                for c in row.cells:
                    if not cells or c.text != cells[-1]:
                        cells.append(c.text)
                parts.append(" | ".join(cells))
        return clean("\n".join(parts))
    return clean(data.decode("utf-8", errors="ignore"))
