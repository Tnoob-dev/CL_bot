import logging
import os
from functools import cache

from db.models import Game, Movie, Post, Users
from sqlalchemy import make_url, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlmodel import SQLModel

# Reexport de los modelos: `from db.create_cine_db import Game` es el import
# historico en el resto del bot.
__all__ = ["Game", "Movie", "Post", "Users", "create_db", "dispose_engines"]

# Logger
logger = logging.getLogger(__name__)


def _pool_config() -> dict[str, int | bool]:
    """Configuracion del pool de cada engine.

    Hay TRES engines (cine, users, posts) y el Postgres remoto tiene un limite
    de conexiones bajo: con pool_size=20 + max_overflow=10 cada proceso podia
    abrir hasta 90 conexiones y dos instancias (o un reinicio con conexiones
    aun vivas) agotaban el limite con "too many connections". El bot no
    necesita mas de unas pocas conexiones simultaneas por base.
    """
    return {
        "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "5")),
        "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT", "30")),
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }


_POOL = _pool_config()


@cache
def _engine(env_name: str) -> AsyncEngine:
    url = os.getenv(env_name)

    if not url:
        error_message = (
            f"Falta la variable de entorno {env_name}. "
            "Definela en bot/core/.env (ver README.md)."
        )
        raise RuntimeError(error_message)

    return create_async_engine(make_url(url).set(drivername="postgresql+asyncpg"), **_POOL)


cine_engine = _engine("POSTGRE_CINE_DB")
users_engine = _engine("USER_DB")
posts_engine = _engine("POSTGRE_DB_URL")


async def dispose_engines() -> None:
    """Cierra las conexiones a las tres bases (al apagar el bot).

    Sin esto, tras un reinicio las conexiones del proceso anterior siguen
    contando en el limite del servidor hasta que expiran.
    """
    for engine in (cine_engine, users_engine, posts_engine):
        await engine.dispose()


_MIGRATIONS = {
    "post.movie_genres a jsonb": """
        DO $$ BEGIN
            IF (SELECT data_type FROM information_schema.columns
                WHERE table_name = 'post' AND column_name = 'movie_genres') = 'json' THEN
                ALTER TABLE post ALTER COLUMN movie_genres TYPE jsonb USING movie_genres::jsonb;
            END IF;
        END $$
    """,
}


async def _run(engine: AsyncEngine, description: str, statement) -> None:
    # A failed migration must not stop the bot: queries work without it, only slower
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '10s'"))
            await conn.execute(statement)
    except DBAPIError as error:
        logger.warning("No se pudo aplicar la migracion %s: %s", description, error.orig)


async def _create(engine: AsyncEngine, model: type[SQLModel], migrations: dict[str, str] | None = None) -> None:
    table = model.__table__
    async with engine.begin() as conn:
        await conn.execute(CreateTable(table, if_not_exists=True))

    for description, sql in (migrations or {}).items():
        await _run(engine, description, text(sql))

    for index in table.indexes:
        await _run(engine, f"indice {index.name}", CreateIndex(index, if_not_exists=True))


async def create_db():
    await _create(cine_engine, Movie)
    await _create(users_engine, Users)
    await _create(posts_engine, Post, _MIGRATIONS)
    logger.info("Todas las db han sido creadas")
