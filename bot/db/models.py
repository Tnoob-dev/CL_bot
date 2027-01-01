"""Modelos SQLModel de las tres bases de datos.

Se mantienen en su propio modulo (y no en `create_cine_db.py`) para poder
importarlos y testearlos sin crear motores asyncpg ni exigir variables de
entorno. `db.create_cine_db` los reexporta, asi que
`from db.create_cine_db import Movie` sigue funcionando.
"""

from sqlalchemy import Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict
from sqlmodel import JSON, BigInteger, Column, Field, SQLModel


# Movies database (la tabla se llama "game" porque este codigo viene del bot de
# juegos original; renombrarla exigiria migrar la DB)
class Movie(SQLModel, table=True):
    __tablename__ = "game"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(default=None, index=True)
    # message_ids del canal de backup CHANNEL_ID
    file_ids: list[int] = Field(sa_column=Column(JSON))
    movie_genres: list[str] = Field(sa_column=Column(JSON))


# Alias historico: el codigo antiguo importa `Game`.
Game = Movie


# Users database
class Users(SQLModel, table=True):
    id: int | None = Field(sa_type=BigInteger, default=None, primary_key=True)
    username: str | None = Field(default=None)
    rest_tries: int = Field(default=5)
    is_admin: bool = Field(default=False)
    premium_user: bool = Field(default=False)
    premium_expires: int | None = Field(default=None)
    int_downloaded: int = Field(default=0)
    genre_stats: dict = Field(
        default_factory=dict, sa_column=Column(MutableDict.as_mutable(JSONB))
    )


# Posts database to save and show posts when user or admin needs it
class Post(SQLModel, table=True):
    __table_args__ = (
        Index("ix_post_movie_genres", "movie_genres", postgresql_using="gin"),
    )

    id: int | None = Field(default=None, primary_key=True)
    movie_name: str = Field(default=None)
    movie_genres: list[str] = Field(sa_column=Column(JSONB))
    link: str = Field(default=None)
    # OJO: no son file_ids de Telegram, son los `Movie.name` (chn_...) de cada
    # parte, sacados del parametro start= de los botones. La columna conserva
    # el nombre "file_ids" para no migrar la tabla.
    game_names: list[str] = Field(sa_column=Column("file_ids", JSON))
