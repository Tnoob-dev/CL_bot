"""Tests de los tokens de streaming (stream/file_properties.py)."""

import time

import pytest

from stream.config import StreamConfig
from stream.file_properties import (
    FileInfo,
    build_token,
    get_short_hash,
    pack_file,
    verify_token,
)


@pytest.fixture
def file_info():
    return FileInfo(
        file_size=1024,
        mime_type="video/mp4",
        file_name="movie.mp4",
        file_id="file-id",
        message_id=42,
        duration=0,
    )


def test_pack_file_es_determinista(file_info):
    first = pack_file("movie.mp4", 1024, "video/mp4", 42)
    second = pack_file("movie.mp4", 1024, "video/mp4", 42)

    assert first == second


def test_pack_file_depende_del_secreto(file_info, monkeypatch):
    with_secret_a = pack_file("movie.mp4", 1024, "video/mp4", 42)
    monkeypatch.setattr(StreamConfig, "SECRET", "otro-secreto")
    with_secret_b = pack_file("movie.mp4", 1024, "video/mp4", 42)

    assert with_secret_a != with_secret_b


def test_pack_file_cambia_si_cambia_cualquier_propiedad():
    base = pack_file("movie.mp4", 1024, "video/mp4", 42)

    assert base != pack_file("otra.mp4", 1024, "video/mp4", 42)
    assert base != pack_file("movie.mp4", 2048, "video/mp4", 42)
    assert base != pack_file("movie.mp4", 1024, "video/webm", 42)
    assert base != pack_file("movie.mp4", 1024, "video/mp4", 43)


def test_get_short_hash_respeta_hash_length(monkeypatch):
    monkeypatch.setattr(StreamConfig, "HASH_LENGTH", 16)

    assert len(get_short_hash(pack_file("movie.mp4", 1024, "video/mp4", 42))) == 16

    monkeypatch.setattr(StreamConfig, "HASH_LENGTH", 8)
    assert len(get_short_hash(pack_file("movie.mp4", 1024, "video/mp4", 42))) == 8


def test_token_sin_caducidad(file_info, monkeypatch):
    monkeypatch.setattr(StreamConfig, "TOKEN_TTL", 0)

    token, expires_at = build_token(file_info)

    assert expires_at is None
    assert verify_token(file_info, token, expires_at)
    assert not verify_token(file_info, token, 123)
    assert not verify_token(file_info, None, None)
    assert not verify_token(file_info, "0" * StreamConfig.HASH_LENGTH, None)


def test_token_con_caducidad(file_info, monkeypatch):
    monkeypatch.setattr(StreamConfig, "TOKEN_TTL", 3600)

    before = int(time.time())
    token, expires_at = build_token(file_info)

    assert expires_at is not None
    assert expires_at >= before + 3600
    assert verify_token(file_info, token, expires_at)


def test_token_caducado_se_rechaza(file_info, monkeypatch):
    monkeypatch.setattr(StreamConfig, "TOKEN_TTL", 3600)

    expired_at = int(time.time()) - 1
    token = get_short_hash(
        pack_file(
            file_info.file_name,
            file_info.file_size,
            file_info.mime_type,
            file_info.message_id,
            expires_at=expired_at,
        )
    )

    assert not verify_token(file_info, token, expired_at)


def test_token_sin_exp_se_rechaza_si_hay_ttl(file_info, monkeypatch):
    monkeypatch.setattr(StreamConfig, "TOKEN_TTL", 3600)

    token, _ = build_token(file_info)

    assert not verify_token(file_info, token, None)


def test_no_se_puede_extender_la_caducidad(file_info, monkeypatch):
    monkeypatch.setattr(StreamConfig, "TOKEN_TTL", 3600)

    token, expires_at = build_token(file_info)

    # Mismo token con otra fecha: la firma ya no coincide.
    assert not verify_token(file_info, token, expires_at + 3600)
