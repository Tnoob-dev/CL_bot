"""Tests de los helpers del servidor de streaming (stream/server.py)."""

import pytest

pytest.importorskip("aiohttp", reason="el servidor de streaming usa aiohttp")

from stream import server
from stream.config import StreamConfig


class _FakeTransport:
    def __init__(self, peername):
        self._peername = peername

    def get_extra_info(self, name):
        return self._peername if name == "peername" else None


class _FakeRequest:
    def __init__(self, headers=None, peername=None):
        self.headers = headers or {}
        self.transport = _FakeTransport(peername)


def test_rango_normal():
    assert server._parse_range_header("bytes=0-499", 1000) == (0, 499)


def test_rango_abierto_hasta_el_final():
    assert server._parse_range_header("bytes=500-", 1000) == (500, 999)


def test_rango_sufijo():
    assert server._parse_range_header("bytes=-500", 1000) == (500, 999)


def test_rango_invalido_lanza():
    with pytest.raises(ValueError):
        server._parse_range_header("bytes=abc-def", 1000)


def test_parse_exp():
    assert server._parse_exp("1700000000") == 1700000000
    assert server._parse_exp(None) is None
    assert server._parse_exp("no-es-un-numero") is None


def test_ip_usa_cf_connecting_ip():
    request = _FakeRequest(
        {"CF-Connecting-IP": "1.2.3.4", "X-Forwarded-For": "9.9.9.9, 8.8.8.8"}
    )

    assert server._get_requester_ip(request) == "1.2.3.4"


def test_ip_usa_la_ultima_entrada_de_x_forwarded_for():
    # La primera entrada la puede escribir el cliente; la ultima la pone el
    # proxy mas cercano.
    request = _FakeRequest({"X-Forwarded-For": "9.9.9.9, 8.8.8.8"})

    assert server._get_requester_ip(request) == "8.8.8.8"


def test_ip_cae_en_peername():
    request = _FakeRequest(peername=("10.0.0.1", 1234))

    assert server._get_requester_ip(request) == "10.0.0.1"


def test_ip_desconocida():
    assert server._get_requester_ip(_FakeRequest()) == "unknown"


def test_limite_de_peticiones_por_ip():
    server._ongoing_requests.clear()
    ip = "1.1.1.1"

    try:
        for _ in range(StreamConfig.REQUEST_LIMIT):
            assert server._allow_request(ip)
            server._ongoing_requests[ip] += 1

        assert not server._allow_request(ip)
        # Otra IP no se ve afectada
        assert server._allow_request("2.2.2.2")
    finally:
        server._ongoing_requests.clear()
