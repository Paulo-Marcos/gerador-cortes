"""RN-57: reconectar o YouTube nunca troca nem apaga um token que ainda publica.

Cada caso percorre o login inteiro com as bibliotecas de verdade; o navegador e a
rede são falsos (`youtube_falso`).
"""

from __future__ import annotations

import socket
import threading

import pytest
from app.core import channel_paths
from app.infrastructure import conta_do_destino_store, youtube_api
from app.services import youtube_auth

from tests.services import youtube_falso as falso


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    raiz = falso.montar_canais(monkeypatch, tmp_path)
    monkeypatch.setattr(
        youtube_auth, "youtube_client_secrets_path", lambda: tmp_path / "client_secrets.json"
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as livre:
        livre.bind(("localhost", 0))
        porta = livre.getsockname()[1]
    monkeypatch.setattr(youtube_auth.settings, "youtube_oauth_port", porta)
    monkeypatch.setattr(youtube_auth, "_estado", youtube_auth._EstadoFluxo())
    youtube_auth._esquecer_titulo_em_cache()
    return raiz


def _conta_gravada(canal: str, conta_id: str, nome: str) -> None:
    banco = channel_paths.settings_db_path()
    conta_do_destino_store.gravar(banco, canal, "youtube", conta_id, nome, "2026-12-01")


def _entrar(ao_conectar=lambda: None) -> dict:
    """Clica em reconectar, espera o login terminar e devolve o status da tela."""
    assert youtube_auth.iniciar_conexao(ao_conectar=ao_conectar)["status"] == "iniciado"
    for thread in threading.enumerate():
        if thread.name == "youtube-oauth-flow":
            thread.join(timeout=20)
            assert not thread.is_alive()
    return youtube_auth.status()


def test_reconectar_com_tudo_marcado_troca_o_token_e_avisa_quem_pediu(raiz, monkeypatch):
    token = falso.token_de(raiz, "alfa")
    falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    falso.google_do_login(monkeypatch)
    avisos = []

    estado = _entrar(ao_conectar=lambda: avisos.append(1))

    assert estado["erro"] is None
    assert estado["conectado"] is True
    assert estado["sem_permissao_de_estatisticas"] is False
    assert falso.lido(token)["token"] == "novo"
    assert set(falso.lido(token)["scopes"]) == set(falso.TRES_ESCOPOS)
    assert avisos == [1]
    assert [p.name for p in token.parent.iterdir()] == ["token.json"]


def test_permissao_desmarcada_mantem_o_token_e_diz_qual_faltou(raiz, monkeypatch):
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    falso.google_do_login(monkeypatch, concedidos=falso.SEM_ESTATISTICAS)
    avisos = []

    estado = _entrar(ao_conectar=lambda: avisos.append(1))

    assert token.read_text(encoding="utf-8") == antes
    assert "estatísticas" in estado["erro"]
    assert "enviar vídeos" not in estado["erro"]
    assert "Scope has changed" not in estado["erro"]
    assert estado["conectado"] is True
    assert avisos == []


def test_consentimento_negado_mantem_o_token(raiz, monkeypatch):
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    falso.google_do_login(monkeypatch, volta={"error": "access_denied"})

    estado = _entrar()

    assert token.read_text(encoding="utf-8") == antes
    assert "não foi autorizado" in estado["erro"]
    assert estado["fluxo_em_andamento"] is False


def test_janela_fechada_encerra_o_login_e_mantem_o_token(raiz, monkeypatch):
    """Antes o login esperava para sempre: só reiniciar o app liberava o botão."""
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    falso.google_do_login(monkeypatch)
    monkeypatch.setattr(falso.webbrowser, "get", lambda _n=None: falso.Navegador(None))
    monkeypatch.setattr(youtube_api, "ESPERA_PELO_LOGIN_SEG", 0.2)

    estado = _entrar()

    assert token.read_text(encoding="utf-8") == antes
    assert estado["fluxo_em_andamento"] is False
    assert "a tempo" in estado["erro"]


def test_o_prazo_do_login_da_tempo_de_digitar_a_senha():
    assert 120 <= youtube_api.ESPERA_PELO_LOGIN_SEG <= 600


def test_login_sem_autorizacao_permanente_mantem_o_token(raiz, monkeypatch):
    """Sem refresh_token o arquivo nem seria lido de volta: o canal pararia."""
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    falso.google_do_login(monkeypatch, com_renovacao=False)

    estado = _entrar()

    assert token.read_text(encoding="utf-8") == antes
    assert estado["erro"]


def test_conta_diferente_da_do_canal_mantem_o_token(raiz, monkeypatch):
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    _conta_gravada("alfa", "UCalfa", "Canal Alfa")
    falso.google_do_login(monkeypatch, conta=("UCoutra", "Outra Conta"))

    estado = _entrar()

    assert token.read_text(encoding="utf-8") == antes
    assert "Outra Conta" in estado["erro"]
    assert "Canal Alfa" in estado["erro"]
    assert "Esquecer" in estado["erro"]


def test_conta_que_ja_e_de_outro_canal_e_recusada_mesmo_sem_conta_gravada(raiz, monkeypatch):
    _conta_gravada("beta", "UCbeta", "Canal Beta")
    falso.google_do_login(monkeypatch, conta=("UCbeta", "Canal Beta"))

    estado = _entrar()

    assert not falso.token_de(raiz, "alfa").exists()
    assert "beta" in estado["erro"]


def test_recusar_a_conta_de_outro_canal_nao_toca_no_token_atual(raiz, monkeypatch):
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    _conta_gravada("beta", "UCbeta", "Canal Beta")
    falso.google_do_login(monkeypatch, conta=("UCbeta", "Canal Beta"))

    estado = _entrar()

    assert token.read_text(encoding="utf-8") == antes
    assert estado["conectado"] is True


def test_o_login_nao_aprende_a_conta(raiz, monkeypatch):
    """Quem aprende é o envio (RN-31); o login só confere."""
    falso.google_do_login(monkeypatch)

    _entrar()

    assert conta_do_destino_store.ler_todas(channel_paths.settings_db_path(), "alfa") == {}


@pytest.mark.parametrize("conta", [RuntimeError("sem cota"), ("", "")])
def test_conta_que_nao_se_le_nao_troca_um_token_que_publica(raiz, monkeypatch, conta):
    token = falso.token_de(raiz, "alfa")
    antes = falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    falso.google_do_login(monkeypatch, conta=conta)

    estado = _entrar()

    assert token.read_text(encoding="utf-8") == antes
    assert "confirmar" in estado["erro"]
    assert "Você entrou com" not in estado["erro"], "não ler a conta não é conta errada"


def test_conta_que_nao_se_le_ainda_conecta_o_canal_sem_token(raiz, monkeypatch):
    """Nada a perder: grava, e a conferência antes do envio (RN-31) segue valendo."""
    falso.google_do_login(monkeypatch, conta=RuntimeError("sem cota"))

    estado = _entrar()

    assert estado["erro"] is None
    assert falso.token_de(raiz, "alfa").exists()


def test_trocar_de_canal_no_meio_do_login_grava_no_canal_que_comecou(raiz, monkeypatch):
    token_beta = falso.token_de(raiz, "beta")
    antes_do_beta = falso.gravar_token(token_beta, falso.TRES_ESCOPOS, acesso="do-beta")
    # A conta é a do alfa: conferir contra o beta, que acabou de ficar ativo, a recusaria.
    _conta_gravada("alfa", "UCalfa", "Canal Alfa")
    _conta_gravada("beta", "UCbeta", "Canal Beta")
    durante = []

    def trocar():
        falso.ativar(raiz, "beta")
        durante.append(youtube_auth.status())

    falso.google_do_login(monkeypatch, antes_de_voltar=trocar)

    _entrar()

    assert falso.lido(falso.token_de(raiz, "alfa"))["token"] == "novo"
    assert token_beta.read_text(encoding="utf-8") == antes_do_beta
    assert durante[0]["fluxo_em_andamento"] is False, "o login é do outro canal"


def test_erro_do_login_de_um_canal_nao_aparece_no_outro(raiz, monkeypatch):
    falso.google_do_login(monkeypatch, volta={"error": "access_denied"})
    assert _entrar()["erro"]

    falso.ativar(raiz, "beta")
    assert youtube_auth.status()["erro"] is None

    falso.ativar(raiz, "alfa")
    assert youtube_auth.status()["erro"]


def test_segundo_clique_durante_o_login_nao_culpa_outro_programa(raiz, monkeypatch):
    """A porta está ocupada pelo próprio login, e a mensagem mandava fechar outro app."""
    respostas = []
    falso.google_do_login(
        monkeypatch,
        antes_de_voltar=lambda: respostas.append(
            youtube_auth.iniciar_conexao(ao_conectar=lambda: None)
        ),
    )

    _entrar()

    assert respostas[0]["status"] == "em_andamento"


def test_nada_do_login_vai_para_o_log(raiz, monkeypatch, caplog):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS)
    caplog.set_level("DEBUG", logger="app")

    falso.google_do_login(monkeypatch, conta=RuntimeError("sem cota"))
    erro = _entrar()["erro"]

    for segredo in ("renovacao-nova", "segredo-falso", "codigo", "novo"):
        assert segredo not in caplog.text
        assert segredo not in erro
