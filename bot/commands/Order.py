import logging
import os

from entry.entry import bot
from pyrogram.client import Client
from pyrogram.filters import command, group, photo
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from utils.db_reqs import get_post_by_name

# Logger
logger = logging.getLogger(__name__)


# just the order logic for when the user asks for a movie or a tv series
@bot.on_message(command("cine", prefixes=["#"]) & group & photo)
async def get_orders(client: Client, message: Message):
    user_id = message.from_user.id

    if len(message.command) >= 2:
        user_message = " ".join(message.command[1:])

        results = await get_post_by_name(user_message)

        if len(results) > 0:
            keyboard = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(text=res.get("name"), url=res.get("link"))]
                    for res in results
                ]
                + [
                    [
                        InlineKeyboardButton(
                            text="❌Mi orden no esta❌",
                            callback_data=f"order_not_found_{user_id}_{message.id}",
                        )
                    ]
                ]
            )

            await message.reply(
                "Segun tu peticion encontre esto", reply_markup=keyboard
            )
        else:
            await message.reply(
                "✅Orden Reenviada al canal de pedidos✅",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "🎬Canal de pedidos🎬", url="https://t.me/CinemaOrders"
                            )
                        ]
                    ]
                ),
            )

            orders_chat = os.getenv("ORDERS_ID") or "CinemaOrders"

            await client.send_message(
                chat_id=orders_chat,
                text=f"🎟Nueva solicitud:\n\n📩**Pedido**: <code>{user_message}</code>\n👤**Usuario**: {message.from_user.mention} (__{user_id}__)\n🔗**Link**: {message.link}",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "🫡Orden Lista🫡",
                                # chat + id del pedido: el admin puede responder
                                # en el chat correcto aunque no sea GROUP_ID
                                callback_data=f"order_ready_{message.chat.id}_{message.id}",
                            ),
                            InlineKeyboardButton(
                                "❌No encontrado❌",
                                callback_data=f"order_404_{message.chat.id}_{message.id}",
                            ),
                        ]
                    ]
                ),
            )
    else:
        await message.reply("No voy a reenviar una orden vacia")
