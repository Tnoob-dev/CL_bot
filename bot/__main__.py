# BOT CLIENT
# misc
import asyncio
import signal

# LOGGING
import logging

from contextlib import suppress

import urllib3

# El Client de kurigram se crea al importar entry.entry (mas abajo) y captura
# el event loop vigente en ese momento. Como los handlers se registran con
# decoradores al importar los modulos, hay que instalar el loop ANTES de esos
# imports: si no, las tasks de Pyrogram (add_handler, recv_worker...) se crean
# en un loop distinto del que ejecuta main() y al apagar salen decenas de
# "Task was destroyed but it is pending".
_loop = asyncio.new_event_loop()
asyncio.set_event_loop(_loop)

urllib3.util.connection.HAS_IPV6 = False

# COMMAND MODULES
# Importing each module is what registers its handlers: every command uses the
# @bot.on_message decorator at import time. Registering them again with an
# explicit MessageHandler made the bot run handlers twice (an unfiltered
# MessageHandler(hello) in group 0 fired on every update, and /start ended up
# downloading the same files twice through group 0 + group 1).
import commands.Collection
import commands.Fusion
import commands.Hello
import commands.InfoPosts
import commands.Misc
import commands.Order
import commands.Posts
import commands.Profile
import commands.Publicity
import commands.Recommendations
import commands.SearchPosts
import commands.Stream
import commands.Subtitles  # noqa: F401
import queries.cb_queries
import queries.inline_queries  # noqa: F401

# MAIN FUNCTIONS
from commands.Misc import start_admin_worker
from db.create_cine_db import create_db, dispose_engines
from entry.entry import bot
from stream.config import StreamConfig

# STREAM
from stream.server import start_stream_server
from stream.tunnel import start_cloudflare_tunnel

# Logging config
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)


async def _cancel_pending_tasks() -> None:
    """Cancela las tasks que deja Pyrogram al cerrar.

    `Dispatcher.add_handler` crea tasks en `client.loop`; si el loop se cierra
    con ellas pendientes, asyncio escupe un "Task was destroyed but it is
    pending!" por cada handler (ruido de ERROR al apagar).
    """
    current = asyncio.current_task()
    pending = [task for task in asyncio.all_tasks() if task is not current]

    for task in pending:
        task.cancel()

    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


async def main():
    # El loop ya se creo e instalo antes de importar los modulos; se reafirma
    # aqui por si alguien llama a main() desde otro contexto.
    bot.loop = asyncio.get_running_loop()

    await create_db()
    start_admin_worker()

    tunnel = None

    # Primero configura el tunnel si es necesario
    if "localhost" in StreamConfig.URL or "127.0.0.1" in StreamConfig.URL:
        logger.info("Starting Cloudflare tunnel...")
        tunnel_url, tunnel = start_cloudflare_tunnel(StreamConfig.PORT)
        if tunnel_url:
            StreamConfig.update_url(tunnel_url)
            logger.info("URL updated: %s", StreamConfig.URL)
        else:
            logger.info("Could not start tunnel, using local URL")

    # Luego inicia el stream server
    await start_stream_server(bot)
    logger.info("Stream server active at: %s", StreamConfig.URL)

    # Finalmente inicia el bot
    await bot.start()
    logger.info("Bot started")

    # SIGTERM (kill, Docker, systemd) no pasa por el KeyboardInterrupt de
    # asyncio: sin manejarlo, el proceso muere sin cerrar las conexiones a
    # Postgres y el siguiente arranque puede chocar con el limite de conexiones
    # del servidor ("too many connections").
    stop_event = asyncio.Event()
    with suppress(NotImplementedError):
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop_event.set)

    try:
        await stop_event.wait()
    finally:
        if tunnel:
            tunnel.stop()
        if bot.is_connected:
            await bot.stop()
        await dispose_engines()
        await _cancel_pending_tasks()
        logger.info("Conexiones cerradas.")


if __name__ == "__main__":
    # Runner (en vez de asyncio.run) para reutilizar el loop ya instalado:
    # asyncio.run crearia otro y romperia las tasks de Pyrogram. Runner ademas
    # cancela la task principal en Ctrl+C, asi que el finally de main() corre.
    try:
        with asyncio.Runner(loop_factory=lambda: _loop) as runner:
            runner.run(main())
    except KeyboardInterrupt:
        logger.info("Bot apagado por el usuario.")
