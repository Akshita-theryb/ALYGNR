import ipaddress
import mimetypes
import re
import uuid
from collections.abc import AsyncIterable, Sequence

from pydantic import HttpUrl, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import FILE_NAME_MAX_LENGTH, LINK_PLATFORMS
from app.models import Source, SourceContent
from app.models.enums import SourceKind
from app.services import storage
from app.services.exceptions import InvalidInputError, NotFoundError, WorkflowError
from app.services.workflow import lock_build_for_sources, record_activity


def _link_type(host: str) -> str:
    """Name the platform a link is on, such as LinkedIn, or "Website" for any other site."""
    host = host.lower()
    for label, domains in LINK_PLATFORMS:
        if any(host == domain or host.endswith(f".{domain}") for domain in domains):
            return label
    return "Website"


def _is_ip_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True


def _parse_link(value: str) -> tuple[str, str, str]:
    """Return the full URL, the short name shown in the app, and the host."""
    value = value.strip()
    if "://" not in value:
        value = f"https://{value}"
    try:
        url = HttpUrl(value)
    except ValidationError:
        raise InvalidInputError("Enter a valid web address.") from None

    host = url.host or ""
    if url.username or url.password or "." not in host or _is_ip_address(host):
        raise InvalidInputError("Enter a public web address, such as example.com.")

    default_port = 443 if url.scheme == "https" else 80
    port = "" if url.port in (None, default_port) else f":{url.port}"
    path = (url.path or "").rstrip("/")
    query = f"?{url.query}" if url.query else ""
    name = f"{host}{port}{path}{query}"
    return f"{url.scheme}://{name}", name, host


def _clean_file_name(value: str) -> str:
    name = re.split(r"[\\/]", value)[-1]
    name = "".join(character for character in name if character.isprintable()).strip()
    if not name.strip("."):
        raise InvalidInputError("The file needs a name.")
    if len(name) > FILE_NAME_MAX_LENGTH:
        raise InvalidInputError("The file name is too long.")
    return name


async def _check_room_for_one_more(session: AsyncSession, workspace_id: uuid.UUID) -> None:
    count = await session.scalar(
        select(func.count()).select_from(Source).where(Source.workspace_id == workspace_id)
    )
    if count >= settings.MAX_SOURCES:
        raise WorkflowError(f"You can add up to {settings.MAX_SOURCES} links and files.")


async def list_sources(session: AsyncSession, workspace_id: uuid.UUID) -> Sequence[Source]:
    result = await session.scalars(
        select(Source)
        .where(Source.workspace_id == workspace_id)
        .order_by(Source.added_at, Source.id)
    )
    return result.all()


async def add_link(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, link: str
) -> Source:
    url, name, host = _parse_link(link)
    build = await lock_build_for_sources(session, workspace_id)
    await _check_room_for_one_more(session, workspace_id)
    existing = await session.scalar(
        select(Source.id).where(
            Source.workspace_id == workspace_id,
            Source.kind == SourceKind.LINK,
            Source.name == name,
        )
    )
    if existing:
        raise WorkflowError("This link is already added.")

    source = Source(
        workspace_id=workspace_id,
        kind=SourceKind.LINK,
        type=_link_type(host),
        name=name,
        url=url,
        added_by=user_id,
    )
    session.add(source)
    record_activity(build)
    await session.commit()
    return source


async def add_file(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    file_name: str,
    chunks: AsyncIterable[bytes],
) -> Source:
    """Save the upload, then record it.

    The transaction is closed during the upload, so a slow one does not hold a
    database connection. The build is checked again afterwards.
    """
    name = _clean_file_name(file_name)
    await lock_build_for_sources(session, workspace_id)
    await _check_room_for_one_more(session, workspace_id)
    await session.commit()

    storage_key, size = await storage.save_file(workspace_id, chunks)
    try:
        build = await lock_build_for_sources(session, workspace_id)
        await _check_room_for_one_more(session, workspace_id)
        source = Source(
            workspace_id=workspace_id,
            kind=SourceKind.FILE,
            type="Document",
            name=name,
            storage_key=storage_key,
            mime_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
            size_bytes=size,
            added_by=user_id,
        )
        session.add(source)
        record_activity(build)
        await session.commit()
    except BaseException:
        await storage.delete_file(storage_key)
        raise
    return source


async def remove_source(
    session: AsyncSession, workspace_id: uuid.UUID, source_id: uuid.UUID
) -> None:
    build = await lock_build_for_sources(session, workspace_id)
    source = await session.scalar(
        select(Source).where(Source.id == source_id, Source.workspace_id == workspace_id)
    )
    if source is None:
        raise NotFoundError("This link or file was not found.")
    storage_key = source.storage_key
    await session.execute(delete(SourceContent).where(SourceContent.source_id == source.id))
    await session.delete(source)
    record_activity(build)
    await session.commit()
    if storage_key:
        await storage.delete_file(storage_key)
