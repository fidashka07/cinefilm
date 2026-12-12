"""Public upload helpers. Storage details live behind MediaStorage."""

from src.services.storage import get_storage

AVATAR_FOLDER = "cinefilm/avatars"
AVATAR_TRANSFORMATION = [
    {"width": 512, "height": 512, "crop": "fill", "gravity": "face"}
]


def upload_avatar(image):
    return get_storage().upload(
        image, AVATAR_FOLDER, transformation=AVATAR_TRANSFORMATION
    )


def delete_avatar(image_url):
    return get_storage().delete(image_url, AVATAR_FOLDER + "/")


SOCIAL_MEDIA_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}
SOCIAL_MEDIA_MAX_SIZE = 5 * 1024 * 1024


def upload_social_media(file, folder):
    """Upload a validated image/GIF for comments or direct messages."""
    if not file or not file.filename:
        raise ValueError("Choose an image or GIF first.")

    filename = file.filename.lower()
    extension = filename.rsplit(".", 1)[-1] if "." in filename else ""

    if extension not in SOCIAL_MEDIA_EXTENSIONS:
        raise ValueError("Only JPG, PNG, WEBP and GIF files are allowed.")

    content = file.stream.read(SOCIAL_MEDIA_MAX_SIZE + 1)
    file.stream.seek(0)

    if not content:
        raise ValueError("The selected file is empty.")

    if len(content) > SOCIAL_MEDIA_MAX_SIZE:
        raise ValueError("Images and GIFs must be 5 MB or smaller.")

    allowed_mimes = {
        "jpg": {"image/jpeg"},
        "jpeg": {"image/jpeg"},
        "png": {"image/png"},
        "webp": {"image/webp"},
        "gif": {"image/gif"},
    }

    if file.mimetype not in allowed_mimes[extension]:
        raise ValueError("The file type does not match its extension.")

    url = get_storage().upload(file, folder)

    return url, ("gif" if extension == "gif" else "image")
