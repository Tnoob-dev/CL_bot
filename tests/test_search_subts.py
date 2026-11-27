"""Tests de la busqueda de subtitulos (utils/search_subts.py)."""

import asyncio

import pytest

pytest.importorskip("opensubtitlescom", reason="dependencia de busqueda de subtitulos")

from utils import search_subts


def test_sin_claves_devuelve_none_sin_explotar(monkeypatch):
    monkeypatch.delenv("OPENSUBTITLES_KEYS", raising=False)

    assert asyncio.run(search_subts.subs("matrix", "es")) is None


def test_claves_vacias_devuelve_none(monkeypatch):
    monkeypatch.setenv("OPENSUBTITLES_KEYS", " , ,")

    assert asyncio.run(search_subts.subs("matrix", "es")) is None
