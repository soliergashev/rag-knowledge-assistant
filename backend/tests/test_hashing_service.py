from app.services.hashing_service import compute_content_hash


def test_compute_content_hash_deterministic() -> None:
    blob = b"hello world"
    assert compute_content_hash(blob) == compute_content_hash(blob)


def test_compute_content_hash_distinguishes_inputs() -> None:
    assert compute_content_hash(b"a") != compute_content_hash(b"b")
    # Single-byte change at the end still flips the hash.
    assert compute_content_hash(b"hello world") != compute_content_hash(b"hello worlD")


def test_compute_content_hash_format() -> None:
    h = compute_content_hash(b"x")
    assert h.startswith("sha256:")
    assert len(h) == len("sha256:") + 64
    assert all(c in "0123456789abcdef" for c in h.removeprefix("sha256:"))
