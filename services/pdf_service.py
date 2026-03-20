"""PDF 高级处理服务：合并、拆分、压缩、水印、页面处理、加解密"""
import subprocess
import uuid
from pathlib import Path

import fitz
from pypdf import PdfReader, PdfWriter, PasswordType

from config import OUTPUT_DIR, PDF_COMPRESS_LEVELS
from utils.file_utils import ensure_command


def merge_pdfs(src_paths: list[Path]) -> Path:
    writer = PdfWriter()
    for src in src_paths:
        reader = PdfReader(str(src))
        for page in reader.pages:
            writer.add_page(page)

    out_path = OUTPUT_DIR / f"merged_{uuid.uuid4().hex[:8]}.pdf"
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path


def parse_ranges(range_text: str, max_pages: int) -> list[tuple[int, int]]:
    text = (range_text or "").strip()
    if not text:
        raise RuntimeError("请填写页码范围，例如：1-3,5,8-10")

    ranges = []
    for part in text.split(","):
        p = part.strip()
        if not p:
            continue

        if "-" in p:
            left, right = p.split("-", 1)
            if not left.strip().isdigit() or not right.strip().isdigit():
                raise RuntimeError(f"页码必须为正整数，格式错误：{p}")
            start, end = int(left), int(right)
        else:
            if not p.isdigit():
                raise RuntimeError(f"页码必须为正整数，格式错误：{p}")
            start = end = int(p)

        if start < 1 or end < 1 or start > end:
            raise RuntimeError(f"无效页码范围：{p}")
        if end > max_pages:
            raise RuntimeError(f"页码超出范围：{p}（总页数 {max_pages}）")

        ranges.append((start, end))

    if not ranges:
        raise RuntimeError("请至少提供一个有效页码范围")
    return ranges


def _range_to_page_set(range_text: str, max_pages: int) -> set[int]:
    pages = set()
    for start, end in parse_ranges(range_text, max_pages):
        pages.update(range(start, end + 1))
    return pages


def split_pdf(src_path: Path, range_text: str) -> list[Path]:
    reader = PdfReader(str(src_path))
    total = len(reader.pages)
    ranges = parse_ranges(range_text, total)

    outputs = []
    for start, end in ranges:
        writer = PdfWriter()
        for i in range(start - 1, end):
            writer.add_page(reader.pages[i])

        out = OUTPUT_DIR / f"{src_path.stem}_p{start}-{end}_{uuid.uuid4().hex[:6]}.pdf"
        with out.open("wb") as f:
            writer.write(f)
        outputs.append(out)

    return outputs


def compress_pdf(src_path: Path, level: str) -> Path:
    if level not in PDF_COMPRESS_LEVELS:
        raise RuntimeError("压缩级别无效")

    ensure_command("gs", "brew install ghostscript")

    out_path = OUTPUT_DIR / f"{src_path.stem}_compressed_{level}_{uuid.uuid4().hex[:6]}.pdf"
    completed = subprocess.run(
        [
            "gs",
            "-sDEVICE=pdfwrite",
            "-dCompatibilityLevel=1.4",
            "-dNOPAUSE",
            "-dQUIET",
            "-dBATCH",
            f"-dPDFSETTINGS={PDF_COMPRESS_LEVELS[level]}",
            f"-sOutputFile={out_path}",
            str(src_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    if not out_path.exists():
        detail = (completed.stderr or "").strip() or (completed.stdout or "").strip()
        if detail:
            raise RuntimeError(f"PDF 压缩失败：{detail}")
        raise RuntimeError("PDF 压缩失败")
    return out_path


def watermark_pdf(src_path: Path, text: str, watermark_image: Path | None, opacity: float) -> Path:
    doc = fitz.open(str(src_path))
    try:
        for page in doc:
            rect = page.rect

            if text:
                box = fitz.Rect(rect.width * 0.08, rect.height * 0.42, rect.width * 0.92, rect.height * 0.58)
                font_size = max(18, int(rect.width * 0.045))
                try:
                    page.insert_textbox(
                        box,
                        text,
                        fontsize=font_size,
                        color=(0.45, 0.45, 0.45),
                        align=1,
                        fill_opacity=opacity,
                        stroke_opacity=opacity,
                        overlay=True,
                    )
                except TypeError:
                    page.insert_textbox(
                        box,
                        text,
                        fontsize=font_size,
                        color=(0.45, 0.45, 0.45),
                        align=1,
                    )

            if watermark_image:
                wm_w = rect.width * 0.35
                wm_h = rect.height * 0.2
                wm_rect = fitz.Rect(
                    (rect.width - wm_w) / 2,
                    (rect.height - wm_h) / 2,
                    (rect.width + wm_w) / 2,
                    (rect.height + wm_h) / 2,
                )
                try:
                    page.insert_image(wm_rect, filename=str(watermark_image), keep_proportion=True, overlay=True)
                except TypeError:
                    page.insert_image(wm_rect, filename=str(watermark_image), keep_proportion=True)

        out_path = OUTPUT_DIR / f"{src_path.stem}_watermark_{uuid.uuid4().hex[:6]}.pdf"
        doc.save(str(out_path), garbage=4, deflate=True)
        return out_path
    finally:
        doc.close()


def process_pdf_pages(src_path: Path, rotate_degrees: int, delete_ranges: str) -> Path:
    reader = PdfReader(str(src_path))
    total = len(reader.pages)

    delete_pages: set[int] = set()
    if (delete_ranges or "").strip():
        delete_pages = _range_to_page_set(delete_ranges, total)

    if rotate_degrees not in {0, 90, 180, 270}:
        raise RuntimeError("旋转角度仅支持 0 / 90 / 180 / 270")

    writer = PdfWriter()
    for idx, page in enumerate(reader.pages, start=1):
        if idx in delete_pages:
            continue
        if rotate_degrees:
            page = page.rotate(rotate_degrees)
        writer.add_page(page)

    if len(writer.pages) == 0:
        raise RuntimeError("删页后不能没有页面")

    out_path = OUTPUT_DIR / f"{src_path.stem}_pages_{uuid.uuid4().hex[:6]}.pdf"
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path


def encrypt_pdf(src_path: Path, password: str) -> Path:
    if not password:
        raise RuntimeError("请填写加密密码")

    reader = PdfReader(str(src_path))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    writer.encrypt(password)
    out_path = OUTPUT_DIR / f"{src_path.stem}_encrypted_{uuid.uuid4().hex[:6]}.pdf"
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path


def decrypt_pdf(src_path: Path, password: str) -> Path:
    reader = PdfReader(str(src_path))
    if not reader.is_encrypted:
        raise RuntimeError("这个 PDF 没有加密，不需要解密")

    if not password:
        raise RuntimeError("请填写解密密码")

    result = reader.decrypt(password)
    # 使用 PasswordType 枚举比较，避免依赖布尔值转换的兼容性问题
    if result == PasswordType.NOT_DECRYPTED:
        raise RuntimeError("解密失败，密码错误")

    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    out_path = OUTPUT_DIR / f"{src_path.stem}_decrypted_{uuid.uuid4().hex[:6]}.pdf"
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path
