import os
import re
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader

from .base import MediaStorage


class CloudinaryStorage(MediaStorage):
    def __init__(self, cloud_name=None, api_key=None, api_secret=None):
        self.cloud_name = cloud_name or os.getenv("CLOUDINARY_CLOUD_NAME")
        self.api_key = api_key or os.getenv("CLOUDINARY_API_KEY")
        self.api_secret = api_secret or os.getenv("CLOUDINARY_API_SECRET")

    def _configure(self):
        if not all([self.cloud_name, self.api_key, self.api_secret]):
            raise RuntimeError("Cloudinary credentials are not configured.")

        cloudinary.config(
            cloud_name=self.cloud_name,
            api_key=self.api_key,
            api_secret=self.api_secret,
            secure=True,
        )

    def upload(self, file, folder, transformation=None):
        self._configure()

        options = {"folder": folder, "resource_type": "image"}
        if transformation:
            options["transformation"] = transformation

        return cloudinary.uploader.upload(file, **options)["secure_url"]

    def delete(self, url, allowed_prefix):
        if not url:
            return False

        parsed = urlparse(url)
        if parsed.netloc != "res.cloudinary.com":
            return False
        if "/image/upload/" not in parsed.path:
            return False

        parts = parsed.path.split("/image/upload/", 1)[1].split("/")

        # Drop the version segment (for example, v1234567890).
        if parts and re.fullmatch(r"v\d+", parts[0]):
            parts = parts[1:]

        public_id = re.sub(r"\.[^.]+$", "", "/".join(parts))

        if not public_id.startswith(allowed_prefix):
            return False

        self._configure()
        result = cloudinary.uploader.destroy(
            public_id, resource_type="image", invalidate=True
        )
        return result.get("result") == "ok"
