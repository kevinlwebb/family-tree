"""Safe image upload processing, resizing, EXIF stripping, and cleanup."""

from __future__ import annotations

import uuid
from pathlib import Path

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.datastructures import FileStorage


class MediaValidationError(ValueError):
    """Raised when an uploaded image fails validation."""


def _allowed_extension(filename: str) -> str:
    if "." not in filename:
        raise MediaValidationError("Uploaded file must have a valid image extension.")
    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config["ALLOWED_IMAGE_EXTENSIONS"]
    if ext not in allowed:
        allowed_list = ", ".join(sorted(allowed))
        raise MediaValidationError(f"Unsupported image type '.{ext}'. Allowed: {allowed_list}.")
    return ext


def save_uploaded_image(file_storage: FileStorage) -> str:
    """Validate, auto-orient, resize, strip EXIF, and persist an uploaded image.

    Returns the generated unique filename stored inside ``UPLOAD_FOLDER``.
    """
    if not file_storage or not file_storage.filename:
        raise MediaValidationError("No image file provided.")

    ext = _allowed_extension(file_storage.filename)
    max_dim = int(current_app.config.get("MAX_IMAGE_DIMENSION", 1600))
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)

    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.verify()

        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            if ext in {"jpg", "jpeg"}:
                out_ext = "jpg"
                out_format = "JPEG"
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                save_kwargs = {"quality": 88, "optimize": True}
            elif ext == "png":
                out_ext = "png"
                out_format = "PNG"
                save_kwargs = {"optimize": True}
            elif ext == "webp":
                out_ext = "webp"
                out_format = "WEBP"
                save_kwargs = {"quality": 88}
            else:
                out_ext = "gif"
                out_format = "GIF"
                save_kwargs = {}

            filename = f"{uuid.uuid4().hex}.{out_ext}"
            dest = upload_dir / filename
            img.save(dest, format=out_format, **save_kwargs)
            return filename
    except (UnidentifiedImageError, OSError) as exc:
        raise MediaValidationError("The uploaded file is not a valid image.") from exc


def delete_uploaded_image(filename: str | None) -> None:
    """Remove an uploaded image file from disk if it exists."""
    if not filename:
        return
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target = (upload_dir / Path(filename).name).resolve()
    if target.parent == upload_dir and target.is_file():
        target.unlink(missing_ok=True)
