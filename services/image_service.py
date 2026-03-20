"""图片处理服务：图片→PDF、格式转换、压缩"""
import uuid
from pathlib import Path

from PIL import Image

from config import OUTPUT_DIR, IMAGE_EXTS


def images_to_pdf(src_paths: list[Path]) -> Path:
    if not src_paths:
        raise RuntimeError("请至少上传 1 张图片")

    images = []
    try:
        for p in src_paths:
            with Image.open(p) as im:
                images.append(im.convert("RGB"))

        out_path = OUTPUT_DIR / f"images_to_pdf_{uuid.uuid4().hex[:8]}.pdf"
        head, tail = images[0], images[1:]
        head.save(out_path, "PDF", save_all=True, append_images=tail, resolution=100.0)
        return out_path
    finally:
        for im in images:
            im.close()


def convert_image_format(src_path: Path, target_format: str) -> Path:
    target = (target_format or "").lower()
    ext_map = {"jpg": ".jpg", "jpeg": ".jpg", "png": ".png", "webp": ".webp"}
    format_map = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP"}

    if target not in ext_map:
        raise RuntimeError("目标格式仅支持 jpg / png / webp")

    out_path = OUTPUT_DIR / f"{src_path.stem}_to_{target}_{uuid.uuid4().hex[:6]}{ext_map[target]}"

    with Image.open(src_path) as im:
        if target in {"jpg", "jpeg"} and im.mode not in {"RGB", "L"}:
            im = im.convert("RGB")

        save_kwargs = {}
        if target in {"jpg", "jpeg", "webp"}:
            save_kwargs["quality"] = 90

        im.save(out_path, format=format_map[target], **save_kwargs)

    return out_path


def compress_image(src_path: Path, quality: int) -> Path:
    ext = src_path.suffix.lower()
    if ext not in IMAGE_EXTS:
        raise RuntimeError("仅支持常见图片格式")

    q = max(20, min(95, int(quality)))
    out_path = OUTPUT_DIR / f"{src_path.stem}_compressed_{q}_{uuid.uuid4().hex[:6]}{ext}"

    with Image.open(src_path) as im:
        if ext in {".jpg", ".jpeg"}:
            if im.mode not in {"RGB", "L"}:
                im = im.convert("RGB")
            im.save(out_path, format="JPEG", quality=q, optimize=True)
        elif ext == ".png":
            compress_level = max(0, min(9, int((100 - q) / 10)))
            im.save(out_path, format="PNG", optimize=True, compress_level=compress_level)
        elif ext == ".webp":
            im.save(out_path, format="WEBP", quality=q)
        else:
            im.save(out_path)

    return out_path
