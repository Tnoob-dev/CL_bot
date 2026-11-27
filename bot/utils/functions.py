import asyncio
import logging
import os
import random
import re
import shutil

from pathlib import Path
from typing import BinaryIO

import telegraph.aio as telegraph
from cachetools import TTLCache
from db.create_cine_db import Movie
from deep_translator import GoogleTranslator
from groq import AsyncGroq
from pyrogram.client import Client
from pyrogram.errors import FloodWait, UserNotParticipant
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)

from .db_reqs import get_user, insert

# Logger
logger = logging.getLogger(__name__)

# Cuanto se cachea la pertenencia al canal. Bajo = menos ventana para que un
# usuario que se fue siga teniendo acceso; alto = menos llamadas a Telegram.
_CHANNEL_MEMBER_TTL = int(os.getenv("CHANNEL_MEMBER_CACHE_TTL", "60"))


def get_env_admins() -> set[int]:
    """IDs de administradores definidos en ADMINS (separados por coma)."""
    raw = os.getenv("ADMINS") or ""
    admins: set[int] = set()

    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            admins.add(int(part))

    return admins


def is_env_admin(user_id: int) -> bool:
    return user_id in get_env_admins()


def cinema_username() -> str:
    """Username publico del canal de cine, sin @ ("" si solo hay un ID)."""
    raw = (os.getenv("CINEMA_USERNAME") or os.getenv("CINEMA_ID") or "").strip()
    raw = raw.lstrip("@")

    return "" if raw.lstrip("-").isdigit() else raw


def cinema_chat_id() -> int | str:
    """CINEMA_ID listo para usarlo como `chat_id` de Telegram.

    Acepta tanto un id numerico (`-100...`) como un @usuario y devuelve el tipo
    correcto, para no pasar un str numerico o un int donde va un username.
    """
    raw = (os.getenv("CINEMA_ID") or "").strip().lstrip("@")

    if not raw:
        error_message = (
            "Falta la variable de entorno CINEMA_ID. "
            "Definela en bot/core/.env (ver README.md)."
        )
        raise RuntimeError(error_message)

    if raw.lstrip("-").isdigit():
        return int(raw)

    return raw


def cinema_url(message_id: int | None = None) -> str:
    """Enlace publico al canal de cine (o a uno de sus posts).

    CINEMA_ID puede ser un @usuario o un id numerico; los enlaces t.me/...
    solo funcionan con el usuario, asi que para ids se usa el enlace interno
    t.me/c/<id> (valido para miembros del canal).
    """
    username = cinema_username()
    suffix = f"/{message_id}" if message_id is not None else ""

    if username:
        return f"https://t.me/{username}{suffix}"

    internal = (os.getenv("CINEMA_ID") or "").strip().lstrip("-")
    if internal.startswith("100"):
        internal = internal[3:]
    if internal.isdigit():
        return f"https://t.me/c/{internal}{suffix}"

    logger.warning(
        "CINEMA_ID no es un usuario publico: define CINEMA_USERNAME para generar enlaces validos"
    )
    return f"https://t.me/{internal}{suffix}"


# check if a user is admin
async def check_administration(message: Message) -> bool:

    if message.from_user is None:
        return False

    user_id = message.from_user.id

    if is_env_admin(user_id):
        return True

    _, user = await get_user(user_id)

    return user is not None and user.is_admin

_CHANNEL_MEMBERS = TTLCache(maxsize=50_000, ttl=_CHANNEL_MEMBER_TTL)


# raises UserNotParticipant when the user is not in the channel
async def ensure_channel_member(client: Client, user_id: int) -> None:
    if user_id in _CHANNEL_MEMBERS:
        return
    await client.get_chat_member(chat_id=cinema_chat_id(), user_id=user_id)
    _CHANNEL_MEMBERS[user_id] = True


# check if a user is in the channel
async def check_user_in_channel(client: Client, message: Message) -> bool:

    if not message.from_user:
        return False

    try:
        await ensure_channel_member(client, message.from_user.id)
        # await client.get_chat_member(chat_id=os.getenv("GUEST_ID"), user_id=message.from_user.id)

    except UserNotParticipant:
        await message.reply_sticker(Path.cwd() / Path("assets") / Path("tongue_out.tgs"))
        await message.reply("Para usar este bot, primero debes unirte a nuestros canales.",
                            reply_markup=InlineKeyboardMarkup(
                                [
                                    [InlineKeyboardButton("🎬Cinema Library🎬", url=cinema_url())],
                                    # [InlineKeyboardButton(os.getenv("GUEST_NAME"), url=os.getenv("GUEST_LINK"))]
                                ]
                            ))
        return False
    except Exception:
        logger.exception("Error inesperado en check_user_in_channel")
        return False
    else:
        return True

async def forward_messages(client: Client, messages: list[int]) -> list[int]:
    new_ids = []

    for message_id in messages:
        success = False  # Flag: if True, means file sent to backup channel succesfully
        # while loop...
        while not success:
            try:
                # forwarding
                copied = await client.copy_message(
                    chat_id=int(os.getenv("CHANNEL_ID")),
                    from_chat_id=os.getenv("SENDER_BOT"),
                    message_id=message_id
                )
                new_ids.append(copied.id)
                success = True  # change flag to True and go for the next file
            except FloodWait as f:  # if exists flood sleep bot the time estimated
                await asyncio.sleep(f.value)

    return new_ids

def build_season_link(name: str) -> str:
    return f"https://t.me/{os.getenv('SENDER_BOT')}?start={name}"

async def register_movie(messages: list[int]) -> str:

    last_id = messages[-1]

    # El sufijo se genera por pelicula: antes era un global calculado al
    # importar, asi que todos los enlaces del proceso compartian el mismo.
    name = f"chn_{last_id}_{random.randint(1, 99)}"
    await insert(Movie(name=name, file_ids=messages, movie_genres=[]))
    return build_season_link(name)

def get_clicked_button_text(query: CallbackQuery) -> str | None:
    key = query.data
    markup = query.message.reply_markup if query.message else None

    if not markup:
        return None

    for row in markup.inline_keyboard:
        if row and row[0].callback_data == key:
            return row[0].text

    return None

async def download_tg_files(client: Client, file_id: str, username: str) -> str | BinaryIO | list[str | BinaryIO] | None:
    os.makedirs("./images_downloaded", exist_ok=True)
    full_path = await client.download_media(file_id, file_name=f"./images_downloaded/{username}.jpg")

    return full_path

async def translate_synopsis(input_text: str):
    client = AsyncGroq(api_key=os.getenv("GROQ_KEY"))

    prompt = f"""
Por favor, traduce la siguiente sinopsis de película o serie del inglés al español. Sigue estas instrucciones al pie de la letra:

1.  **Traducción Fiel:** Traduce el texto de manera precisa, conservando el significado original, el tono (dramático, cómico, suspense) y todos los detalles de la trama.
2.  **Sin Adiciones:** No añadas información que no esté en el texto original (como nombres de actores, director, año de estreno, críticas o tu opinión).
3.  **Sin Omisiones:** No omitas frases, personajes o elementos clave de la trama.
4.  **Estilo Natural:** El español debe sonar natural y fluido, como el texto de una sinopsis profesional. Usa términos comunes para el género (ej: "thriller de suspense", "comedia dramática").
5.  **Nombres Propios:** No traduzcas títulos de películas/series o nombres de personajes, a menos que ya exista una traducción oficial ampliamente conocida (ej: "Frozen" -> "Frozen: Una aventura congelada"). Los nombres de lugares o instituciones sí se traducen.
6.  **Formato:** Devuelve **solo** la traducción limpia, sin prefacios como "Aquí tienes la traducción:" ni comentarios finales.

**Texto a traducir:**
{input_text}
"""

    try:
        response = await client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=1000
        )
        return response.choices[0].message.content
    except Exception:
        logger.exception("Error")

async def translate_title(title: str) -> str | None:
    client = AsyncGroq(api_key=os.getenv("GROQ_KEY"))

    prompt = f"""
Actúa como un traductor especializado en localización cinematográfica. Tu tarea es traducir o adaptar al español **SOLO** el título principal que te proporcione, aplicando esta jerarquía de reglas de manera estricta:

1.  **Prioridad Máxima: Título Oficial en Español.**
    *   Si existe un título oficial de distribución en español ampliamente conocido y verificado (ej: "The Shawshank Redemption" -> "Cadena Perpetua", "Frozen" -> "Frozen: Una aventura congelada"), **DEBES usarlo**. No propongas alternativas.

2.  **Traducción Literal o Adaptada (Solo si no aplica la regla 1).**
    *   Si NO hay un título oficial conocido, decide:
        *   **Traducir literalmente** si es claro y funciona en español (ej: "The Social Network" -> "La red social").
        *   **Adaptar** si una traducción literal suena mal o no tiene sentido. Busca un equivalente natural que capture la esencia (ej: "The Hangover" -> "¿Qué pasó ayer?").

3.  **Conservar el Original (Casos excepcionales).**
    *   **NO traduzcas** y conserva el título original en inglés (o en su idioma) si:
        *   Es un nombre propio (de personaje, lugar, marca: "Saw", "Shrek", "Gotham").
        *   Es una palabra inventada o sin traducción directa ("Inception", "Se7en").
        *   El título ya es una palabra internacionalmente reconocida o un lema ("Avatar", "Matrix", "The Avengers").
        *   El título **YA está en español** (ej: "Coco", "Roma", "El laberinto del fauno"). Déjalo exactamente igual.

**Formato de Respuesta:**
*   Devuelve **únicamente** el título resultante (ya sea traducido, adaptado o el original), sin comillas, sin explicaciones, sin listas de opciones.
*   No añadas "La película" o "La serie".
*   Si el título original contiene un artículo en inglés ("The", "A"), omítelo en la traducción a menos que sea gramaticalmente esencial en español (ej: "The Godfather" -> "El Padrino").

**Título a procesar:**
{title}
"""

    try:
        response = await client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=150
        )
        
        return response.choices[0].message.content
    except Exception:
        logger.exception("Error traduciendo titulo")

async def translate_words(words: list[str], target_lang: str = "es") -> list[str]:
    
    words_dict = {
        'Action': 'Acción', 
        'Family': 'Familia', 
        'Mystery': 'Misterio', 
        'Sci-Fi': 'Ciencia ficción',
        'Documentary': "Documental",
        'Romance': 'Romance', 
        'Drama/Romance': 'Drama/Romance',
        'Fantasy': 'Fantasía', 
        'Adventure': 'Aventura',
        'Suspense': 'Suspenso', 
        'Crime': 'Crimen', 
        'Comedy': 'Comedia',
        'War': 'Guerra', 
        'Horror': 'Horror',
        'Sci-Fi & Fantasy': 'Ciencia ficción & Fantasía',
        'Sobrenatural': 'Sobrenatural', 
        'Terror/Mystery': 'Terror/Misterio', 
        'Drama': 'Drama',
        'Musical': 'Música',
        'Music': 'Música',
        'Animation': 'Animación', 
        'Thriller': 'Thriller',
        'History': 'Historia', 
        'Biography': 'Biografía',
        'Terror': 'Terror',
        'Sport': 'Deporte', 
        'Short': 'Corto',
        }
    
    translator = GoogleTranslator(source="auto", target=target_lang)

    results = []
    
    for word in words:
        try:
            results.append(words_dict[word])
        except KeyError:
            results.append(translator.translate(word))
    return results

async def clean_title(text: str) -> str:

    splitted_text = text.split("\n")
    title = splitted_text[0]
    special_chars = ["🎬", "🎭"]


    if special_chars[0] in title:
        title = title.replace(special_chars[0], "")
        return title.strip()

    elif special_chars[1] in title:
        title = title.replace(special_chars[1], "")
        return title.strip()

    return title

async def clean_genres(text: str) -> list[str]:
    pattern = r"(?im)^\s*(?:📚|🎨)?\s*géneros?\s*:\s*(?:\*\*)?(.*?)(?:\*\*)?\s*$"
    match = re.search(pattern, text)

    if not match:
        return []

    genres_text = match.group(1).strip()
    genres = [genre.strip() for genre in genres_text.split(",") if genre.strip()]

    return genres

async def get_message_info(client: Client, message_ids: list[int]) -> Message | list[Message] | None:

    message_info = await client.get_messages(
                    chat_id=cinema_chat_id(),
                    message_ids=message_ids
                )

    return message_info

async def get_profile_info(client: Client, user_id: int) -> User:

    profile_info = await client.get_users(user_id)

    return profile_info

async def gen_ids(id1: int, id2: int | None = None) -> list[int]:

    if id2 is None:
        return [id1]

    start, end = min(id1, id2), max(id1, id2)
    return list(range(start, end + 1))

async def create_telegraph_page(short_name: str, content: str) -> str:
    
    username = "TitiLM10"
    author_url = f"https://t.me/{username}"
    
    tgp = telegraph.Telegraph()
    
    await tgp.create_account(
        short_name=short_name,
        author_name=username,
        author_url=author_url
    )
    
    response = await tgp.create_page(
        title=short_name,
        author_name=username,
        author_url=author_url,
        html_content=content
    )
    
    return response['url']

async def create_zip_file(filename: str, dir: str) -> str:
    
    path = shutil.make_archive(f"subs_{filename}", "zip", dir)
    
    return path