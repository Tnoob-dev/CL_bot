import logging
import os
import re

from db.create_cine_db import Post
from entry.entry import bot
from pyrogram.client import Client
from pyrogram.filters import command, private
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from utils.db_reqs import (
    delete_post,
    get_post_by_id,
    insert_post,
    update_movie_genres,
)
from utils.functions import (
    check_administration,
    cinema_chat_id,
    cinema_url,
    clean_genres,
    clean_title,
)
from utils.parsing import parse_post_links
from utils.rt_client import info

# Logger
logger = logging.getLogger(__name__)


@bot.on_message(command("post", prefixes=["/"]) & private)
async def create_posts(client: Client, message: Message):

    pic = None

    try:
        if not await check_administration(message):
            return

        if not message.reply_to_message or not message.reply_to_message.photo:
            await message.reply(
                "Responde a un mensaje con foto para crear el post."
            )
            return

        description = message.reply_to_message.caption

        if not description:
            await message.reply(
                "El mensaje al que respondes no tiene caption: se usa como texto del post."
            )
            return

        links = parse_post_links(message.text)

        if links is None:
            await message.reply(
                "Uso: `/post [('Texto del botón', 'https://...'), ...]` respondiendo a la foto."
            )
            return

        post = message.reply_to_message.photo.file_id

        m = await message.reply("Descargando imagen, creando post y enviando...")
        pic = await client.download_media(post, file_name="./posts/")

        if not pic:
            await m.edit("❌ No se pudo descargar la imagen del post.")
            return

        keyboard = []

        if description.startswith("🎬"):
            title_match = re.search(r"^🎬\s*(.*?)\s*🎬$", description, re.MULTILINE)

            if title_match:
                title = title_match.group(1).split("|")

                rt_info = await info(title[0]) or {}
                tomatoes = rt_info.get("tomatoes") or {}
                audience = rt_info.get("audience") or {}

                if tomatoes.get("reviews_link") and audience.get("reviews_link"):
                    keyboard.append(
                        [
                            InlineKeyboardButton(text="Rotten Tomatoes 🍅 Reviews", url=tomatoes["reviews_link"]),
                            InlineKeyboardButton(text="Review de la Audiencia 🙋", url=audience["reviews_link"]),
                        ]
                    )
            else:
                logger.warning("El caption empieza con 🎬 pero no tiene el formato esperado")

        keyboard.extend(
            [InlineKeyboardButton(text=content[0], url=content[1])] for content in links
        )

        sent = await client.send_photo(
            chat_id=cinema_chat_id(),
            photo=pic,
            caption=description.markdown,
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

        await m.edit(
            f"⏩Post Enviado\n🆔ID: {sent.id}",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Eliminar del canal y la BD",
                            callback_data=f"remove_{sent.id}",
                        )
                    ]
                ]
            ),
        )

        sent_id = sent.id
        caption = sent.caption or description
        name_cleaned = await clean_title(caption)
        genres_cleaned = await clean_genres(caption)

        reply_markup = sent.reply_markup.inline_keyboard if sent.reply_markup else []
        buttons_id = [
            button[0].url.split("=")[-1]
            for button in reply_markup
            if button and button[0].url
        ]

        await insert_post(
            Post(
                id=sent_id,
                movie_name=name_cleaned,
                movie_genres=genres_cleaned,
                link=cinema_url(sent_id),
                # `game_names` es la columna "file_ids" de la tabla: guarda los
                # Movie.name (chn_...), no file_ids de Telegram.
                game_names=buttons_id
            )
        )

        for bt in buttons_id:

            await update_movie_genres(
                file_id=bt,
                movie_genres=genres_cleaned
            )

        logger.info("Post enviado y anadido a la db")
    except Exception:
        logger.exception("Error al crear el post")
        await message.reply("❌ Ocurrió un error al crear el post. Inténtalo de nuevo más tarde.")
    finally:
        if pic and os.path.exists(pic):
            os.remove(pic)


@bot.on_message(command("delpost", prefixes=["/"]) & private)
async def remove_posts(client: Client, message: Message):

    user_command = message.command
    clibrary = cinema_chat_id()

    if not await check_administration(message):
        return

    if len(user_command) < 2:
        await message.reply("Uso: `/delpost <id_del_post>`")
        return

    try:
        post_id = int(user_command[-1])
    except ValueError:
        await message.reply("El ID del post debe ser un numero.")
        return

    post = await get_post_by_id(post_id)

    boolean, msg = await delete_post(post_id)

    if not boolean:
        await message.reply(f"❌{msg}❌")
        return

    await client.delete_messages(chat_id=clibrary, message_ids=post_id)

    await message.reply("✅Post eliminado de la base de datos y el canal✅")

    post_name = post.movie_name if post else post_id

    await client.send_message(
        chat_id=int(os.getenv("OWNER_ID")),
        text=f"El administrador {message.from_user.mention} ha eliminado __{post_name}__ de la db",
    )
