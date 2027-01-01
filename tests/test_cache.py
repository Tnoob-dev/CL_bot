"""Tests del decorador ttl_cache (utils/cache.py)."""

import asyncio
import contextlib

from utils.cache import ttl_cache


def _run(coro):
    return asyncio.run(coro)


def test_cachea_por_posicionales_y_kwargs():
    calls = []

    @ttl_cache(maxsize=10, ttl=60)
    async def get(a, b=None):
        calls.append((a, b))
        return (a, b)

    assert _run(get(1, b=2)) == (1, 2)
    assert _run(get(1, b=2)) == (1, 2)
    assert len(calls) == 1

    # Distinta firma -> distinta clave
    assert _run(get(1, b=3)) == (1, 3)
    assert len(calls) == 2


def test_por_defecto_no_cachea_falsy():
    calls = []

    @ttl_cache(maxsize=10, ttl=60)
    async def get(a):
        calls.append(a)
        return None if a == "miss" else a

    assert _run(get("miss")) is None
    assert _run(get("miss")) is None
    assert len(calls) == 2

    assert _run(get("hit")) == "hit"
    assert _run(get("hit")) == "hit"
    assert len(calls) == 3


def test_cache_none_cachea_el_miss_y_forget_lo_invalida():
    calls = []

    @ttl_cache(maxsize=10, ttl=60, cache_none=True)
    async def get(a):
        calls.append(a)
        return None

    assert _run(get("x")) is None
    assert _run(get("x")) is None
    assert len(calls) == 1

    get.forget("x")
    assert _run(get("x")) is None
    assert len(calls) == 2


def test_clear_vacia_la_cache():
    calls = []

    @ttl_cache(maxsize=10, ttl=60)
    async def get(a):
        calls.append(a)
        return a

    _run(get(1))
    get.clear()
    _run(get(1))
    assert len(calls) == 2


def test_los_errores_no_se_cachean():
    calls = []

    @ttl_cache(maxsize=10, ttl=60)
    async def get(a):
        calls.append(a)
        raise ValueError("boom")

    for _ in range(2):
        with contextlib.suppress(ValueError):
            _run(get(1))

    assert len(calls) == 2
