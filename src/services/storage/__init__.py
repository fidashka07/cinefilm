from flask import current_app

from .base import MediaStorage
from .cloudinary_storage import CloudinaryStorage
from .local_storage import LocalStorage

__all__ = ["MediaStorage", "CloudinaryStorage", "LocalStorage", "get_storage"]


def get_storage() -> MediaStorage:
    """Factory: pick the storage strategy from app config.

    Set ``STORAGE_BACKEND`` to "cloudinary" (default) or "local".
    A ready-made ``MEDIA_STORAGE`` instance in config wins, which is how
    tests inject a fake.
    """
    config = current_app.config

    instance = config.get("MEDIA_STORAGE")
    if instance is not None:
        return instance

    backend = config.get("STORAGE_BACKEND", "cloudinary")

    if backend == "local":
        root = config.get("LOCAL_UPLOAD_DIR") or (
            current_app.static_folder + "/uploads"
        )
        return LocalStorage(root)

    if backend == "cloudinary":
        return CloudinaryStorage()

    raise RuntimeError(f"Unknown STORAGE_BACKEND: {backend!r}")
