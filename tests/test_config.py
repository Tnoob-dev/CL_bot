"""Tests de la configuracion del stream (stream/config.py)."""

import pytest

from stream.config import _int_env


def test_int_env_lee_el_valor(monkeypatch):
    monkeypatch.setenv("TEST_INT_ENV", "42")

    assert _int_env("TEST_INT_ENV") == 42


def test_int_env_usa_el_default(monkeypatch):
    monkeypatch.delenv("TEST_INT_ENV", raising=False)

    assert _int_env("TEST_INT_ENV", 7) == 7


def test_int_env_falla_si_falta(monkeypatch):
    monkeypatch.delenv("TEST_INT_ENV", raising=False)

    with pytest.raises(RuntimeError, match="TEST_INT_ENV"):
        _int_env("TEST_INT_ENV")


def test_int_env_falla_si_no_es_un_entero(monkeypatch):
    monkeypatch.setenv("TEST_INT_ENV", "no-es-un-numero")

    with pytest.raises(RuntimeError, match="TEST_INT_ENV"):
        _int_env("TEST_INT_ENV")


def test_env_path_apunta_a_bot_core_y_es_absoluta():
    from stream.config import _ENV_PATH

    assert _ENV_PATH.is_absolute()
    assert _ENV_PATH.parts[-3:] == ("bot", "core", ".env")
