"""RN-55: a categoria e a mensagem que se guardam de cada erro do robô (#580)."""

from __future__ import annotations

import httpx
import pytest
from app.domain.publicacao import business_suite_reels, instagram_reels, tiktok_studio
from app.domain.publicacao.conta_do_destino import ContaDivergente, ContaIlegivel
from app.domain.publicacao.erro_do_robo import CategoriaDoErro
from app.infrastructure.instagram_graph import ErroDoInstagram
from app.services import causa_do_erro_do_robo
from app.services.causa_do_erro_do_robo import (
    classificar,
    mensagem_do_erro,
    nao_abriu_o_navegador,
)
from app.services.falhas_do_navegador import (
    ChromeNaoAbriu,
    ConexaoRecusada,
    NavegadorIndisponivel,
    PlaywrightAusente,
)

TikTok = tiktok_studio.RoteiroInterrompido
PassoTT = tiktok_studio.Passo


class TargetClosedError(Exception):
    """O nome da classe do Playwright, que é opcional."""


def causado_por(erro: Exception, origem: Exception) -> Exception:
    erro.__cause__ = origem
    return erro


CASOS = [
    (TikTok(PassoTT.LEGENDA, "Timeout 5000ms"), "pagina_mudou"),
    (instagram_reels.RoteiroInterrompido(instagram_reels.Passo.COMPOSITOR), "pagina_mudou"),
    (business_suite_reels.RoteiroInterrompido(business_suite_reels.Passo.AVANCAR), "pagina_mudou"),
    (NavegadorIndisponivel("portas ocupadas"), "navegador"),
    (ConexaoRecusada("ECONNREFUSED"), "navegador"),
    (causado_por(TikTok(PassoTT.ABRIR), ChromeNaoAbriu("x")), "navegador"),
    (causado_por(TikTok(PassoTT.ABRIR), PlaywrightAusente("x")), "navegador"),
    # A conferência da conta embrulha o Chrome que não abriu na classe do login.
    (causado_por(ContaIlegivel("não abri"), ChromeNaoAbriu("x")), "navegador"),
    # A janela fechada no meio da legenda não quer dizer que a página mudou.
    (causado_por(TikTok(PassoTT.LEGENDA), TargetClosedError("closed")), "navegador"),
    (ContaIlegivel("qual conta?"), "login"),
    (ContaDivergente("outra conta"), "login"),
    (TikTok(PassoTT.SESSAO), "login"),
    (ErroDoInstagram("recusou (400)"), "api"),
    (httpx.ConnectTimeout("demorou"), "api"),
    (TikTok(PassoTT.REVISAO, "video recusado"), "outro"),
    (ValueError("Este short ainda nao foi renderizado."), "outro"),
]


@pytest.mark.parametrize(("erro", "categoria"), CASOS)
def test_todo_erro_tem_categoria(erro, categoria):
    assert classificar(erro) is CategoriaDoErro(categoria)


@pytest.mark.parametrize(
    ("erro", "repete"),
    [
        (NavegadorIndisponivel("x"), True),
        (ConexaoRecusada("x"), True),
        (causado_por(ContaIlegivel("x"), ChromeNaoAbriu("x")), True),
        (causado_por(TikTok(PassoTT.ABRIR), ChromeNaoAbriu("x")), True),
        # Sem o Playwright, a segunda tentativa daria no mesmo.
        (causado_por(TikTok(PassoTT.ABRIR), PlaywrightAusente("x")), False),
        # O site não carregou: o navegador abriu.
        (causado_por(TikTok(PassoTT.ABRIR), TimeoutError("goto")), False),
        # Depois do primeiro passo pode haver vídeo na rede, seja qual for a origem.
        (causado_por(TikTok(PassoTT.ARQUIVO), ChromeNaoAbriu("x")), False),
        (causado_por(TikTok(PassoTT.LEGENDA), TargetClosedError("x")), False),
        (TikTok(PassoTT.LEGENDA), False),
        (ContaIlegivel("faça login"), False),
        (ErroDoInstagram("x"), False),
    ],
)
def test_so_o_navegador_que_nao_abriu_vale_nova_tentativa(erro, repete):
    assert nao_abriu_o_navegador(erro) is repete


@pytest.mark.parametrize(
    ("original", "guardada"),
    [
        (
            r"nao abriu C:\Users\Ana Lima\canais\x\browser\tiktok; feche a janela",
            "nao abriu tiktok; feche a janela",
        ),
        (r"[WinError 2] 'C:\\Chrome\\chrome.exe'", "[WinError 2] 'chrome.exe'"),
        ("de D:/lives/a b/v.mp4 para E:/x/y.mp4", "de v.mp4 para y.mp4"),
        (r"copiei C:\Users\Ana\v.mp4 para D:\Users\Ana\w.mp4", "copiei v.mp4 para w.mp4"),
        (
            "goto https://www.tiktok.com/upload falhou (1/2)",
            "goto https://www.tiktok.com/upload falhou (1/2)",
        ),
        (
            "em https://www.tiktok.com/login?code=abc123",
            "em https://www.tiktok.com/login?[oculto]",
        ),
        ("Authorization: Bearer abcdefgh12345", "Authorization: [oculto]"),
    ],
)
def test_a_mensagem_fica_sem_segredo_e_sem_as_pastas_do_operador(original, guardada):
    assert mensagem_do_erro(RuntimeError(original)) == guardada


@pytest.mark.parametrize(
    ("original", "guardada"),
    [
        (r"sem acesso a C:\Users\Ana Lima", "sem acesso a [pasta do usuário]"),
        (r"[WinError 5] 'c:\\users\\ana lima'", "[WinError 5] '[pasta do usuário]'"),
        ("sem acesso a C:/Users/Ana Lima: negado", "sem acesso a [pasta do usuário]: negado"),
        # Dentro dela, as pastas saem como em qualquer caminho.
        (r"abri C:\Users\Ana Lima\v.mp4", "abri v.mp4"),
        # Outra pasta que só começa igual.
        (r"abri C:\Users\Ana Limao", "abri Ana Limao"),
    ],
)
def test_o_caminho_que_para_na_pasta_do_usuario_nao_deixa_o_nome(monkeypatch, original, guardada):
    monkeypatch.setattr(causa_do_erro_do_robo, "_pasta_do_usuario", lambda: r"C:\Users\Ana Lima")

    assert mensagem_do_erro(RuntimeError(original)) == guardada


@pytest.mark.parametrize(
    ("original", "guardada"),
    [
        (r"nao li \\srv-casa\videos da Ana\v.mp4; tente", "nao li v.mp4; tente"),
        (r"[Errno 2] '\\\\srv\\videos\\v.mp4'", "[Errno 2] 'v.mp4'"),
        (r"de \\srv\a\v.mp4 para C:\b\w.mp4", "de v.mp4 para w.mp4"),
        ("goto https://www.tiktok.com/a/b", "goto https://www.tiktok.com/a/b"),
    ],
)
def test_o_caminho_de_rede_perde_o_servidor_e_as_pastas(original, guardada):
    assert mensagem_do_erro(RuntimeError(original)) == guardada


def test_erro_sem_texto_ainda_diz_o_que_foi():
    assert mensagem_do_erro(TimeoutError()) == "TimeoutError"
