"""O arquivo do token com a leitura dos Reels (RN-87) e a publicação ao mesmo tempo."""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from app.infrastructure import instagram_graph
from app.services import instagram_api


def _guardado(pasta):
    return json.loads((pasta / "instagram_token.json").read_text("utf-8"))["token"]


@pytest.fixture
def canais(tmp_path, monkeypatch):
    """Os canais A e B, cada um com o seu token; o de A já pede renovação."""
    velho = (datetime.utcnow() - timedelta(days=40)).isoformat()
    for nome in "ab":
        (tmp_path / nome).mkdir()
        dados = {"token": f"IGAA-{nome}", "renovado_em": velho}
        (tmp_path / nome / "instagram_token.json").write_text(json.dumps(dados), "utf-8")
    ativo = {"canal": "a"}
    monkeypatch.setattr(instagram_api, "active_channel_root", lambda: tmp_path / ativo["canal"])
    return tmp_path, ativo


def test_trocar_de_canal_durante_a_renovacao_nao_mistura_os_tokens(canais, monkeypatch):
    raiz, ativo = canais

    def renovar(token):
        ativo["canal"] = "b"
        return f"{token}-novo", 1

    monkeypatch.setattr(instagram_graph, "renovar_token", renovar)
    assert instagram_api.token_atual() == "IGAA-a-novo"
    assert (_guardado(raiz / "a"), _guardado(raiz / "b")) == ("IGAA-a-novo", "IGAA-b")


def test_leitura_e_publicacao_juntas_renovam_uma_vez_so(canais, monkeypatch):
    renovacoes = []

    def renovar(token):
        renovacoes.append(token)
        time.sleep(0.05)  # tempo para as outras chegarem ao mesmo ponto
        return "IGAA-novo", 1

    monkeypatch.setattr(instagram_graph, "renovar_token", renovar)
    with ThreadPoolExecutor(8) as threads:
        tokens = list(threads.map(lambda _: instagram_api.token_atual(), range(8)))
    assert renovacoes == ["IGAA-a"]
    assert set(tokens) == {"IGAA-novo"}


def test_gravacao_que_morre_no_meio_preserva_o_token_antigo(canais, monkeypatch):
    raiz, _ = canais

    def morre(*_):
        raise OSError("processo encerrado")

    monkeypatch.setattr(instagram_api.os, "replace", morre)
    with pytest.raises(OSError):
        instagram_api._guardar_token("IGAA-outro")
    assert _guardado(raiz / "a") == "IGAA-a"


def test_falha_ao_renovar_nao_leva_o_token_para_o_log(canais, monkeypatch, caplog):
    def falha(token):
        raise RuntimeError(f"Illegal header value b'Bearer {token}'")

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(instagram_graph, "renovar_token", falha)
    assert instagram_api.token_atual() == "IGAA-a"
    assert "RuntimeError" in caplog.text
    assert "IGAA" not in caplog.text


def test_espaco_colado_ao_token_do_env_nao_vai_para_o_cabecalho(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram_api, "active_channel_root", lambda: tmp_path)
    monkeypatch.setattr(instagram_api.settings, "instagram_access_token", " IGAA-env \n")
    assert instagram_api.token_atual() == "IGAA-env"
