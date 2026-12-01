import os
import re
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader


def configure_cloudinary():
    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME")
    api_key = os.getenv("CLOUDINARY_API_KEY")
    api_secret = os.getenv("CLOUDINARY_API_SECRET")

    if not all([cloud_name, api_key, api_secret]):
        raise RuntimeError("Cloudinary credentials are not configured.")

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def upload_avatar(image):
    configure_cloudinary()

    result = cloudinary.uploader.upload(
        image,
        folder="cinefilm/avatars",
        resource_type="image",
        transformation=[
            {
                "width": 512,
                "height": 512,
                "crop": "fill",
                "gravity": "face",
            }
        ],
    )

    return result["secure_url"]


def delete_avatar(image_url):
    if not image_url:
        return False

    configure_cloudinary()

    parsed_url = urlparse(image_url)

    if parsed_url.netloc != "res.cloudinary.com":
        return False

    if "/image/upload/" not in parsed_url.path:
        return False

    public_id = parsed_url.path.split("/image/upload/", 1)[1]

    # Remove transformation parameters if present.
    public_id = public_id.split("/") 

    # Remove Cloudinary version (for example, v1234567890).
    if public_id and re.fullmatch(r"v\d+", public_id[0]):
        public_id = public_id[1:]

    public_id = "/".join(public_id)

    # Remove file extension.
    public_id = re.sub(r"\.[^.]+$", "", public_id)

    # Only allow deletion from CINEFILM's avatar folder.
    if not public_id.startswith("cinefilm/avatars/"):
        return False

    result = cloudinary.uploader.destroy(
        public_id,
        resource_type="image",
        invalidate=True,
    )

    return result.get("result") == "ok"