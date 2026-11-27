import logging
import os
import secrets

from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# El .env vive en bot/core/.env, no en la raiz: load_dotenv() sin ruta solo
# busca en el CWD (y hacia arriba), asi que en Docker/local no lo encontraba y
# el bot moria al importar por STREAM_BIN_CHANNEL ausente. La ruta se calcula
# desde este archivo (bot/stream/config.py -> bot/core/.env) para que funcione
# sin importar el directorio desde el que se arranque.
_ENV_PATH = Path(__file__).resolve().parents[1] / "core" / ".env"

if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH)
else:
    logger.warning("No se encontro %s; se usan las variables ya exportadas", _ENV_PATH)
    load_dotenv()


def _int_env(name: str, default: int | None = None) -> int:
    """Lee un entero del entorno con un error legible en vez de TypeError."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        if default is not None:
            return default
        error_message = (
            f"Falta la variable de entorno {name}. Definela en bot/core/.env (ver README.md)."
        )
        raise RuntimeError(error_message)
    try:
        return int(raw)
    except ValueError as error:
        error_message = (
            f"La variable de entorno {name} debe ser un numero entero, no {raw!r}."
        )
        raise RuntimeError(error_message) from error


_SECRET_FROM_ENV = os.getenv("STREAM_SECRET")

if not _SECRET_FROM_ENV:
    logger.warning(
        "STREAM_SECRET no definido: se usa uno aleatorio por proceso y los enlaces "
        "de stream dejan de valer al reiniciar el bot."
    )


class StreamConfig:
    """Configuración del servidor de streaming."""

    PORT: int = _int_env("STREAM_PORT", 8080)
    BIND_ADDRESS: str = os.getenv("STREAM_BIND", "0.0.0.0")
    BIN_CHANNEL: int = _int_env("STREAM_BIN_CHANNEL")
    # 16 hex = 64 bits de firma. Con 6 (24 bits) el token se podia adivinar.
    HASH_LENGTH: int = _int_env("STREAM_HASH_LENGTH", 16)
    # Caducidad del token en segundos. 0 = no caduca (enlaces permanentes);
    # cualquier otro valor obliga a que el enlace lleve ?exp= y se valide.
    TOKEN_TTL: int = _int_env("STREAM_TOKEN_TTL", 24 * 60 * 60)
    CHUNK_SIZE: int = 1024 * 1024
    CACHE_SIZE: int = 128
    REQUEST_LIMIT: int = 5

    # Secreto con el que se firman los tokens (HMAC-SHA256).
    SECRET: str = _SECRET_FROM_ENV or secrets.token_hex(32)

    MAX_CACHE_BYTES: int = _int_env("STREAM_MAX_CACHE_BYTES", 200 * 1024 * 1024)
    PREFETCH_COUNT: int = _int_env("STREAM_PREFETCH_COUNT", 15)
    SLEEP_THRESHOLD: int = _int_env("STREAM_SLEEP_THRESHOLD", 30)

    # --- Estabilidad ante mala conexión / errores de Telegram ---
    # Reintentos con backoff exponencial para cada chunk pedido a Telegram,
    # SOLO en el stream principal (el prefetch ya no reintenta, ver prefetch.py).
    # Se mantienen cortos a propósito: el objetivo es absorber un hipo
    # transitorio de red, no perseguir un chunk genuinamente roto durante
    # decenas de segundos mientras el navegador ya disparó su propia
    # reconexión (lo que antes producía un bucle: reintentos largos + el
    # navegador reiniciando la petición antes de que terminaran).
    MAX_TELEGRAM_RETRIES: int = _int_env("STREAM_MAX_RETRIES", 1)
    RETRY_BASE_DELAY: float = float(os.getenv("STREAM_RETRY_DELAY", 0.5))
    # Máximo de descargas simultáneas contra los DC de Telegram (evita FLOOD_WAIT
    # cuando el stream principal + varios prefetch piden chunks a la vez).
    MAX_CONCURRENT_DOWNLOADS: int = _int_env("STREAM_MAX_CONCURRENT_DOWNLOADS", 8)

    _url = os.getenv("STREAM_URL", "")
    URL = _url.rstrip("/") + "/" if _url else f"http://{BIND_ADDRESS}:{PORT}/"

    @classmethod
    def update_url(cls, new_url: str):
        """Actualiza la URL pública (usado por el túnel)."""
        cls.URL = new_url.rstrip("/") + "/"
