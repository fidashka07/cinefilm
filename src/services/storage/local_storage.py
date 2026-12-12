import uuid
from pathlib import Path

from .base import MediaStorage


class LocalStorage(MediaStorage):
    """Saves files to disk. Handy for development without Cloudinary."""

    def __init__(self, root, url_prefix="/static/uploads"):
        self.root = Path(root)
        self.url_prefix = url_prefix.rstrip("/")

    def upload(self, file, folder, transformation=None):
        suffix = Path(getattr(file, "filename", "") or "").suffix.lower()
        name = f"{uuid.uuid4().hex}{suffix}"
        target = self.root / folder
        target.mkdir(parents=True, exist_ok=True)
        file.save(target / name)
        return f"{self.url_prefix}/{folder}/{name}"

    def delete(self, url, allowed_prefix):
        if not url or not url.startswith(self.url_prefix + "/"):
            return False

        relative = url[len(self.url_prefix) + 1:]
        if not relative.startswith(allowed_prefix):
            return False

        path = (self.root / relative).resolve()
        if self.root.resolve() not in path.parents or not path.is_file():
            return False

        path.unlink()
        return True
