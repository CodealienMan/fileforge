"""Word ↔ PDF 转换服务"""
import subprocess
import tempfile
from pathlib import Path

from config import OUTPUT_DIR
from utils.file_utils import ensure_command


def convert_word_to_pdf(src_path: Path) -> Path:
    """使用 LibreOffice 将 Word 文档转换为 PDF。

    使用独立临时目录作为 --outdir，执行后扫描最新 .pdf 文件，
    避免因 LibreOffice 对文件名处理不一致导致的路径预测失败。
    """
    ensure_command("soffice", "LibreOffice")

    with tempfile.TemporaryDirectory(dir=OUTPUT_DIR, prefix="soffice_tmp_") as tmp_dir:
        subprocess.run(
            [
                "soffice",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                tmp_dir,
                str(src_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

        # 扫描临时目录，取最新生成的 .pdf 文件（不依赖文件名猜测）
        pdf_files = sorted(Path(tmp_dir).glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not pdf_files:
            raise RuntimeError("Word 转 PDF 失败，请检查文件格式是否正确。")

        # 将结果移动到 OUTPUT_DIR，保留原始 stem 作为参考
        out_name = f"{src_path.stem}.pdf"
        out_path = OUTPUT_DIR / out_name
        # 若同名文件已存在则加 uuid 后缀避免覆盖
        if out_path.exists():
            import uuid
            out_path = OUTPUT_DIR / f"{src_path.stem}_{uuid.uuid4().hex[:6]}.pdf"

        pdf_files[0].rename(out_path)

    return out_path


def convert_pdf_to_word(src_path: Path) -> Path:
    from pdf2docx import Converter

    out_path = OUTPUT_DIR / f"{src_path.stem}.docx"
    cv = Converter(str(src_path))
    try:
        cv.convert(str(out_path), start=0, end=None)
    finally:
        cv.close()

    if not out_path.exists():
        raise RuntimeError("PDF 转 Word 失败，请更换 PDF 再试。")
    return out_path
