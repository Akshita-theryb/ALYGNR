import asyncio
import uuid
from collections.abc import AsyncIterable
from pathlib import Path

from app.core.config import settings
from app.services.exceptions import FileTooLargeError, InvalidInputError


def _path_for(storage_key: str) -> Path:
    return settings.UPLOAD_DIR / storage_key


def file_too_large() -> FileTooLargeError:
    return FileTooLargeError(f"Files can be up to {settings.MAX_UPLOAD_MB} MB.")


def max_upload_bytes() -> int:
    return settings.MAX_UPLOAD_MB * 1024 * 1024


async def save_file(workspace_id: uuid.UUID, chunks: AsyncIterable[bytes]) -> tuple[str, int]:
    """Write the chunks to disk and return the storage key and size.

    The key is random, so the user's file name never becomes part of a path.
    A failed or cancelled upload leaves no file behind.
    """
    storage_key = f"{workspace_id}/{uuid.uuid4()}"
    path = _path_for(storage_key)
    await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
    size = 0
    try:
        with path.open("wb") as file:
            async for chunk in chunks:
                size += len(chunk)
                if size > max_upload_bytes():
                    raise file_too_large()
                await asyncio.to_thread(file.write, chunk)
        if size == 0:
            raise InvalidInputError("The file is empty.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return storage_key, size


async def delete_file(storage_key: str) -> None:
    await asyncio.to_thread(_path_for(storage_key).unlink, missing_ok=True)
