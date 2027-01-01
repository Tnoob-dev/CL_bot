"""Tests de la configuracion de los engines de DB (db/create_cine_db.py)."""

import pytest

pytest.importorskip("asyncpg", reason="los engines usan el driver asyncpg")

from db import create_cine_db


def test_pool_pequeno_por_defecto(monkeypatch):
    # Tres engines por proceso: un pool grande agotaba el limite de conexiones
    # del Postgres remoto ("too many connections").
    monkeypatch.delenv("DB_POOL_SIZE", raising=False)
    monkeypatch.delenv("DB_MAX_OVERFLOW", raising=False)
    monkeypatch.delenv("DB_POOL_TIMEOUT", raising=False)

    config = create_cine_db._pool_config()

    assert config["pool_size"] == 5
    assert config["max_overflow"] == 5
    assert config["pool_timeout"] == 30


def test_pool_configurable_por_entorno(monkeypatch):
    monkeypatch.setenv("DB_POOL_SIZE", "2")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "1")
    monkeypatch.setenv("DB_POOL_TIMEOUT", "10")

    config = create_cine_db._pool_config()

    assert config["pool_size"] == 2
    assert config["max_overflow"] == 1
    assert config["pool_timeout"] == 10


def test_falta_la_url_y_falla_con_mensaje_claro(monkeypatch):
    monkeypatch.delenv("DB_URL_QUE_NO_EXISTE", raising=False)

    with pytest.raises(RuntimeError, match="DB_URL_QUE_NO_EXISTE"):
        create_cine_db._engine("DB_URL_QUE_NO_EXISTE")


def test_los_tres_engines_existen():
    assert create_cine_db.cine_engine is not None
    assert create_cine_db.users_engine is not None
    assert create_cine_db.posts_engine is not None
