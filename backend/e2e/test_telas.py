"""Ponta a ponta: o app inteiro no navegador, com o canal inventado de `dados.py`.

Abrir, recarregar, console e rolagem valem para toda tela de `TELAS`: tela nova entra ali e
já nasce coberta nisso. Menu e voltar valem só para os casos listados em cada teste; o
README diz quais ficaram de fora e por quê. Fica fora do `pytest` comum (o `testpaths` é
`tests`) porque precisa do frontend instalado, do Chromium e do ffmpeg. De `backend/`:

    playwright install chromium   # uma vez
    pytest e2e
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Response,
    Route,
    expect,
    sync_playwright,
)

from e2e.dados import (
    CORTE_PRONTO,
    ERRO_DA_LIVE,
    FIRE,
    LIVE,
    LIVE_VAZIA,
    TEMA,
    TITULO_DA_LIVE,
)
from e2e.rede import esperar_a_rede_calar, ouvir_a_rede
from e2e.sondas import itens_fora_de_alcance, rolagem_indevida, sobra_do_texto

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend"
sys.path.insert(0, str(BACKEND.parent / "bin"))
import frontend_prd  # noqa: E402 — mora em bin/, fora do pacote

_ESPERA_DO_BACKEND_S = 90
_ESPERA_DO_BUILD_S = 600
_HTTP_ERRO = 400

_LIVE = f"/projetos/{LIVE}"
_EDITOR = f"{_LIVE}/cortes/{FIRE}"
_POS = f"{_LIVE}/post-production?corte={FIRE}"
TELAS = {
    "biblioteca": "/projetos",
    "cortes-da-live": _LIVE,
    "riscados-a-vista": f"{_LIVE}?riscados=visiveis",
    "live-sem-cortes": f"/projetos/{LIVE_VAZIA}",
    "live-com-erro": "/projetos/live-com-erro",
    "editor": _EDITOR,
    "pos": _POS,
    "metadados": f"{_LIVE}/metadados?corte={CORTE_PRONTO}",
    "revisao": f"{_LIVE}/final-review?corte={CORTE_PRONTO}",
    "shorts": "/shorts",
    "fire": f"/shorts/{FIRE}",
    "prateleira": f"/shorts/{FIRE}/workspace",
    "prontos": "/prontos",
    "temas": "/temas",
    "montar-video": f"/temas/{TEMA}/montagem",
    "buscar-lives": "/buscar-lives",
    "ranking": "/ranking-lives",
    "padroes-de-capa": "/padroes-thumbnail",
    "analises": "/analises",
    "configuracoes": "/canais",
    "atalhos": "/atalhos",
    "novidades": "/novidades",
    "fila": "/fila",
}
JANELAS = {"notebook": (1366, 768), "monitor": (1920, 1080)}
# YouTube e IA, desligados aqui: a tela mostra a falha, que é o certo.
_PRECISA_DA_INTERNET = ("/api/youtube/lives", "/api/ranking-lives", "/api/novidades/traduzir")
# O navegador repete no console, sem a URL, a resposta que `_vigiar` já conferiu com ela.
_ECO_DA_RESPOSTA = "Failed to load resource"
# A 404 mantém o endereço, tem título e não dá erro no console: sem procurá-la, passa por tela boa.
_TITULO_DA_404 = "Esta página não existe"


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _esperar_backend(url: str, processo: subprocess.Popen, log: Path) -> None:
    prazo = time.monotonic() + _ESPERA_DO_BACKEND_S
    while time.monotonic() < prazo and processo.poll() is None:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(0.3)
    pytest.fail(
        f"O backend não subiu:\n{log.read_text(encoding='utf-8', errors='replace')[-3000:]}"
    )


@pytest.fixture(scope="module")
def api(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    pasta = tmp_path_factory.mktemp("canal")
    porta = _porta_livre()
    log = pasta / "backend.log"
    comando = [sys.executable, "-m", "e2e.servidor", "--porta", str(porta), "--pasta", str(pasta)]
    with log.open("wb") as saida:
        processo = subprocess.Popen(comando, cwd=BACKEND, stdout=saida, stderr=subprocess.STDOUT)
    try:
        _esperar_backend(f"http://127.0.0.1:{porta}/api/channels", processo, log)
        yield f"http://127.0.0.1:{porta}/api"
    finally:
        processo.terminate()
        try:
            processo.wait(timeout=20)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait(timeout=20)


@pytest.fixture(scope="module")
def app(api: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """O frontend compilado para esta API, numa pasta à parte.

    A URL da API entra no build: compilar em `frontend/dist` deixaria a instância deste
    checkout falando com um backend que já morreu.
    """
    dist = tmp_path_factory.mktemp("frontend") / "dist"
    feito = subprocess.run(
        [*frontend_prd.comando_do_build(FRONTEND), "--outDir", str(dist)],
        cwd=FRONTEND,
        env={**os.environ, "VITE_API_URL": api},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_ESPERA_DO_BUILD_S,
        check=False,
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    manipulador = frontend_prd.criar_manipulador(dist, FRONTEND / "public")
    servidor = frontend_prd.Servidor(("127.0.0.1", 0), manipulador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}"
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture(scope="module")
def navegador() -> Iterator[Browser]:
    with sync_playwright() as p:
        # Na nuvem o Chromium vem instalado, em versão que o Playwright não reconhece.
        chromium = p.chromium.launch(executable_path=os.environ.get("E2E_CHROMIUM"))
        yield chromium
        chromium.close()


def _sem_rede_do_youtube(contexto: BrowserContext) -> None:
    """A miniatura vem do YouTube: a suíte não depende da rede nem acusa a falta dela."""
    contexto.route(
        "**/i.ytimg.com/**",
        lambda r: r.fulfill(
            content_type="image/svg+xml", body="<svg xmlns='http://www.w3.org/2000/svg'/>"
        ),
    )


@pytest.fixture(params=JANELAS)
def pagina(request: pytest.FixtureRequest, navegador: Browser, app: str) -> Iterator[Page]:
    largura, altura = JANELAS[request.param]
    contexto = navegador.new_context(
        base_url=app, viewport={"width": largura, "height": altura}, locale="pt-BR"
    )
    _sem_rede_do_youtube(contexto)
    yield contexto.new_page()
    contexto.close()


def _abrir(pagina: Page, endereco: str) -> None:
    ouvir_a_rede(pagina)
    pagina.goto(endereco)
    _assentar(pagina)


def _assentar(pagina: Page) -> None:
    esperar_a_rede_calar(pagina)
    expect(pagina.locator("h1").first).to_be_attached()


def _vigiar(pagina: Page) -> list[str]:
    """Junta, enquanto a tela é usada, o que o operador veria no console."""
    erros: list[str] = []

    def resposta(r: Response) -> None:
        if r.status >= _HTTP_ERRO and not any(p in r.url for p in _PRECISA_DA_INTERNET):
            erros.append(f"{r.status} {r.request.method} {r.url}")

    pagina.on("response", resposta)
    pagina.on("pageerror", lambda erro: erros.append(f"exceção: {erro}"))
    pagina.on(
        "console",
        lambda m: (
            erros.append(f"console: {m.text}")
            if m.type == "error" and _ECO_DA_RESPOSTA not in m.text
            else None
        ),
    )
    return erros


@pytest.mark.parametrize("tela", TELAS)
def test_tela_abre_e_recarrega_no_mesmo_lugar_sem_erro_nem_rolagem_aninhada(
    pagina: Page, tela: str
) -> None:
    erros = _vigiar(pagina)
    _abrir(pagina, TELAS[tela])
    expect(pagina.get_by_role("heading", name=_TITULO_DA_404)).to_have_count(0)
    endereco, titulo = pagina.url, pagina.locator("h1").first.inner_text()
    assert endereco.endswith(TELAS[tela])
    assert rolagem_indevida(pagina) == []

    pagina.reload()
    _assentar(pagina)

    assert pagina.url == endereco
    expect(pagina.locator("h1").first).to_have_text(titulo)
    assert erros == []


def test_endereco_que_nao_existe_mostra_a_404(pagina: Page) -> None:
    _abrir(pagina, "/tela-que-nao-existe")

    expect(pagina.get_by_role("heading", name=_TITULO_DA_404)).to_be_visible()


def test_corte_riscado_so_aparece_com_os_riscados_a_vista(pagina: Page) -> None:
    menu_do_riscado = pagina.get_by_role("button", name="Mais ações do corte 7")
    _abrir(pagina, TELAS["cortes-da-live"])
    expect(menu_do_riscado).to_have_count(0)

    _abrir(pagina, TELAS["riscados-a-vista"])
    expect(menu_do_riscado).to_be_visible()


@pytest.mark.parametrize(
    "tela",
    ["cortes-da-live", "riscados-a-vista", "biblioteca", "shorts", "fire", "editor", "pos"],
)
def test_menu_aberto_fica_inteiro_a_vista_e_o_esc_devolve_o_foco(pagina: Page, tela: str) -> None:
    _abrir(pagina, TELAS[tela])
    gatilhos = pagina.locator("[aria-haspopup=menu]:visible")
    assert gatilhos.count() > 0

    for gatilho in gatilhos.all():
        gatilho.click()
        expect(pagina.locator("[role=menu]")).to_be_visible()
        assert itens_fora_de_alcance(pagina) == []

        pagina.keyboard.press("Escape")
        expect(pagina.locator("[role=menu]")).to_have_count(0)
        expect(gatilho).to_be_focused()


@pytest.mark.parametrize(
    ("origem", "abrir", "nome_da_origem"),
    [
        ("biblioteca", "main button[aria-label^='Abrir a live']", "Biblioteca"),
        ("cortes-da-live", "main button[aria-label^='Abrir o corte 3']", TITULO_DA_LIVE),
        ("cortes-da-live", "header a[aria-label^='Pós']", TITULO_DA_LIVE),
        ("cortes-da-live", "header a[aria-label^='Metadados']", TITULO_DA_LIVE),
        ("cortes-da-live", "header a[aria-label^='Revisão']", TITULO_DA_LIVE),
        ("shorts", "main a[href*='/shorts/']", "Shorts"),
    ],
)
def test_o_voltar_do_app_leva_a_tela_de_origem(
    pagina: Page, origem: str, abrir: str, nome_da_origem: str
) -> None:
    _abrir(pagina, TELAS[origem])
    endereco = pagina.url
    pagina.locator(abrir).first.click()
    expect(pagina).not_to_have_url(endereco)

    # O nome é parte da promessa, e só fica certo depois que a live carrega.
    pagina.get_by_role("link", name=f"Voltar para {nome_da_origem}", exact=True).click()

    expect(pagina).to_have_url(endereco)


@pytest.mark.parametrize(
    ("etapa", "chegada"),
    [
        ("Cortes", r"/cortes/.+"),
        ("Pós", r"/post-production\?corte=.+"),
        ("Metadados", r"/metadados"),
        ("Revisão", r"/final-review\?corte=.+"),
    ],
)
def test_o_voltar_do_navegador_leva_a_tela_de_origem(
    pagina: Page, etapa: str, chegada: str
) -> None:
    """A etapa escolhe um corte sozinha ao abrir: essa escolha não pode virar uma parada."""
    _abrir(pagina, _LIVE)
    endereco = pagina.url
    pagina.locator(f"header a[aria-label^='{etapa}']").click()
    expect(pagina).to_have_url(re.compile(chegada))

    pagina.go_back()

    expect(pagina).to_have_url(endereco)


def test_ver_o_que_falhou_mostra_o_motivo_e_so_oferece_reiniciar(pagina: Page) -> None:
    """A live com erro abria vazia, dizia "bruto guardado em disco" e oferecia analisar."""
    _abrir(pagina, TELAS["biblioteca"])
    pagina.get_by_text("Ver o que falhou").first.click()
    expect(pagina).to_have_url(re.compile(TELAS["live-com-erro"]))

    expect(pagina.get_by_text(ERRO_DA_LIVE)).to_be_visible()
    expect(pagina.get_by_role("button", name="Reiniciar a live")).to_be_visible()
    expect(pagina.get_by_text("bruto guardado em disco")).to_have_count(0)
    expect(pagina.get_by_role("button", name="Analisar com a IA")).to_have_count(0)


@pytest.mark.parametrize(
    ("etapa", "leituras", "fim"),
    [
        ("baixar", ["pendente", "baixando", "transcrevendo", "pronto"], "Analisar com a IA"),
        ("analisar", ["pronto", "analisando", "pronto", "erro"], "A IA falhou de novo"),
    ],
)
def test_depois_do_reiniciar_a_tela_segue_a_live_ate_o_fim_sem_recarregar(
    pagina: Page, api: str, etapa: str, leituras: list[str], fim: str
) -> None:
    """O download e a IA estão desligados aqui: as leituras da live é que contam a retomada."""
    live = f"{api}/projetos/live-com-erro"
    restantes: list[str] = []

    def ler(rota: Route) -> None:
        resposta = rota.fetch()
        dados = resposta.json()
        if restantes:
            dados["status"] = restantes.pop(0) if len(restantes) > 1 else restantes[0]
            dados["erro_msg"] = "A IA falhou de novo" if dados["status"] == "erro" else ""
        rota.fulfill(response=resposta, json=dados)

    def reiniciar(rota: Route) -> None:
        restantes.extend(leituras)
        rota.fulfill(json={"projeto_id": "live-com-erro", "etapa": etapa, "message": "Recomecei."})

    pagina.route(live, ler)
    pagina.route(f"{live}/reiniciar", reiniciar)
    _abrir(pagina, TELAS["live-com-erro"])
    pagina.get_by_role("button", name="Reiniciar a live").click()

    expect(pagina.get_by_text(ERRO_DA_LIVE)).to_have_count(0)
    expect(pagina.get_by_text(fim).first).to_be_visible(timeout=20_000)
    # A tela ainda relê a live: sem esperar, o fechamento cortaria uma leitura no meio.
    pagina.unroute_all(behavior="wait")


def test_publicar_na_revisao_abre_o_lote_e_um_clique_nao_envia_nada(pagina: Page) -> None:
    escritas: list[str] = []
    pagina.on("request", lambda r: escritas.append(r.url) if "youtube" in r.url.lower() else None)
    _abrir(pagina, TELAS["revisao"])
    endereco = pagina.url
    escritas.clear()

    pagina.get_by_role("button", name="Publicar 1 corte").click()

    lote = pagina.get_by_role("dialog", name="Publicar em massa")
    expect(lote).to_be_visible()
    expect(lote.get_by_role("button", name="Publicar 1 corte")).to_be_visible()
    expect(pagina).to_have_url(endereco)
    assert escritas == []

    lote.get_by_role("button", name="Fechar").last.click()

    expect(lote).to_have_count(0)
    expect(pagina).to_have_url(endereco)


def _abrir_o_lote(pagina: Page, tela: str) -> Locator:
    """O lote do YouTube, aberto pelo botão da barra de ação da tela."""
    _abrir(pagina, TELAS[tela])
    pagina.get_by_role("button", name=re.compile(r"^Publicar \d+ corte")).click()
    lote = pagina.get_by_role("dialog", name="Publicar em massa")
    expect(lote).to_be_visible()
    return lote


def _so_um_corte_por_publicar(pagina: Page) -> None:
    """A live só libera o lote sem pendência: aqui só o corte pronto ainda falta subir."""

    def status(rota: Route) -> None:
        resposta = rota.fetch()
        corpo = resposta.json()
        corpo["cortes"] = [c for c in corpo["cortes"] if c["corte_id"] == CORTE_PRONTO]
        rota.fulfill(response=resposta, json=corpo)

    def cortes(rota: Route) -> None:
        resposta = rota.fetch()
        so_o_pronto = [c for c in resposta.json() if c["id"] == CORTE_PRONTO]
        rota.fulfill(response=resposta, json=so_o_pronto)

    pagina.route("**/api/export/projeto/*/status*", status)
    pagina.route(f"**/api/cortes/projeto/{LIVE}", cortes)


@pytest.mark.parametrize("tela", ["cortes-da-live", "metadados", "revisao"])
def test_o_lote_diz_o_canal_e_mostra_a_capa_que_sera_enviada(pagina: Page, tela: str) -> None:
    if tela == "cortes-da-live":
        _so_um_corte_por_publicar(pagina)
    lote = _abrir_o_lote(pagina, tela)

    expect(lote.get_by_text("Canal de destino:")).to_be_visible()
    capa = lote.get_by_role("img", name="Capa do corte 4")
    expect(capa).to_have_attribute("src", re.compile(rf"/{CORTE_PRONTO}/thumbnail\.jpg"))
    assert capa.evaluate("async (img) => (await img.decode(), img.naturalWidth)") > 0


def test_sem_capa_em_disco_o_lote_diz_isso_em_texto(pagina: Page) -> None:
    pagina.route("**/videos/**/thumbnail.*", lambda r: r.fulfill(status=404))
    lote = _abrir_o_lote(pagina, "revisao")

    expect(lote.get_by_text("Sem capa", exact=True)).to_be_visible()
    expect(lote.get_by_role("img", name="Capa do corte 4")).to_have_count(0)


def _dois_canais(pagina: Page) -> dict[str, str]:
    """A tela vê dois canais; mudar o `id` devolvido é trocar o canal em outra aba."""
    ativo = {"id": "canal-a"}

    def canais(rota: Route) -> None:
        resposta = rota.fetch()
        modelo = resposta.json()["canais"][0]
        lista = [
            {**modelo, "id": id_, "nome": nome, "handle": "", "ativo": id_ == ativo["id"]}
            for id_, nome in (("canal-a", "Primeiro canal"), ("canal-b", "Segundo canal"))
        ]
        rota.fulfill(response=resposta, json={"canais": lista, "ativo": ativo["id"]})

    pagina.route("**/api/channels", canais)
    return ativo


def test_canal_trocado_com_o_lote_aberto_nao_envia(pagina: Page) -> None:
    ativo = _dois_canais(pagina)
    envios: list[str] = []

    def envio(rota: Route) -> None:
        envios.append(rota.request.url)
        rota.fulfill(json={"message": "ok", "agenda": []})

    pagina.route("**/bulk-youtube", envio)
    lote = _abrir_o_lote(pagina, "revisao")
    expect(lote.get_by_text("Primeiro canal")).to_be_visible()

    ativo["id"] = "canal-b"
    lote.get_by_role("button", name="Publicar 1 corte").click()

    expect(lote.get_by_role("alert")).to_contain_text("O canal ativo agora é Segundo canal")
    expect(lote.get_by_role("strong").filter(has_text="Segundo canal")).to_be_visible()
    assert envios == []

    lote.get_by_role("button", name="Publicar 1 corte").click()
    expect(lote).to_have_count(0)
    assert len(envios) == 1


def test_canal_trocado_no_envio_de_um_corte_so_nao_envia(pagina: Page) -> None:
    """Quem confere aqui é o pedido: a janela fecha no clique, e a recusa aparece no aviso."""
    ativo = _dois_canais(pagina)
    envios: list[str] = []

    def envio(rota: Route) -> None:
        envios.append(rota.request.url)
        rota.fulfill(json={"status": "ok", "mensagem": "Enviado."})

    def abrir_a_conferencia() -> Locator:
        pagina.get_by_role("button", name="Enviar ao YouTube").first.click()
        janela = pagina.get_by_role("dialog", name="Enviar o corte #4 ao YouTube")
        expect(janela).to_be_visible()
        return janela

    pagina.route("**/api/export/corte/*/youtube", envio)
    _so_um_corte_por_publicar(pagina)
    _abrir(pagina, TELAS["cortes-da-live"])
    janela = abrir_a_conferencia()
    expect(janela.get_by_text("Primeiro canal")).to_be_visible()

    ativo["id"] = "canal-b"
    janela.get_by_role("button", name=re.compile("Agendar no YouTube|Enviar ao YouTube")).click()
    expect(pagina.get_by_text("O canal ativo agora é Segundo canal").first).to_be_visible()
    assert envios == []

    janela = abrir_a_conferencia()
    expect(janela.get_by_text("Segundo canal")).to_be_visible()
    janela.get_by_role("button", name=re.compile("Agendar no YouTube|Enviar ao YouTube")).click()
    expect(pagina.get_by_text("Enviado.").first).to_be_visible()
    assert len(envios) == 1
    # O sucesso relê a lista: sem isto, a página fecha com essa releitura no meio da rota.
    pagina.unroute_all(behavior="ignoreErrors")


@pytest.mark.parametrize("botao", ["Subir todos (1)", "Publicar com o robô"])
def test_canal_trocado_no_tiktok_horizontal_nao_envia(pagina: Page, botao: str) -> None:
    ativo = _dois_canais(pagina)
    envios: list[str] = []

    def envio(rota: Route) -> None:
        envios.append(rota.request.url)
        rota.fulfill(status=422, json={"detail": "O robô não roda no teste."})

    pagina.route(
        "**/api/shorts/lote", lambda r: r.fallback() if r.request.method == "GET" else envio(r)
    )
    pagina.route("**/tiktok-horizontal/assistido", envio)
    _so_um_corte_por_publicar(pagina)
    _abrir(pagina, TELAS["cortes-da-live"])
    pagina.get_by_role("button", name="Subir para o TikTok").first.click()
    janela = pagina.get_by_role("dialog", name="TikTok — cortes horizontais")
    expect(janela.get_by_text("Primeiro canal")).to_be_visible()

    ativo["id"] = "canal-b"
    janela.get_by_role("button", name=botao).click()
    expect(janela.get_by_text("O canal ativo agora é Segundo canal")).to_be_visible()
    assert envios == []

    janela.get_by_role("button", name=botao).click()
    expect(janela.get_by_text("O robô não roda no teste.")).to_be_visible()
    assert len(envios) == 1
    pagina.unroute_all(behavior="ignoreErrors")


@pytest.mark.parametrize("tema", ["dark", "light", "cinza"])
@pytest.mark.parametrize("largura", [None, 700])
def test_com_muitos_cortes_o_canal_e_os_botoes_seguem_a_vista(
    pagina: Page, tema: str, largura: int | None
) -> None:
    def trinta(rota: Route) -> None:
        resposta = rota.fetch()
        corpo = resposta.json()
        modelo = next(c for c in corpo["cortes"] if c["corte_id"] == CORTE_PRONTO)
        corpo["cortes"] = [
            modelo,
            *({**modelo, "corte_id": f"copia-{n}", "numero": n} for n in range(10, 39)),
        ]
        rota.fulfill(response=resposta, json=corpo)

    pagina.route("**/api/export/projeto/*/status*", trinta)
    pagina.add_init_script(f"localStorage.setItem('upgrade-theme', '{tema}')")
    lote = _abrir_o_lote(pagina, "revisao")
    if largura:
        pagina.set_viewport_size({"width": largura, "height": 700})
    lote.get_by_role("button", name="Uma data para tudo").click()

    linhas = lote.get_by_role("list", name="Cortes do lote").get_by_role("listitem")
    expect(linhas).to_have_count(30)
    linhas.last.scroll_into_view_if_needed()

    expect(pagina.locator("html")).to_have_attribute("data-theme", tema)
    for peca in (
        linhas.last,
        lote.get_by_text("Canal de destino:"),
        lote.get_by_role("button", name="Publicar 30 cortes"),
    ):
        expect(peca).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize(
    ("endereco", "aviso", "saida", "chegada"),
    [
        *(
            (f"/projetos/nada{etapa}", "Live não encontrada", "Ir para a Biblioteca", "/projetos")
            for etapa in (
                "",
                "/cortes",
                "/cortes/nada",
                "/post-production",
                "/metadados",
                "/final-review",
            )
        ),
        ("/shorts/nada", "Fire não encontrado", "Ir para Shorts", "/shorts"),
        ("/shorts/nada/workspace", "Fire não encontrado", "Ir para Shorts", "/shorts"),
    ],
)
def test_endereco_que_nao_existe_diz_que_nao_encontrou_e_da_a_saida(
    pagina: Page, endereco: str, aviso: str, saida: str, chegada: str
) -> None:
    erros = _vigiar(pagina)
    _abrir(pagina, endereco)

    expect(pagina.get_by_role("heading", name=aviso).first).to_be_visible()
    expect(pagina.get_by_text("0 cortes")).to_have_count(0)
    assert rolagem_indevida(pagina) == []
    # A recusa é a resposta certa aqui; qualquer outra coisa no console segue sendo defeito.
    assert [e for e in erros if not e.startswith("404 GET ")] == []

    pagina.get_by_role("button", name=saida).click()

    expect(pagina).to_have_url(re.compile(f"{chegada}$"))


def test_live_removida_em_outra_aba_durante_a_analise_nao_pisca(pagina: Page) -> None:
    removida = False
    leituras = 0

    def live(rota: Route) -> None:
        nonlocal leituras
        leituras += 1
        if removida:
            rota.fulfill(status=404, json={"detail": "Projeto não encontrado"})
            return
        resposta = rota.fetch()
        rota.fulfill(response=resposta, json={**resposta.json(), "status": "analisando"})

    pagina.route(f"**/api/projetos/{LIVE}", live)
    _abrir(pagina, _LIVE)
    removida = True

    aviso = pagina.get_by_role("heading", name="Live não encontrada").first
    expect(aviso).to_be_visible(timeout=10_000)
    pagina.wait_for_timeout(2_000)  # a segunda tentativa da mesma leitura
    lidas = leituras
    pagina.wait_for_timeout(7_000)  # mais de duas voltas do relógio de 3 s
    assert leituras == lidas
    expect(aviso).to_be_visible()


def test_com_a_api_fora_do_ar_a_live_nao_afirma_que_tem_0_cortes(pagina: Page, api: str) -> None:
    pagina.context.route(f"{api}/**", lambda r: r.abort())
    _abrir(pagina, _LIVE)

    expect(pagina.get_by_text("sem os dados da live").first).to_be_visible()
    expect(pagina.get_by_text("0 cortes")).to_have_count(0)
    expect(pagina.get_by_text("Live não encontrada")).to_have_count(0)


def test_a_pos_sem_corte_na_url_escolhe_um_sem_pedir_corte_vazio(pagina: Page) -> None:
    erros = _vigiar(pagina)
    _abrir(pagina, f"{_LIVE}/post-production")

    expect(pagina).to_have_url(re.compile(r"/post-production\?corte=.+"))
    _assentar(pagina)
    assert erros == []


@pytest.mark.parametrize("tela", ["cortes-da-live", "editor", "pos", "metadados", "revisao"])
def test_a_trilha_da_live_aparece_inteira(pagina: Page, tela: str) -> None:
    _abrir(pagina, TELAS[tela])
    trilha = pagina.get_by_role("navigation", name="Etapas da live")

    expect(trilha.get_by_role("link")).to_have_count(7)
    assert trilha.evaluate("(e) => e.scrollWidth - e.clientWidth") <= 0


@pytest.mark.parametrize("largura", [1600, 1680, 1760, 1919])
@pytest.mark.parametrize("tela", ["cortes-da-live", "pos"])
def test_a_trilha_cabe_entre_o_notebook_e_o_monitor(
    navegador: Browser, app: str, tela: str, largura: int
) -> None:
    """As contagens das outras etapas só voltam quando há largura para elas."""
    contexto = navegador.new_context(base_url=app, viewport={"width": largura, "height": 1000})
    _sem_rede_do_youtube(contexto)
    pagina = contexto.new_page()
    try:
        _abrir(pagina, TELAS[tela])
        trilha = pagina.get_by_role("navigation", name="Etapas da live")
        assert trilha.evaluate("(e) => e.scrollWidth - e.clientWidth") <= 0
    finally:
        contexto.close()


def _com_as_duas_ias_no_primeiro_corte(pagina: Page) -> None:
    def cortes(rota: Route) -> None:
        resposta = rota.fetch()
        lista = resposta.json()
        lista[0]["sugestoes_ia"] = [
            {"modelo": "claude", "inicio_seg": 600, "fim_seg": 1200, "titulo": ""},
            {"modelo": "gemini", "inicio_seg": 900, "fim_seg": 1500, "titulo": ""},
        ]
        rota.fulfill(response=resposta, json=lista)

    pagina.route(f"**/api/cortes/projeto/{LIVE}", cortes)


# 1200 é onde as etapas ganham coluna própria e a do corte fica mais estreita (86 px).
@pytest.mark.parametrize("largura", [1024, 1200, 1252, 1280, 1440])
def test_a_sugestao_de_cada_ia_cabe_na_coluna_do_corte(
    navegador: Browser, app: str, largura: int
) -> None:
    """RN-53: o intervalo que cada IA sugeriu passava por cima da duração do corte."""
    contexto = navegador.new_context(base_url=app, viewport={"width": largura, "height": 900})
    _sem_rede_do_youtube(contexto)
    pagina = contexto.new_page()
    _com_as_duas_ias_no_primeiro_corte(pagina)
    try:
        _abrir(pagina, _LIVE)
        sugestoes = pagina.get_by_title("O que cada IA sugeriu para este corte")
        expect(sugestoes).to_contain_text("Gemini 00:15:00 → 00:25:00")
        assert sobra_do_texto(sugestoes) <= 0
    finally:
        contexto.close()


def test_o_cartao_da_live_sem_cortes_abre_a_tela_que_analisa(pagina: Page) -> None:
    _abrir(pagina, TELAS["biblioteca"])
    cartao = pagina.get_by_role("article", name="Analisada, e a IA não propôs nada")
    cartao.get_by_text("Analisar com a IA").click(timeout=5000)

    expect(pagina).to_have_url(re.compile(f"/projetos/{LIVE_VAZIA}$"))
    expect(pagina.get_by_role("button", name="Analisar com a IA").first).to_be_visible()


def test_a_dica_da_busca_aparece_inteira(pagina: Page) -> None:
    _abrir(pagina, TELAS["biblioteca"])
    dica = pagina.get_by_role("button", name="Buscar live, tela ou ação").locator("span")

    assert dica.evaluate("(e) => e.scrollWidth - e.clientWidth") <= 0


def test_os_pesos_do_ranking_abrem_a_vista(pagina: Page) -> None:
    _abrir(pagina, TELAS["ranking"])
    pagina.get_by_role("button", name="Pesos do ranking").click()

    expect(pagina.get_by_role("heading", name="Pesos do ranking")).to_be_in_viewport()


def test_a_pagina_temas_filtra_as_passagens_guardadas(pagina: Page) -> None:
    _abrir(pagina, TELAS["temas"])
    passagens = pagina.locator("main li h2")
    expect(passagens).to_have_count(2)

    pagina.get_by_role("button", name=re.compile("^Platão")).click()

    expect(passagens).to_have_text(["Platão"])


def test_a_revisao_mostra_o_tamanho_do_arquivo(pagina: Page) -> None:
    """O vídeo inventado é 640x360 (`dados.py`)."""
    _abrir(pagina, TELAS["revisao"])

    expect(pagina.get_by_text("640×360", exact=True)).to_be_visible()


def _perguntas(pagina: Page) -> list[str]:
    return [campo.input_value() for campo in pagina.locator("ol textarea").all()]


def test_a_montagem_se_ordena_arrastando_e_pelo_teclado_e_reabre_igual(pagina: Page) -> None:
    """RN-66. Uma por janela, sobre o mesmo canal: parte da ordem em que estiver."""
    erros = _vigiar(pagina)
    _abrir(pagina, TELAS["montar-video"])
    itens = pagina.locator("ol > li")
    expect(itens).to_have_count(3)
    antes = _perguntas(pagina)

    # Solta no alto do cartão: na janela baixa, o meio dele fica fora da vista.
    itens.nth(0).locator("[draggable=true]").drag_to(
        itens.nth(2), target_position={"x": 60, "y": 15}
    )
    arrastada = [*antes[1:], antes[0]]
    assert _perguntas(pagina) == arrastada

    subir = itens.nth(2).get_by_role("button", name=re.compile("^Subir"))
    subir.focus()
    pagina.keyboard.press("Enter")
    # O foco acompanha a passagem: apertar de novo leva a mesma até o topo.
    pagina.keyboard.press("Enter")
    assert _perguntas(pagina) == antes
    expect(itens.nth(0).get_by_role("button", name=re.compile("^Descer"))).to_be_focused()

    pergunta = f"{antes[0]}?"
    itens.nth(0).get_by_role("textbox").fill(pergunta)
    # Sai antes da gravação sozinha: a saída espera por ela.
    pagina.get_by_role("link", name="Voltar para Temas").click()
    expect(pagina).to_have_url(re.compile(f"/temas\\?tema={TEMA}$"))
    pagina.get_by_role("link", name="Continuar o vídeo").click()
    expect(itens).to_have_count(3)
    assert _perguntas(pagina) == [pergunta, *antes[1:]]
    assert erros == []


def test_as_sondas_enxergam_o_defeito(pagina: Page) -> None:
    """Sonda que não acusa nada passaria em qualquer tela: aqui o defeito é montado à mão."""
    pagina.set_content(
        "<div style='height:100px;overflow:auto'><div style='height:300px;overflow:auto'>"
        "<p style='height:900px'>texto</p></div></div>"
        "<div role=menu style='position:fixed;top:calc(100vh - 30px)'>"
        "<button role=menuitem style='display:block;height:30px'>À vista</button>"
        "<button role=menuitem style='display:block;height:30px'>Cortado</button></div>"
    )

    assert len(rolagem_indevida(pagina)) == 1
    assert itens_fora_de_alcance(pagina) == ["Cortado"]


def test_a_sonda_do_menu_acusa_a_tela_que_ele_deslocou(pagina: Page) -> None:
    pagina.set_content(
        "<div style='height:200px;overflow:hidden;position:relative'><p>tela</p>"
        "<div role=menu style='position:absolute;top:400px'>"
        "<button role=menuitem>Primeiro</button></div></div>"
    )
    pagina.locator("[role=menuitem]").focus()

    assert "deslocou a tela" in itens_fora_de_alcance(pagina)[0]


def test_fechar_o_aviso_de_erro_nao_fecha_o_dialogo_que_falhou(pagina: Page) -> None:
    pagina.route(
        "**/api/channels",
        lambda r: (
            r.fulfill(status=500, json={"detail": "Não deu para criar o canal."})
            if r.request.method == "POST"
            else r.continue_()
        ),
    )
    _abrir(pagina, TELAS["configuracoes"])
    pagina.get_by_role("button", name="Novo canal").click()
    dialogo = pagina.get_by_role("dialog", name="Novo canal")
    for campo in dialogo.get_by_role("textbox").all():
        campo.fill("canal-novo")
    dialogo.locator("button[type=submit]").click()

    pagina.get_by_label("Fechar aviso").click()

    expect(pagina.get_by_label("Fechar aviso")).to_have_count(0)
    expect(pagina.get_by_role("dialog")).to_have_count(1)
    expect(dialogo).to_be_visible()


@pytest.mark.parametrize("tela", ["editor", "pos"])
def test_a_falha_do_bruto_diz_de_qual_corte_e(pagina: Page, tela: str) -> None:
    """O aviso fica na tela e segue o operador para o corte seguinte."""
    pagina.route(
        f"**/api/export/corte/{FIRE}/cortar/status",
        lambda r: r.fulfill(json={**r.fetch().json(), "status": "erro: sem espaço"}),
    )
    _abrir(pagina, TELAS[tela])

    expect(pagina.get_by_role("alert").filter(has_text="Geração de bruto falhou")).to_contain_text(
        re.compile(r"Corte #\d+\.")
    )
