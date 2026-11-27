import random

from entry.entry import bot
from pyrogram.client import Client
from pyrogram.filters import command, private
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from utils.db_reqs import get_posts_by_genre, get_user
from utils.functions import cinema_url, create_telegraph_page


@bot.on_message(command("recommend", prefixes=["/"]) & private)
async def recommend(client: Client, message: Message):
    
    if message.from_user is None:
        return

    found, user = await get_user(id=message.from_user.id)

    if not found or user is None:
        await message.reply("No estás registrado en la base de datos todavía. Envía /start y vuelve a intentarlo.")
        return
    
    user_genres = user.genre_stats or {}
    sorted_genres = sorted(user_genres.items(), key=lambda item: item[1], reverse=True)
    
    if len(sorted_genres) > 0:
        fav_genre = sorted_genres[0][0]
        
        posts = [post for post in (await get_posts_by_genre(fav_genre) or []) if post is not None]

        if not posts:
            await message.reply(
                f"Todavía no tengo posts del género **{fav_genre}** para recomendarte 🙈"
            )
            return

        random.shuffle(posts)
        
        html = f"<h3>✨100 Posts sugeridos para ti segun tu género favorito ({fav_genre})🤟</h3><br><br>"
        
        for post in posts[:100]:
            html += f"<a href='{post.link}'>🇺🇸{post.movie_name}🇲🇽</a><br>"
        
        html += f"<br><h3>🦾Gracias por ser parte de <a href='{cinema_url()}'>Cinema Library</a>🍿</h3>"
        
        post4user = [[InlineKeyboardButton(text=f"🇺🇸{post.movie_name}🇲🇽", url=post.link)] for post in posts[:10]]
        
        tgp_page = await create_telegraph_page(
            short_name=str(message.from_user.id),
            content=html
        )
        
        post4user.extend([
            [
                InlineKeyboardButton(text="❤️", callback_data="nothing"),
                InlineKeyboardButton(text="🍿", callback_data="nothing"),
                InlineKeyboardButton(text="🥱", callback_data="nothing")
            ],
            [
                InlineKeyboardButton(text="Mira mas resultados aqui✨", url=str(tgp_page))
            ]
        ])
        
        await message.reply(
            f"__🎬 ¡Es hora de maratón! 🍿\nDado que te encanta el género **{fav_genre}**, he seleccionado estas 10 joyas audiovisuales que encajan perfecto con tus gustos. ✨\n¡A disfrutar! 🎥__",
            reply_markup=InlineKeyboardMarkup(post4user)
        )
        
    else:
        await message.reply("Aun no ha descargado nada, asi que no se que recomendarle🙈")