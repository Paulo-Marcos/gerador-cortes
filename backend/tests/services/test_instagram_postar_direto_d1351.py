"""D-1351: a barra do Instagram passou a mostrar "Postar" direto, sem "Novo post".

MEDIDO em 29/12/2026 na janela do robô, com o erro na tela: a home estava
carregada, sem diálogo nenhum, e os ícones da barra eram Postar, Vídeo ao vivo e
Anúncio. O roteiro procurava só o "Novo post" e culpava o carregamento.
"""

import re

import pytest
from app.domain.publicacao.instagram_reels import Passo, RoteiroInterrompido
from app.services import instagram_reels

BARRA_DE_HOJE = ("Página inicial", "Pesquisa", "Postar", "Vídeo ao vivo", "Anúncio")
ITENS_DA_BARRA = ("botao_criar", "botao_novo_post", "opcao_postar")


class TelaMedida:
    """Resolve os itens da barra pelo `aria-label` que o seletor de verdade pede."""

    def __init__(self, icones):
        self.icones = set(icones)
        self.compositor_aberto = False
        self.cliques: list[str] = []

    def existe(self, alvo, *, segundos, visivel=True):
        if alvo in ITENS_DA_BARRA:
            pedidos = re.findall(r'aria-label="([^"]+)"', instagram_reels.SELETORES.get(alvo, ""))
            return bool(self.icones.intersection(pedidos))
        if alvo == "campo_do_arquivo":
            return self.compositor_aberto
        return alvo != "marca_de_login"

    def clicar(self, alvo, *, segundos):
        if alvo in ITENS_DA_BARRA:
            # Com o modal aberto a barra fica atrás dele: clicar de novo não passa.
            if self.compositor_aberto or not self.existe(alvo, segundos=0):
                raise RuntimeError(f"{alvo} nao e clicavel")
            self.compositor_aberto = True
        self.cliques.append(alvo)

    def url_atual(self):
        return "https://www.instagram.com/"

    def atributo_de(self, alvo, atributo):
        return "height: 510px; width: 287px;"

    def texto_de(self, alvo):
        return "oi"

    def abrir(self, url, *, segundos):
        pass

    def enviar_arquivo(self, alvo, caminho, *, segundos):
        pass

    def escrever(self, alvo, texto, *, segundos):
        pass

    def esperar_habilitado(self, alvo, *, segundos):
        pass


@pytest.fixture
def video(tmp_path):
    caminho = tmp_path / "short.mp4"
    caminho.write_bytes(b"video")
    return caminho


def test_postar_direto_na_barra_abre_o_compositor_com_um_clique(video):
    pagina = TelaMedida(BARRA_DE_HOJE)

    relatorio = instagram_reels.executar_roteiro(pagina, video=video, legenda="oi")

    assert "compositor" in relatorio["passos"]
    assert [c for c in pagina.cliques if c in ITENS_DA_BARRA] == ["botao_criar"]


def test_barra_sem_nenhum_dos_dois_diz_o_que_procurou(video):
    pagina = TelaMedida(("Página inicial",))

    with pytest.raises(RoteiroInterrompido) as erro:
        instagram_reels.executar_roteiro(pagina, video=video, legenda="oi")

    assert erro.value.passo is Passo.COMPOSITOR
    assert "Novo post" in erro.value.detalhe and "Postar" in erro.value.detalhe
    assert "nao carregou" not in erro.value.detalhe
