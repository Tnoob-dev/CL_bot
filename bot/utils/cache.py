from functools import wraps

from cachetools import TTLCache


def _make_key(args: tuple, kwargs: dict) -> tuple:
    return (args, tuple(sorted(kwargs.items())))


def ttl_cache(maxsize: int, ttl: int, cache_none: bool = False):
    """Cachea los resultados de una corrutina usando sus argumentos como clave.

    - Acepta cualquier firma (posicional y/o keyword), no solo un argumento.
    - Por defecto NO cachea resultados falsy (None, [], 0, False): un miss
      suele significar "todavia no esta en la DB" y cachearlo esconde inserts
      recientes.
    - `cache_none=True` tambien cachea esos valores; en ese caso el llamador
      debe invalidar con `forget(...)` despues de insertar.
    - Los errores nunca se cachean.

    Uso:
        @ttl_cache(maxsize=100, ttl=60)
        async def get_by_id(id: int) -> Row | None: ...

        get_by_id.forget(id)
        get_by_id.clear()
    """

    def decorator(func):
        cache = TTLCache(maxsize, ttl)

        @wraps(func)
        async def wrapper(*args, **kwargs):
            key = _make_key(args, kwargs)

            if key in cache:
                return cache[key]

            value = await func(*args, **kwargs)

            if value or cache_none:
                cache[key] = value

            return value

        def forget(*args, **kwargs) -> None:
            cache.pop(_make_key(args, kwargs), None)

        wrapper.forget = forget
        wrapper.clear = cache.clear

        return wrapper

    return decorator
