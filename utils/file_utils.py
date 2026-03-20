import shutil
import uuid
import zipfile
from pathlib import Path

from werkzeug.utils import secure_filename

from config import UPLOAD_DIR, IMAGE_EXTS


def _unique_name(filename: str) -> str:
    safe = secure_filename(filename)
    stem = Path(safe).stem or "file"
    suffix = Path(safe).suffix
    return f"{stem}_{uuid.uuid4().hex[:8]}{suffix}"


def _save_upload(file_storage, allowed_exts: set[str]) -> Path:
    ext = Path(file_storage.filename).suffix.lower()
    if ext not in allowed_exts:
        allow_desc = " / ".join(sorted(allowed_exts))
        raise RuntimeError(f"仅支持 {allow_desc}")

    saved_name = _unique_name(file_storage.filename)
    src_path = UPLOAD_DIR / saved_name
    file_storage.save(src_path)
    return src_path


def _save_optional_upload(file_storage, allowed_exts: set[str]) -> Path | None:
    if not file_storage or not file_storage.filename:
        return None
    return _save_upload(file_storage, allowed_exts)


def build_zip(files: list[Path], name_prefix: str, errors: list[str] | None = None) -> Path:
    from config import OUTPUT_DIR
    zip_path = OUTPUT_DIR / f"{name_prefix}_{uuid.uuid4().hex[:8]}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)
        if errors:
            zf.writestr("errors.txt", "\n".join(errors))
    return zip_path


def ensure_command(command: str, install_hint: str) -> str:
    """检查系统命令是否存在，不存在则抛出 RuntimeError。返回命令完整路径。"""
    path = shutil.which(command)
    if not path:
        raise RuntimeError(f"未检测到 {command}。请安装：{install_hint}")
    return path
