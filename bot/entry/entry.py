import logging
import os
from pathlib import Path

import dotenv as dt
from pyrogram.client import Client

# Logger
logger = logging.getLogger(__name__)

#######################
# BOT INITIALIZATION  #
#######################

# Ruta calculada desde este archivo (bot/entry/entry.py -> bot/core/.env) para
# que no dependa del directorio desde el que se arranque el bot.
env_path = Path(__file__).resolve().parents[1] / "core" / ".env"

if env_path.exists():
    dt.load_dotenv(dotenv_path=env_path)
else:
    logger.warning(
        "No se encontro %s: se usaran solo las variables ya exportadas", env_path
    )

_REQUIRED_ENV = ("TELEGRAM_API_HASH", "TELEGRAM_API_ID", "TELEGRAM_BOT_TOKEN")
_missing = [name for name in _REQUIRED_ENV if not os.getenv(name)]

if _missing:
    error_message = (
        "Faltan variables de entorno obligatorias: "
        f"{', '.join(_missing)}. Definielas en bot/core/.env (ver README.md)."
    )
    raise RuntimeError(error_message)

try:
    _api_id = int(os.getenv("TELEGRAM_API_ID", ""))
except ValueError as error:
    error_message = "TELEGRAM_API_ID debe ser un numero entero."
    raise RuntimeError(error_message) from error

# Sin NAME el archivo de sesion se llamaba literalmente "./bot/core/None".
_session_name = os.getenv("NAME") or "cinema_library_bot"

# Ruta absoluta y directorio creado: en Docker `bot/core/` no viene en la
# imagen (esta gitignoreado) y kurigram no crea el directorio de la sesion.
_session_path = env_path.parent / _session_name
_session_path.parent.mkdir(parents=True, exist_ok=True)

bot: Client = Client(
    name=str(_session_path),
    api_hash=os.getenv("TELEGRAM_API_HASH"),
    api_id=_api_id,
    bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
)
