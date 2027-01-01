import asyncio
import logging
import os
import random

from opensubtitlescom import OpenSubtitles, OpenSubtitlesException

# Logger
logger = logging.getLogger(__name__)


def _api_keys() -> list[str]:
    raw = os.getenv("OPENSUBTITLES_KEYS") or ""
    return [key.strip() for key in raw.split(",") if key.strip()]


def _search(query: str, lang: str) -> tuple[list, OpenSubtitles] | None:
    """Busqueda sincrona: opensubtitlescom es una libreria bloqueante."""
    api_keys = _api_keys()

    if not api_keys:
        logger.error("OPENSUBTITLES_KEYS no esta definida: no se pueden buscar subtitulos")
        return None

    client = OpenSubtitles("TitiLM10 XDDD v0.0.1", api_key=random.choice(api_keys))
    client.login(
        os.getenv("OPENSUBTITLE_USERNAME"),
        os.getenv("OPENSUBTITLE_PASSWORD"),
    )

    response = client.search(query=query, languages=lang)

    return list(response.data), client


async def subs(query: str, lang: str) -> tuple[list, OpenSubtitles] | None:
    """Busca subtitulos sin bloquear el event loop.

    Devuelve (resultados, cliente). El cliente se guarda por usuario para que
    la descarga use la sesion de quien busco y no una global compartida.
    """
    try:
        return await asyncio.to_thread(_search, query, lang)
    except OpenSubtitlesException:
        logger.exception("Error en la busqueda de subtitulos")
        return None


def download_subs(client: OpenSubtitles, file_id: str) -> str | None:
    """Descarga un subtitulo. Es bloqueante: llamar con asyncio.to_thread."""
    try:
        return client.download_and_save(file_id)
    except OpenSubtitlesException:
        logger.exception("Error al descargar el subtitulo")
        return None
