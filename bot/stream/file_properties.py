import hashlib
import hmac
import logging
import os
import re
import time
from dataclasses import dataclass

from pyrogram import Client
from pyrogram.types import Message

from .config import StreamConfig

logger = logging.getLogger(__name__)


@dataclass
class FileInfo:
    """Información de un archivo de Telegram necesaria para el streaming."""

    __slots__ = (
        "duration",
        "file_id",
        "file_name",
        "file_size",
        "message_id",
        "mime_type",
    )

    file_size: int
    mime_type: str
    file_name: str
    file_id: str
    message_id: int
    duration: int  # in seconds


def get_file_info(message: Message) -> FileInfo | None:
    """Extrae FileInfo de un mensaje de Pyrogram."""

    if message.document:
        media = message.document
        return FileInfo(
            file_size=media.file_size,
            mime_type=media.mime_type or "application/octet-stream",
            file_name=media.file_name or f"document_{message.id}",
            file_id=media.file_id,
            message_id=message.id,
            duration=0,
        )
    elif message.video:
        media = message.video
        patron = r"video_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}"

        name = media.file_name or f"video_{message.id}.mp4"
        if media.file_name:
            base_name = os.path.splitext(media.file_name)[0]
            if re.match(patron, base_name):
                name = "video.mp4"

        return FileInfo(
            file_size=media.file_size,
            mime_type=media.mime_type or "video/mp4",
            file_name=name,
            file_id=media.file_id,
            message_id=message.id,
            duration=getattr(media, "duration", 0),
        )
    elif message.audio:
        media = message.audio
        return FileInfo(
            file_size=media.file_size,
            mime_type=media.mime_type or "audio/mpeg",
            file_name=media.file_name or f"audio_{message.id}.mp3",
            file_id=media.file_id,
            message_id=message.id,
            duration=getattr(media, "duration", 0),
        )
    elif message.photo:
        photo = message.photo
        return FileInfo(
            file_size=photo.file_size,
            mime_type="image/jpeg",
            file_name=f"photo_{message.id}.jpg",
            file_id=photo.file_id,
            message_id=message.id,
            duration=0,
        )
    elif message.voice:
        media = message.voice
        return FileInfo(
            file_size=media.file_size,
            mime_type=media.mime_type or "audio/ogg",
            file_name=f"voice_{message.id}.ogg",
            file_id=media.file_id,
            message_id=message.id,
            duration=getattr(media, "duration", 0),
        )
    elif message.video_note:
        media = message.video_note
        return FileInfo(
            file_size=media.file_size,
            mime_type="video/mp4",
            file_name=f"videonote_{message.id}.mp4",
            file_id=media.file_id,
            message_id=message.id,
            duration=getattr(media, "duration", 0),
        )

    return None


async def get_file_info_by_id(
    client: Client, chat_id: int, message_id: int
) -> FileInfo | None:
    """Obtiene FileInfo de un mensaje por su ID."""
    message = await client.get_messages(chat_id, message_id)
    if not message or message.empty:
        return None
    return get_file_info(message)


def pack_file(
    file_name: str,
    file_size: int,
    mime_type: str,
    message_id: int,
    expires_at: int | None = None,
) -> str:
    """Firma las propiedades del archivo con HMAC-SHA256 y STREAM_SECRET.

    Si `expires_at` no es None se firma tambien la caducidad, de modo que un
    token no se pueda reutilizar con otra fecha. El resultado es el token que
    autoriza la descarga, por eso no se loguea.
    """
    payload = "\0".join([file_name, str(file_size), mime_type, str(message_id)])

    if expires_at is not None:
        payload = f"{payload}\0{expires_at}"

    return hmac.new(
        StreamConfig.SECRET.encode(encoding="utf-8"),
        payload.encode(encoding="utf-8"),
        hashlib.sha256,
    ).hexdigest()


def get_short_hash(full_hash: str) -> str:
    """Retorna los primeros N caracteres del hash."""
    return full_hash[: StreamConfig.HASH_LENGTH]


def build_token(file_info: FileInfo) -> tuple[str, int | None]:
    """Devuelve (token, caducidad) para un archivo.

    Con `STREAM_TOKEN_TTL` a 0 el token no caduca (compatibilidad con enlaces
    antiguos); con un valor > 0 caduca a esa cantidad de segundos.
    """
    expires_at = None

    if StreamConfig.TOKEN_TTL > 0:
        expires_at = int(time.time()) + StreamConfig.TOKEN_TTL

    full_hash = pack_file(
        file_info.file_name,
        file_info.file_size,
        file_info.mime_type,
        file_info.message_id,
        expires_at=expires_at,
    )

    return get_short_hash(full_hash), expires_at


def verify_token(file_info: FileInfo, token: str | None, expires_at: int | None) -> bool:
    """Valida el token de un enlace, incluida su caducidad."""
    if not token:
        return False

    if StreamConfig.TOKEN_TTL > 0 and (
        expires_at is None or expires_at < int(time.time())
    ):
        return False

    expected = get_short_hash(
        pack_file(
            file_info.file_name,
            file_info.file_size,
            file_info.mime_type,
            file_info.message_id,
            expires_at=expires_at,
        )
    )

    return hmac.compare_digest(expected, token)
