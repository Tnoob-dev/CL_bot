"""Tests de los modelos SQLModel (sin crear motores ni conectar)."""

from db.models import Game, Movie, Post, Users


def test_movie_conserva_la_tabla_game():
    # El nombre de la tabla es historico: renombrarla exigiria migrar la DB.
    assert Movie.__tablename__ == "game"
    assert Game is Movie


def test_movie_guarda_message_ids_del_canal():
    movie = Movie(name="chn_10_5", file_ids=[1, 2, 3], movie_genres=["Acción"])

    assert movie.file_ids == [1, 2, 3]
    assert movie.movie_genres == ["Acción"]


def test_post_expone_game_names_sobre_la_columna_file_ids():
    post = Post(
        id=7,
        movie_name="Pelicula",
        movie_genres=[],
        link="https://t.me/canal/7",
        game_names=["chn_10_5"],
    )

    assert post.game_names == ["chn_10_5"]
    # La columna fisica no cambia: no hace falta migrar la tabla.
    assert {column.name for column in Post.__table__.columns} >= {"file_ids"}
    assert "file_ids" not in Post.model_fields


def test_users_defaults():
    user = Users(id=1)

    assert user.rest_tries == 5
    assert user.is_admin is False
    assert user.premium_user is False
    assert user.premium_expires is None
    assert user.genre_stats == {}
