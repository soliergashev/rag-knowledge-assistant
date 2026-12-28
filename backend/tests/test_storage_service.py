from types import SimpleNamespace

import pytest

from app.services.hashing_service import compute_content_hash
from app.services.storage_service import download_file


class CachingStorage:
    """Like Supabase: an address that was read before keeps returning the same bytes."""

    def __init__(self) -> None:
        self.stored, self.cache = b"", {}
        self.storage = SimpleNamespace(from_=lambda _: self)

    def download(self, path, query_params):
        return self.cache.setdefault((path, *query_params.values()), self.stored)


def test_a_replaced_file_is_read_in_its_new_version() -> None:
    sb = CachingStorage()
    for data in (b"one", b"two", b"one"):
        sb.stored = data
        assert download_file(sb, "a.txt", compute_content_hash(data)) == data
        assert download_file(sb, "a.txt", None) == data


def test_a_file_that_is_not_the_expected_version_is_refused() -> None:
    sb = CachingStorage()
    sb.stored = b"old"
    with pytest.raises(ValueError, match="not the latest version"):
        download_file(sb, "a.txt", compute_content_hash(b"new"))
