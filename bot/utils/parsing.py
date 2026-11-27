"""Parsers puros para datos de comandos y callbacks.

Sin Telegram ni base de datos a proposito: asi se pueden testear sin arrancar
el bot ni tener credenciales.
"""

from ast import literal_eval


def parse_order_target(data: str, prefix: str, fallback_chat) -> tuple[object, int]:
    """Extrae (chat_destino, message_id) de un callback de pedido.

    Formato nuevo: <prefix><chat_id>_<msg_id>.
    Formato antiguo (botones ya enviados): <prefix><msg_id>, que se responde
    en `fallback_chat` (normalmente GROUP_ID).
    """
    tail = data[len(prefix):]
    chat_part, _, msg_part = tail.rpartition("_")

    if chat_part.lstrip("-").isdigit() and msg_part.isdigit():
        return int(chat_part), int(msg_part)

    return fallback_chat, int(tail)


def parse_post_links(text: str | None) -> list[tuple[str, str]] | None:
    """Extrae la lista de botones del texto del comando /post.

    Formato esperado: /post [('Texto', 'https://...'), ...]
    Devuelve None si el texto no es una lista valida de pares (texto, url).
    """
    if not text:
        return None

    parts = text.split(maxsplit=1)

    if len(parts) != 2:
        return None

    try:
        raw = literal_eval(parts[1])
    except (ValueError, SyntaxError):
        return None

    if not isinstance(raw, (list, tuple)):
        return None

    links = []

    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        label, url = item
        if not isinstance(label, str) or not isinstance(url, str):
            return None
        links.append((label, url))

    return links or None
