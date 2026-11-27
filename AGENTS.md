# AGENTS.md — Cinema Library Bot

Guía para agentes de código que trabajen en este repositorio.

## Qué es este proyecto

Bot de **Telegram** (cliente: `kurigram`, fork moderno de Pyrogram) para un canal de
películas/series. Permite a los usuarios descargar contenido vía deep-links
(`/start chn_<id>`), buscar posts, pedir subtítulos (OpenSubtitles), ver información de
películas (IMDb/TMDB/Rotten Tomatoes traducidos con IA de Groq), recibir recomendaciones
y **stremear archivos directamente desde Telegram mediante un servidor HTTP propio** con
soporte de Range requests y túnel de Cloudflare.

- Lenguaje: Python ≥ 3.12 (`pyproject.toml` y README); `.python-version` fija 3.13.7 y el
  Dockerfile usa `python:3.12-alpine`.
- Tests unitarios con `pytest` (no tocan red ni DB) y lint con `ruff`.

## Estructura del repo

```
bot/
  __main__.py          # Punto de entrada: crea el event loop ANTES de importar los módulos
                       # (que registran handlers por decorador) y arranca bot + stream server;
                       # apagado ordenado (túnel, bot, engines de DB)
  entry/entry.py       # Crea el Client de kurigram; carga bot/core/.env (ruta calculada desde __file__)
  commands/            # Un archivo por comando de mensaje (Hello=start/descargas, Misc=admin/varios,
                       # Collection=recolección de archivos para publicar, Posts/Fusion/Order/SearchPosts,
                       # Stream, Subtitles, Profile, Recommendations, Publicity, InfoPosts)
  queries/             # cb_queries.py = router gigante de callback_query (pedidos, subs, pagos VIP,
                       # info de películas); inline_queries.py = búsqueda inline
  db/models.py         # Modelos SQLModel (Movie/Users/Post) SIN motores: importables en tests
  db/create_cine_db.py # Motores asyncpg (3 bases PostgreSQL), migraciones y create_db()
  utils/               # functions.py (helpers generales), db_reqs.py (CRUD async), movie_search.py
                       # (IMDb/TMDB), rt_client.py (scraping Rotten Tomatoes), search_subts.py,
                       # cache.py (decorador ttl_cache), parsing.py (parsers puros), create_paths.py
  stream/              # Servidor aiohttp de streaming: server.py, streamer.py (chunks desde Telegram),
                       # tg_download.py (GetFile con reintentos), cache.py (ChunkCache LRU global),
                       # prefetch.py, tunnel.py (cloudflared), config.py (StreamConfig), web/ (HTML player)
tests/                 # pytest: cache, modelos, enlaces, parsers, tokens de stream, helpers HTTP
assets/                # Stickers (.tgs) e imágenes usadas en respuestas/pagos
```

## Cómo ejecutar

```bash
pip install -r requirements.txt        # solo el bot
uv sync --group dev                    # + pytest/ruff/ty (dev-deps de pyproject)
# Crear bot/core/.env con TODAS las variables (ver README.md; el directorio bot/core/
# no está versionado — hay que crearlo a mano, también guarda la sesión de kurigram)
python bot/                            # desde la raíz del repo (igual que Docker: CMD ["python3","bot/"])
```

`python -m bot` **no funciona**: los imports internos son absolutos desde `bot/`
(`from utils.db_reqs import ...`), así que `bot/` tiene que ser la raíz de `sys.path`.

Verificación antes de dar algo por terminado:

```bash
python -m pytest -q            # 46 tests, sin red ni DB
ruff check bot tests           # debe salir limpio
python -m compileall -q bot tests
```

Ruff selecciona las reglas `RUF, F, G, SIM, BLE, TRY`. CI: `.github/workflows/tests.yml`
(pytest + ruff en cada push/PR).

## Convenciones y arquitectura (importante)

1. **Imports "absolutos" dentro de `bot/`**: los módulos usan `from entry.entry import bot`,
   `from utils.db_reqs import ...`, etc. Solo funciona ejecutando `python bot/` (o con `bot/`
   en el `sys.path`, como hace `tests/conftest.py`). No uses imports relativos entre
   paquetes de primer nivel de `bot/` (solo `stream/` usa imports relativos internos).
2. **Un solo cliente global**: `bot/entry/entry.py` instancia `bot: Client` al importar;
   casi todos los módulos lo importan como efecto secundario. Los handlers se registran
   **solo con decoradores** `@bot.on_message(...)` / `@bot.on_callback_query(...)` en cada
   módulo. `__main__.py` únicamente importa esos módulos; no añadas `MessageHandler`
   explícitos (antes estaban duplicados y `/start` descargaba dos veces).
3. **Tres bases de datos PostgreSQL separadas** (`POSTGRE_CINE_DB` → tabla `game`,
   `USER_DB` → `users`, `POSTGRE_DB_URL` → `post`), creadas/migradas en `create_db()` al
   arrancar. Los modelos viven en `db/models.py` (sin motores, para poder testearlos) y
   `db/create_cine_db.py` los reexporta:
   - `Movie` es una PELÍCULA/SERIE. La tabla se sigue llamando `game` (nombre histórico del
     bot de juegos) y `Game` queda como alias de `Movie`. `name` es el deep-link id
     `chn_<msg_id>_<random>`; `file_ids` son message_ids del canal `CHANNEL_ID`.
   - `Post.game_names` (columna física `file_ids`) guarda los `Movie.name` de cada parte,
     NO file_ids de Telegram.
4. **Flujo de descarga**: `/start <name>` → `get_game(name)` → copia masiva concurrente
   (semáforo global) desde `CHANNEL_ID` al chat del usuario → si no es premium/admin, los
   mensajes se auto-borran tras `DELETE_MESSAGE_DELAY` s. Premium = `is_premium()` con
   expiración en `premium_expires` (epoch) y revocación perezosa.
5. **Streaming**: `Stream.py` copia el archivo al canal binario `STREAM_BIN_CHANNEL`,
   firma sus propiedades con `pack_file` (HMAC-SHA256 + `STREAM_SECRET`) y recorta el token
   a `STREAM_HASH_LENGTH` caracteres (16 por defecto) con `get_short_hash`. `build_token`
   añade caducidad (`STREAM_TOKEN_TTL`, 24 h por defecto) y `verify_token` la valida; la
   caducidad viaja en `?exp=` y va firmada (no se puede extender). Sirve
   `{URL}watch/{id}?hash=...&exp=...` (HTML Plyr) y `{URL}stream/...` (bytes con Range).
   `server.py` resuelve el hash contra `_streamer.get_file_properties(message_id)`; chunk
   size 1 MiB, caché LRU global + coordinator + prefetch en `stream/cache.py`/`prefetch.py`.
   El rate-limit por IP usa `CF-Connecting-IP` o la **última** entrada de `X-Forwarded-For`.
6. **El router de callbacks** (`query_manager` en `queries/cb_queries.py`) despacha por
   prefijo de `callback_data`: `order_*`, `srt_/bsrt_`, `sub_`, `end_bulk`, `info_*`,
   `remove_`, `close_`, `become_vip/pay_edit_/confirm_pay/send_pay_admin/premium_*`.
   Los botones de pedido llevan `<chat_id>_<msg_id>` (`order_ready_...`/`order_404_...`)
   para responder en el chat original; `utils/parsing.py:parse_order_target` acepta el
   formato antiguo.
7. **Configuración 100% por variables de entorno** leídas con `os.getenv` en tiempo de
   importación. `entry/entry.py` y `stream/config.py` localizan `bot/core/.env` con
   `Path(__file__).resolve().parents[1] / "core" / ".env"` (no depende del CWD) y fallan
   con un `RuntimeError` legible si faltan `TELEGRAM_*`, `STREAM_BIN_CHANNEL` o los engines
   de DB.
8. **Enlaces y chat_id del canal**: usa `cinema_url()` / `cinema_username()` para enlaces y
   `cinema_chat_id()` cuando el valor va como `chat_id` (devuelve `int` para ids numéricos
   y `str` para @usuarios). No interpoléis `os.getenv("CINEMA_ID")` a mano.
9. **Caché**: `utils/cache.py` expone `ttl_cache(maxsize, ttl, cache_none=False)` con
   `forget(*args)`/`clear`. Por defecto **no** cachea resultados falsy; si un getter opta
   por `cache_none=True` (p. ej. `get_game`), hay que llamar `forget(...)` en cada escritura
   (`insert`, `update_movie_genres`, `delete_*`) o se sirven datos viejos.
10. **Subtítulos**: `search_subts.subs()` es `async` (envuelve la librería bloqueante en
    `asyncio.to_thread`) y devuelve `(resultados, cliente)`. El cliente se guarda por
    usuario en `srt_state.set_client(...)` (acotado a 1000 entradas) y hay que pasarlo a
    `download_subs(client, id)`; nunca uses un cliente global (dos usuarios se pisaban la
    sesión).
11. **Parsers puros**: cualquier parser de texto/callback que no necesite Telegram ni DB va
    en `utils/parsing.py` para poder testearlo sin arrancar el bot.
12. **Event loop y arranque**: el `Client` de kurigram se crea al importar `entry/entry.py` y
    captura el loop vigente. Por eso `__main__.py` crea e instala el loop
    (`asyncio.new_event_loop()` + `set_event_loop`) **antes** de importar los módulos de
    comandos (que registran handlers con `client.loop.create_task`), y ejecuta `main()` con
    `asyncio.Runner(loop_factory=...)`, no con `asyncio.run` (crearía otro loop y rompería
    con "got Future ... attached to a different loop"). El apagado (SIGTERM vía
    `loop.add_signal_handler` o Ctrl+C) para el túnel, `bot.stop()`, `dispose_engines()`
    (cierra las conexiones a Postgres) y cancela las tasks pendientes de Pyrogram.
13. **Pool de DB pequeño**: `db/create_cine_db.py` crea 3 engines con
    `DB_POOL_SIZE`/`DB_MAX_OVERFLOW` (5+5 por defecto). Los planes gratuitos de Postgres
    limitan conexiones: un pool grande daba `asyncpg.exceptions.TooManyConnectionsError`
    al arrancar una segunda instancia o tras un reinicio. Ejecuta **una sola instancia** del
    bot contra la misma DB (y el mismo `STREAM_PORT`).

## Puntos known-bad (no asumas que funcionan)

- `CINEMA_ID` se usa como `chat_id` (miembros del canal, `send_photo`, borrados). Si es un
  id numérico, los enlaces `t.me/...` solo se pueden generar con `CINEMA_USERNAME`; sin él
  `cinema_url()` cae en `t.me/c/<id>` (válido solo para miembros).
- La pertenencia al canal se cachea `CHANNEL_MEMBER_CACHE_TTL` segundos (60 por defecto):
  quien salga del canal conserva acceso hasta que expire la entrada.
- `Post.game_names` se llama así en Python pero la columna sigue siendo `file_ids` en la DB
  (no hay migración) y `Movie` mantiene la tabla `game`.
- Los tokens de stream caducan a las 24 h por defecto (`STREAM_TOKEN_TTL`). Con el valor por
  defecto, los enlaces creados con versiones anteriores (sin `&exp=`) dejan de valer; pon
  `STREAM_TOKEN_TTL=0` si quieres enlaces permanentes. Sin `STREAM_SECRET` el secreto es
  aleatorio por proceso y todos los enlaces mueren al reiniciar.
- `get_game` cachea también los miss (`None`): cualquier escritura nueva sobre `Movie` debe
  invalidar con `get_game.forget(name)`.
- `requirements.txt` (runtime) y `pyproject.toml`/`uv.lock` se mantienen a mano y pueden
  desincronizarse; tras cambiar deps ejecuta `uv lock`. Ojo: `.gitignore` ignora `*.txt`,
  así que **no** crees ficheros nuevos de requirements (usa el grupo `dev` de pyproject).
- Los tests son unitarios: no cubren handlers completos ni integración con Telegram/DB, así
  que un cambio en un flujo de comandos sigue necesitando revisión manual.

## Qué NO tocar

- **`.gitignore`**: no borrarlo ni modificarlo.
- `bot/core/.env` nunca debe subirse (está gitignoreado; el dir no existe en el repo).
- `repomix-output.xml` es un volcado generado del repo, no fuente editable.

## Sugerencias para agentes

- Para añadir un comando: crear la función con `@bot.on_message(...)` en `bot/commands/`,
  importar el módulo en `__main__.py` y documentarlo en el texto de `/help` (Misc.py).
  No registres handlers a mano.
- Usa `cinema_url()`/`cinema_username()`/`cinema_chat_id()` para enlaces y chat_id,
  `check_administration()` para permisos (suma `ADMINS` del `.env` a los admin de la BD) y
  `check_user_in_channel()` para la suscripción obligatoria.
- Al tocar lógica pura (parsers, tokens, helpers), añade el test en `tests/` y ejecuta
  `python -m pytest -q` + `ruff check bot tests`.
- Las claves de Telegram IDs/channel usernames van en `bot/core/.env`; valida el tipo antes
  de pasar `int(os.getenv(...))` (para el canal usa `cinema_chat_id()`).
- Logging: `logging.basicConfig` se configura en `__main__.py` (y otra vez en `rt_client.py`).
