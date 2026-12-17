"""PDF and document helpers: text extraction, page rendering, reading uploaded rubric/question files."""
from __future__ import annotations

import io

import pypdfium2 as pdfium
import streamlit as st
from pypdf import PdfReader


def pdf_text_and_pages(data: bytes) -> tuple[str, int]:
    try:
        r = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in r.pages]
        return "\n\n".join(f"[Page {i + 1}]\n{t}" for i, t in enumerate(pages)), len(pages)
    except Exception:
        return "", 0


@st.cache_data(show_spinner=False, max_entries=64)
def render_pages(file_id: int, data: bytes, scale: float = 1.4) -> list[bytes]:
    """Render each page to PNG once per file (cached)."""
    out = []
    pdf = pdfium.PdfDocument(data)
    for i in range(len(pdf)):
        img = pdf[i].render(scale=scale).to_pil()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        out.append(buf.getvalue())
    pdf.close()
    return out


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
        return "\n".join(parts)
    return data.decode("utf-8", errors="ignore")
