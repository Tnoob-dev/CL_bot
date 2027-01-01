"""Tests de los parsers puros (utils/parsing.py)."""

from utils.parsing import parse_order_target, parse_post_links


def test_order_target_formato_nuevo_con_chat_y_mensaje():
    assert parse_order_target("order_ready_-1001234_55", "order_ready_", "grupo") == (
        -1001234,
        55,
    )


def test_order_target_formato_antiguo_usa_el_chat_por_defecto():
    assert parse_order_target("order_404_55", "order_404_", "grupo") == ("grupo", 55)


def test_order_target_chat_positivo():
    assert parse_order_target("order_ready_42_7", "order_ready_", None) == (42, 7)


def test_parse_post_links_valido():
    text = "/post [('Ver', 'https://a'), ('Otra', 'https://b')]"

    assert parse_post_links(text) == [("Ver", "https://a"), ("Otra", "https://b")]


def test_parse_post_links_invalidos():
    assert parse_post_links(None) is None
    assert parse_post_links("/post") is None
    assert parse_post_links("/post no-es-python") is None
    assert parse_post_links("/post {'a': 'b'}") is None
    assert parse_post_links("/post [('solo-texto',)]") is None
    assert parse_post_links("/post [(1, 'https://a')]") is None
    assert parse_post_links("/post []") is None
