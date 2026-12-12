from abc import ABC, abstractmethod


class MediaStorage(ABC):
    """Strategy interface: where uploaded images live.

    Routes and services depend on this interface only, so the backing
    service (Cloudinary, local disk, a test fake) can change without
    touching any route code.
    """

    @abstractmethod
    def upload(self, file, folder, transformation=None):
        """Store ``file`` under ``folder`` and return its public URL."""

    @abstractmethod
    def delete(self, url, allowed_prefix):
        """Delete the asset behind ``url``.

        Only assets whose stored id starts with ``allowed_prefix`` may be
        removed. Returns True when something was deleted.
        """
