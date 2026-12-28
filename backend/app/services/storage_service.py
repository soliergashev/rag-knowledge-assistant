import uuid

from supabase import Client

from app.config import get_settings
from app.services.hashing_service import compute_content_hash


def download_file(sb: Client, path: str, content_hash: str | None) -> bytes:
    """The stored file, in exactly the version that `content_hash` describes.

    Supabase serves files through a cache, which can return the previous version long
    after a file was replaced. The version in the address makes it a different entry.
    """
    version = content_hash or uuid.uuid4().hex
    bucket = sb.storage.from_(get_settings().STORAGE_BUCKET)
    data = bucket.download(path, query_params={"v": version})
    if content_hash and compute_content_hash(data) != content_hash:
        raise ValueError("The stored file is not the latest version. Upload it again.")
    return data
