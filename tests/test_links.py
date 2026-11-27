"""Tests de los helpers de enlaces y admins (utils/functions.py)."""

import pytest

pytest.importorskip("asyncpg", reason="utils.functions importa los motores de DB")

from utils.functions import (
    build_season_link,
    cinema_chat_id,
    cinema_url,
    cinema_username,
    get_env_admins,
    is_env_admin,
)


def test_username_desde_cinema_id(monkeypatch):
    monkeypatch.setenv("CINEMA_ID", "@CL_LibraryBK")
    monkeypatch.delenv("CINEMA_USERNAME", raising=False)

    assert cinema_username() == "CL_LibraryBK"
    assert cinema_chat_id() == "CL_LibraryBK"
    assert cinema_url() == "https://t.me/CL_LibraryBK"
    assert cinema_url(42) == "https://t.me/CL_LibraryBK/42"


def test_id_numerico_no_se_usa_como_username(monkeypatch):
    monkeypatch.setenv("CINEMA_ID", "-1001234567890")
    monkeypatch.delenv("CINEMA_USERNAME", raising=False)

    assert cinema_username() == ""
    assert cinema_chat_id() == -1001234567890
    # Enlace interno, valido para miembros del canal
    assert cinema_url() == "https://t.me/c/1234567890"
    assert cinema_url(7) == "https://t.me/c/1234567890/7"


def test_cinema_username_manda_para_los_enlaces(monkeypatch):
    monkeypatch.setenv("CINEMA_ID", "-1001234567890")
    monkeypatch.setenv("CINEMA_USERNAME", "@CL_LibraryBK")

    assert cinema_username() == "CL_LibraryBK"
    assert cinema_chat_id() == -1001234567890
    assert cinema_url(7) == "https://t.me/CL_LibraryBK/7"


def test_sin_cinema_id_falla_con_mensaje_claro(monkeypatch):
    monkeypatch.delenv("CINEMA_ID", raising=False)

    with pytest.raises(RuntimeError, match="CINEMA_ID"):
        cinema_chat_id()


def test_admins_desde_entorno(monkeypatch):
    monkeypatch.setenv("ADMINS", "1, 2; -3,no-es-un-id")

    assert get_env_admins() == {1, 2, -3}
    assert is_env_admin(2)
    assert not is_env_admin(4)


def test_build_season_link(monkeypatch):
    monkeypatch.setenv("SENDER_BOT", "cinema_library_bot")

    assert (
        build_season_link("chn_10_5")
        == "https://t.me/cinema_library_bot?start=chn_10_5"
    )
