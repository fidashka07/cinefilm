import io

import pytest
from werkzeug.datastructures import FileStorage

from src.services.avatar_storage import (
    delete_avatar,
    upload_avatar,
    upload_social_media,
)
from src.services.storage import LocalStorage, MediaStorage, get_storage


class FakeStorage(MediaStorage):
    def __init__(self):
        self.uploaded = []
        self.deleted = []

    def upload(self, file, folder, transformation=None):
        self.uploaded.append((folder, transformation))
        return f"https://fake.test/{folder}/file.png"

    def delete(self, url, allowed_prefix):
        self.deleted.append((url, allowed_prefix))
        return True


@pytest.fixture
def fake(app):
    storage = FakeStorage()
    app.config["MEDIA_STORAGE"] = storage
    return storage


def make_file(name="a.png", mimetype="image/png", data=b"x"):
    return FileStorage(io.BytesIO(data), filename=name, content_type=mimetype)


def test_upload_avatar_uses_injected_strategy(app, fake):
    url = upload_avatar(make_file())
    assert url == "https://fake.test/cinefilm/avatars/file.png"
    assert fake.uploaded[0][1][0]["width"] == 512


def test_delete_avatar_scopes_to_avatar_folder(app, fake):
    assert delete_avatar("https://fake.test/x.png") is True
    assert fake.deleted == [("https://fake.test/x.png", "cinefilm/avatars/")]


def test_social_media_keeps_validation(app, fake):
    url, kind = upload_social_media(make_file("a.gif", "image/gif"), "f")
    assert kind == "gif" and url.endswith("file.png")

    with pytest.raises(ValueError):
        upload_social_media(make_file("a.exe", "image/png"), "f")
    with pytest.raises(ValueError):
        upload_social_media(make_file("a.png", "image/gif"), "f")


def test_factory_selects_backend(app, tmp_path):
    app.config["LOCAL_UPLOAD_DIR"] = str(tmp_path)
    app.config["STORAGE_BACKEND"] = "local"
    assert isinstance(get_storage(), LocalStorage)

    app.config["STORAGE_BACKEND"] = "nope"
    with pytest.raises(RuntimeError):
        get_storage()


def test_local_storage_roundtrip(tmp_path):
    storage = LocalStorage(tmp_path)
    url = storage.upload(make_file(), "cinefilm/avatars")
    assert url.startswith("/static/uploads/cinefilm/avatars/")
    assert storage.delete(url, "cinefilm/avatars/") is True
    assert storage.delete(url, "cinefilm/avatars/") is False
    assert storage.delete("/static/uploads/../../etc/passwd", "") is False
