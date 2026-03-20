"""OCR 与文本提取服务"""
import shutil
import subprocess
import uuid
from pathlib import Path

import fitz
from docx import Document
from pypdf import PdfReader

from config import OUTPUT_DIR, OCR_MAX_PAGES
from utils.file_utils import ensure_command


def extract_text_from_pdf(src_path: Path) -> str:
    reader = PdfReader(str(src_path))
    parts = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        parts.append(f"--- Page {idx} ---\n{text}")
    return "\n\n".join(parts).strip()


def extract_text_from_word(src_path: Path) -> str:
    doc = Document(str(src_path))
    lines = []

    for p in doc.paragraphs:
        txt = p.text.strip()
        if txt:
            lines.append(txt)

    for table in doc.tables:
        for row in table.rows:
            row_text = "\t".join(cell.text.strip() for cell in row.cells)
            if row_text.strip():
                lines.append(row_text)

    return "\n".join(lines).strip()


def save_text_to_file(text: str, stem: str, suffix: str = "txt") -> Path:
    out_path = OUTPUT_DIR / f"{stem}_{uuid.uuid4().hex[:6]}.{suffix}"
    out_path.write_text(text or "", encoding="utf-8")
    return out_path


def _normalize_ocr_lang(lang: str) -> str:
    raw = (lang or "eng").strip()
    safe = "".join(ch for ch in raw if ch.isalnum() or ch in {"+", "_"})
    return safe or "eng"


def ocr_image_to_text(image_path: Path, lang: str) -> str:
    ensure_command("tesseract", "brew install tesseract")
    result = subprocess.run(
        ["tesseract", str(image_path), "stdout", "-l", _normalize_ocr_lang(lang)],
        check=True,
        capture_output=True,
        text=True,
    )
    return (result.stdout or "").strip()


def ocr_pdf_to_text(src_path: Path, lang: str) -> str:
    ensure_command("tesseract", "brew install tesseract")

    doc = fitz.open(str(src_path))
    total_pages = len(doc)
    doc.close()

    if total_pages > OCR_MAX_PAGES:
        raise RuntimeError(
            f"PDF 共 {total_pages} 页，超过 OCR 最大限制（{OCR_MAX_PAGES} 页）。"
            f"请拆分后分批识别。"
        )

    doc = fitz.open(str(src_path))
    tmp_dir = OUTPUT_DIR / f"ocr_tmp_{uuid.uuid4().hex[:8]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    texts = []
    try:
        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_path = tmp_dir / f"page_{idx}.png"
            pix.save(str(img_path))
            txt = ocr_image_to_text(img_path, lang)
            texts.append(f"--- Page {idx} ---\n{txt}")
    finally:
        doc.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return "\n\n".join(texts).strip()
