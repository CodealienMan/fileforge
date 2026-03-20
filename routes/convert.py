"""所有 /convert/* 路由，以及首页、下载、健康检查路由。"""
import subprocess
from pathlib import Path

from flask import Blueprint, redirect, render_template, request, send_file, url_for, jsonify
from werkzeug.utils import secure_filename

from config import OUTPUT_DIR, IMAGE_EXTS
from services.convert_service import convert_word_to_pdf, convert_pdf_to_word
from services.image_service import images_to_pdf, convert_image_format, compress_image
from services.ocr_service import (
    extract_text_from_pdf,
    extract_text_from_word,
    save_text_to_file,
    ocr_image_to_text,
    ocr_pdf_to_text,
)
from services.pdf_service import (
    merge_pdfs,
    split_pdf,
    compress_pdf,
    watermark_pdf,
    process_pdf_pages,
    encrypt_pdf,
    decrypt_pdf,
)
from utils.cleanup import run_cleanup
from utils.file_utils import _save_upload, _save_optional_upload, build_zip
from utils.history import _append_history, _read_history

bp = Blueprint("convert", __name__)

PASSWORD_MAX_LEN = 1024  # 密码最大长度（字节）


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

def _render_page(error: str | None = None):
    return render_template("index.html", error=error, history=_read_history())


def _render_error(message: str, status_code: int = 400):
    return _render_page(error=message), status_code


def _send_output(file_path: Path, operation: str):
    _append_history(operation, file_path)
    return send_file(file_path, as_attachment=True, download_name=file_path.name)


def _cleanup_file(path: Path | None) -> None:
    """安全删除单个文件，忽略错误。"""
    if path and path.is_file():
        path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# 首页 & 工具路由
# ---------------------------------------------------------------------------

@bp.get("/")
def index():
    return _render_page()


@bp.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@bp.get("/download/<path:filename>")
def download_output(filename: str):
    safe_name = secure_filename(filename)
    if not safe_name:
        return _render_error("文件名无效", 404)

    file_path = OUTPUT_DIR / safe_name
    if not file_path.is_file():
        return _render_error("文件不存在，可能已被清理。", 404)

    return send_file(file_path, as_attachment=True, download_name=file_path.name)


# ---------------------------------------------------------------------------
# 常用转换
# ---------------------------------------------------------------------------

@bp.route("/convert/word-to-pdf", methods=["GET", "POST"])
def word_to_pdf():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    if not file or not file.filename:
        return _render_error("请先选择 Word 文件（.doc / .docx）")

    src_path = None
    try:
        src_path = _save_upload(file, {".doc", ".docx"})
        out_path = convert_word_to_pdf(src_path)
        run_cleanup()
        return _send_output(out_path, "Word 转 PDF")
    except subprocess.CalledProcessError as ex:
        detail = ex.stderr.strip() or ex.stdout.strip() or "Word 转 PDF 失败"
        bp.logger.error("Word->PDF failed: %s", detail)
        return _render_error(f"Word 转 PDF 失败：{detail}")
    except Exception as ex:
        bp.logger.exception("Word->PDF failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/pdf-to-word", methods=["GET", "POST"])
def pdf_to_word():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    if not file or not file.filename:
        return _render_error("请先选择 PDF 文件")

    src_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        out_path = convert_pdf_to_word(src_path)
        run_cleanup()
        return _send_output(out_path, "PDF 转 Word")
    except Exception as ex:
        bp.logger.exception("PDF->Word failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/pdf-merge", methods=["GET", "POST"])
def pdf_merge():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    files = [f for f in request.files.getlist("files") if f and f.filename]
    if len(files) < 2:
        return _render_error("PDF 合并至少需要上传 2 个文件")

    src_paths: list[Path] = []
    try:
        src_paths = [_save_upload(f, {".pdf"}) for f in files]
        out_path = merge_pdfs(src_paths)
        run_cleanup()
        return _send_output(out_path, "PDF 合并")
    except Exception as ex:
        bp.logger.exception("PDF merge failed")
        return _render_error(str(ex))
    finally:
        for p in src_paths:
            _cleanup_file(p)


@bp.route("/convert/pdf-split", methods=["GET", "POST"])
def pdf_split():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    ranges = request.form.get("ranges", "")
    if not file or not file.filename:
        return _render_error("请先选择要拆分的 PDF")

    src_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        split_files = split_pdf(src_path, ranges)
        zip_path = build_zip(split_files, "pdf_split")
        run_cleanup()
        return _send_output(zip_path, "PDF 拆分")
    except Exception as ex:
        bp.logger.exception("PDF split failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/pdf-compress", methods=["GET", "POST"])
def pdf_compress():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    level = request.form.get("level", "medium")
    if not file or not file.filename:
        return _render_error("请先选择要压缩的 PDF")

    src_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        out_path = compress_pdf(src_path, level)
        run_cleanup()
        return _send_output(out_path, "PDF 压缩")
    except subprocess.CalledProcessError as ex:
        detail = ex.stderr.strip() or ex.stdout.strip() or "PDF 压缩失败"
        bp.logger.error("PDF compress failed: %s", detail)
        return _render_error(f"PDF 压缩失败：{detail}")
    except Exception as ex:
        bp.logger.exception("PDF compress failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/batch", methods=["GET", "POST"])
def batch_convert():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    action = request.form.get("action", "")
    level = request.form.get("compress_level", "medium")
    files = [f for f in request.files.getlist("files") if f and f.filename]

    if action not in {"word_to_pdf", "pdf_to_word", "pdf_compress"}:
        return _render_error("批量处理类型无效")
    if not files:
        return _render_error("请至少选择一个文件")

    outputs = []
    errors = []
    src_paths: list[Path] = []

    for f in files:
        src_path = None
        try:
            if action == "word_to_pdf":
                src_path = _save_upload(f, {".doc", ".docx"})
                outputs.append(convert_word_to_pdf(src_path))
            elif action == "pdf_to_word":
                src_path = _save_upload(f, {".pdf"})
                outputs.append(convert_pdf_to_word(src_path))
            else:
                src_path = _save_upload(f, {".pdf"})
                outputs.append(compress_pdf(src_path, level))
        except Exception as ex:
            errors.append(f"{f.filename}: {ex}")
        finally:
            if src_path:
                src_paths.append(src_path)

    if not outputs:
        err_msg = "批量处理失败，未生成结果文件。"
        if errors:
            err_msg += " " + errors[0]
        return _render_error(err_msg)

    try:
        zip_path = build_zip(outputs, f"batch_{action}", errors=errors)
        run_cleanup()
        return _send_output(zip_path, "批量处理")
    except Exception as ex:
        bp.logger.exception("Batch convert failed")
        return _render_error(str(ex))
    finally:
        for p in src_paths:
            _cleanup_file(p)


# ---------------------------------------------------------------------------
# PDF 高级
# ---------------------------------------------------------------------------

@bp.route("/convert/pdf-watermark", methods=["GET", "POST"])
def pdf_watermark():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    image_file = request.files.get("watermark_image")
    text = (request.form.get("watermark_text") or "").strip()
    opacity_raw = request.form.get("opacity", "0.2")

    if not file or not file.filename:
        return _render_error("请先选择 PDF 文件")

    try:
        opacity = float(opacity_raw)
    except ValueError:
        return _render_error("透明度请输入 0.1 ~ 1.0 之间数字")

    opacity = max(0.1, min(1.0, opacity))

    src_path = None
    wm_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        wm_path = _save_optional_upload(image_file, IMAGE_EXTS)

        if not text and not wm_path:
            return _render_error("文字水印和图片水印至少填写一项")

        out_path = watermark_pdf(src_path, text, wm_path, opacity)
        run_cleanup()
        return _send_output(out_path, "PDF 水印")
    except Exception as ex:
        bp.logger.exception("PDF watermark failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)
        _cleanup_file(wm_path)


@bp.route("/convert/pdf-pages", methods=["GET", "POST"])
def pdf_pages():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    rotate_raw = request.form.get("rotate", "0")
    delete_ranges = request.form.get("delete_ranges", "")

    if not file or not file.filename:
        return _render_error("请先选择 PDF 文件")

    try:
        rotate_val = int(rotate_raw)
    except ValueError:
        return _render_error("旋转角度无效")

    src_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        out_path = process_pdf_pages(src_path, rotate_val, delete_ranges)
        run_cleanup()
        return _send_output(out_path, "PDF 页面处理")
    except Exception as ex:
        bp.logger.exception("PDF page process failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/pdf-encrypt", methods=["GET", "POST"])
def pdf_encrypt():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    password = (request.form.get("password") or "").strip()[:PASSWORD_MAX_LEN]

    if not file or not file.filename:
        return _render_error("请先选择 PDF 文件")

    src_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        out_path = encrypt_pdf(src_path, password)
        run_cleanup()
        return _send_output(out_path, "PDF 加密")
    except Exception as ex:
        bp.logger.exception("PDF encrypt failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/pdf-decrypt", methods=["GET", "POST"])
def pdf_decrypt():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    password = (request.form.get("password") or "").strip()[:PASSWORD_MAX_LEN]

    if not file or not file.filename:
        return _render_error("请先选择 PDF 文件")

    src_path = None
    try:
        src_path = _save_upload(file, {".pdf"})
        out_path = decrypt_pdf(src_path, password)
        run_cleanup()
        return _send_output(out_path, "PDF 解密")
    except Exception as ex:
        bp.logger.exception("PDF decrypt failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


# ---------------------------------------------------------------------------
# 图片与 OCR
# ---------------------------------------------------------------------------

@bp.route("/convert/image-to-pdf", methods=["GET", "POST"])
def image_to_pdf():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    files = [f for f in request.files.getlist("files") if f and f.filename]
    if not files:
        return _render_error("请至少上传 1 张图片")

    src_paths: list[Path] = []
    try:
        src_paths = [_save_upload(f, IMAGE_EXTS) for f in files]
        out_path = images_to_pdf(src_paths)
        run_cleanup()
        return _send_output(out_path, "图片转 PDF")
    except Exception as ex:
        bp.logger.exception("Image->PDF failed")
        return _render_error(str(ex))
    finally:
        for p in src_paths:
            _cleanup_file(p)


@bp.route("/convert/image-format", methods=["GET", "POST"])
def image_format():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    target_format = request.form.get("target_format", "png")

    if not file or not file.filename:
        return _render_error("请先选择图片文件")

    src_path = None
    try:
        src_path = _save_upload(file, IMAGE_EXTS)
        out_path = convert_image_format(src_path, target_format)
        run_cleanup()
        return _send_output(out_path, "图片格式转换")
    except Exception as ex:
        bp.logger.exception("Image format convert failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/image-compress", methods=["GET", "POST"])
def image_compress():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    quality_raw = request.form.get("quality", "75")

    if not file or not file.filename:
        return _render_error("请先选择图片文件")

    try:
        quality = int(quality_raw)
    except ValueError:
        return _render_error("质量参数无效")

    src_path = None
    try:
        src_path = _save_upload(file, IMAGE_EXTS)
        out_path = compress_image(src_path, quality)
        run_cleanup()
        return _send_output(out_path, "图片压缩")
    except Exception as ex:
        bp.logger.exception("Image compress failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/extract-text", methods=["GET", "POST"])
def extract_text():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    if not file or not file.filename:
        return _render_error("请先选择 PDF 或 Word 文件")

    src_path = None
    try:
        ext = Path(file.filename).suffix.lower()
        if ext == ".pdf":
            src_path = _save_upload(file, {".pdf"})
            text = extract_text_from_pdf(src_path)
        elif ext == ".docx":
            src_path = _save_upload(file, {".docx"})
            text = extract_text_from_word(src_path)
        else:
            return _render_error("仅支持 .pdf / .docx")

        out_path = save_text_to_file(text, f"{src_path.stem}_text")
        run_cleanup()
        return _send_output(out_path, "文本提取")
    except Exception as ex:
        bp.logger.exception("Text extract failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)


@bp.route("/convert/ocr", methods=["GET", "POST"])
def ocr_convert():
    if request.method == "GET":
        return redirect(url_for("convert.index"))

    file = request.files.get("file")
    lang = request.form.get("lang", "eng")

    if not file or not file.filename:
        return _render_error("请先选择图片或 PDF 文件")

    src_path = None
    try:
        ext = Path(file.filename).suffix.lower()
        if ext == ".pdf":
            src_path = _save_upload(file, {".pdf"})
            text = ocr_pdf_to_text(src_path, lang)
        elif ext in IMAGE_EXTS:
            src_path = _save_upload(file, IMAGE_EXTS)
            text = ocr_image_to_text(src_path, lang)
        else:
            return _render_error("OCR 仅支持 PDF 或图片文件")

        out_path = save_text_to_file(text, f"{src_path.stem}_ocr")
        run_cleanup()
        return _send_output(out_path, "OCR 识别")
    except subprocess.CalledProcessError as ex:
        detail = ex.stderr.strip() or ex.stdout.strip() or "OCR 识别失败"
        bp.logger.error("OCR failed: %s", detail)
        return _render_error(f"OCR 识别失败：{detail}")
    except Exception as ex:
        bp.logger.exception("OCR convert failed")
        return _render_error(str(ex))
    finally:
        _cleanup_file(src_path)
