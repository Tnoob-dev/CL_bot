"""Configuracion comun de los tests.

Los modulos del bot leen variables de entorno al importarse (y crean los
motores de SQLAlchemy), asi que aqui se definen valores de mentira ANTES de
importar nada. Ningun test abre conexiones reales: solo se importan modulos.
"""

import os
import sys
from pathlib import Path

BOT_DIR = Path(__file__).resolve().parents[1] / "bot"

if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))

_DEFAULT_ENV = {
    # URLs validas pero inalcanzables: create_async_engine no conecta.
    "POSTGRE_CINE_DB": "postgresql://test:test@localhost:5432/cine",
    "USER_DB": "postgresql://test:test@localhost:5432/users",
    "POSTGRE_DB_URL": "postgresql://test:test@localhost:5432/posts",
    "TELEGRAM_API_ID": "12345",
    "TELEGRAM_API_HASH": "0123456789abcdef0123456789abcdef",
    "TELEGRAM_BOT_TOKEN": "12345:test-token",
    "STREAM_BIN_CHANNEL": "-1001234567890",
    "STREAM_SECRET": "test-secret",
    "CINEMA_ID": "CL_LibraryBK",
    "SENDER_BOT": "cinema_library_bot",
}

for _key, _value in _DEFAULT_ENV.items():
    os.environ.setdefault(_key, _value)
