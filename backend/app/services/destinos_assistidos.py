"""Os destinos com o robô no volante: TikTok e Instagram Reels (D-564, D-799).

## O terceiro modo, e por que ele não é nenhum dos dois

O pacote manual entrega uma pasta e vai embora; a API sobe e acabou. Este fica
no meio, e é o que as duas plataformas permitem hoje: o robô abre o Chrome do
operador, sobe o MP4, escreve a legenda, põe a capa — e o post só existe quando
alguém aperta *Publicar*.

## Esperar ou não esperar a publicação (D-799)

Até a D-799 o destino BLOQUEAVA até o operador publicar, e isso encadeava o
lote: o item seguinte só subia depois do clique no anterior. Na prática o
operador ficava de babá, um vídeo por vez — o "tenho de fazer um por um".

Com `sem_esperar`, o destino devolve a aba pronta e a MARCA dela, e quem chama
vigia em segundo plano. A raia segue para o próximo vídeo, e o operador revisa
tudo de uma vez no fim. O medo antigo — duas abas de upload confundirem a
vigília e marcarem o vídeo errado (D-512) — acabou quando cada aba ganhou a sua
marca (D-564): a vigília procura a etiqueta, não "a aba que está em /upload".

## `publicar_sozinho`

Desligado por padrão, e ligado por lote — nunca por conta própria. Com ele o
robô também clica em *Publicar*: até esse clique tudo é reversível com um F5, e
depois dele uma legenda errada é um post público no canal. E, desde a D-799,
ele só clica com a capa confirmada (RN-26).
"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from types import ModuleType
from uuid import uuid4

from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.business_suite_reels import (
    RoteiroInterrompido as RoteiroDoBusinessSuite,
)
from app.domain.publicacao.business_suite_reels import (
    aceita_a_duracao,
    agendou,
    motivo_de_sair_na_hora,
)
from app.domain.publicacao.instagram_reels import (
    RoteiroInterrompido as RoteiroDoInstagram,
)
from app.domain.publicacao.instagram_reels import aba_ja_cumpriu, no_instagram_com
from app.domain.publicacao.publicacao import (
    ModoPublicacao,
    Plataforma,
    legenda_unica,
    segurar_sem_capa_vertical,
)
from app.domain.publicacao.tiktok_studio import (
    Passo,
    RoteiroInterrompido,
    espera_o_operador,
    marca_da_aba,
)
from app.services import abas_do_robo, janela_do_robo
from app.services.destinos_shorts import DestinoManual
from app.services.navegador_assistido import PaginaDoPlaywright, sessao_no_chrome
from app.services.nova_tentativa_do_robo import AoAbrirNaSegunda, subir_com_nova_tentativa
from app.services.publicacao_destinos import ContextoPublicacao, PacotePublicacao

# A faxina pergunta a cada aba do instagram.com se o compositor segue aberto;
# numa aba viva ele já está desenhado, então a espera é curta (D-1281).
SEGUNDOS_PARA_VER_O_COMPOSITOR = 1.0


class ConferirNaAba(RuntimeError):
    """O robô clicou em Publicar e a página não confirmou (D-894).

    Carrega a MARCA da aba, e o destino que sabe vigiá-la, porque o post pode
    ter saído: quem chama vigia aquela aba, e não "a que está em /upload" —
    num lote há várias.
    """

    def __init__(self, destino: DestinoAssistido, marca: str, orientacao: str) -> None:
        self.destino = destino
        self.marca = marca
        super().__init__(orientacao)


class DestinoAssistido(DestinoManual):
    """O que os dois robôs fazem igual: subir, passar a vez e vigiar."""

    modo = ModoPublicacao.ASSISTIDO

    def __init__(
        self,
        plataforma: Plataforma,
        *,
        publicar_sozinho: bool = False,
        ao_ficar_pronta=None,
        ao_abrir_na_segunda: AoAbrirNaSegunda | None = None,
        segundos_de_vigilia: float | None = None,
        agendamento: Agendamento | None = None,
        parar_espera: threading.Event | None = None,
        sem_esperar: bool = False,
    ) -> None:
        super().__init__(plataforma)
        self.publicar_sozinho = publicar_sozinho
        self.agendamento = agendamento
        # D-591: o lote acende isto para tirar a vigília da espera — cancelando,
        # ou porque o operador já marcou "publiquei".
        self.parar_espera = parar_espera
        # Chamado quando a aba está pronta e a bola passa para o operador. É o
        # que faz a tela dizer "sua vez" DURANTE a espera.
        self.ao_ficar_pronta = ao_ficar_pronta
        # RN-55: o navegador não abriu, e abriu na segunda tentativa. É para contar.
        self.ao_abrir_na_segunda = ao_abrir_na_segunda
        self.segundos_de_vigilia = segundos_de_vigilia
        self.sem_esperar = sem_esperar

    def _robo(self) -> ModuleType:
        """O módulo do robô: `subir_assistido`, `aguardar_publicacao`, `perfil_do_chrome`."""
        raise NotImplementedError

    async def _subir(self, pronto: dict, marca: str, publicar_sozinho: bool) -> dict:
        raise NotImplementedError

    @staticmethod
    def _legenda(pronto: dict) -> str:
        return legenda_unica(pronto.get("titulo", ""), pronto.get("descricao", ""))

    @staticmethod
    def _capa(pronto: dict) -> Path | None:
        capa = pronto.get("capa") or ""
        return Path(capa) if capa else None

    async def publicar(self, pacote: PacotePublicacao) -> dict:
        pronto = await super().publicar(pacote)

        # A marca é por ITEM, e não por lote: é ela que diz qual das abas
        # abertas é esta, e duas abas do mesmo lote precisam de nomes diferentes.
        marca = marca_da_aba(uuid4().hex[:12])
        sozinho, avisos = segurar_sem_capa_vertical(
            pronto["plataforma"], pronto.get("capa", ""), self.publicar_sozinho
        )
        try:
            relatorio = await subir_com_nova_tentativa(
                lambda: self._subir(pronto, marca, sozinho),
                ao_abrir_na_segunda=self.ao_abrir_na_segunda,
                parar=self.parar_espera,
            )
        except (RoteiroInterrompido, RoteiroDoBusinessSuite, RoteiroDoInstagram) as exc:
            if exc.passo == Passo.PUBLICAR:
                raise ConferirNaAba(self, marca, str(exc)) from exc
            raise
        relatorio = {**relatorio, "avisos": [*avisos, *relatorio.get("avisos", [])]}

        if relatorio.get("publicado"):
            return {**pronto, **relatorio, "modo": self.modo.value}

        if self.ao_ficar_pronta is not None:
            await self.ao_ficar_pronta(relatorio.get("avisos", []))

        if self.sem_esperar:
            # Quem chama vigia com a marca, em segundo plano (`aguardar`).
            return {**pronto, **relatorio, "modo": self.modo.value, "marca": marca}

        publicado = await self.aguardar(marca)
        return {**pronto, **relatorio, "modo": self.modo.value, "publicado": publicado}

    async def aguardar(self, marca: str) -> bool:
        """Vigia a aba desta marca até o operador publicar; `False` é "não sei"."""
        espera = {"segundos": self.segundos_de_vigilia} if self.segundos_de_vigilia else {}
        return await self._robo().aguardar_publicacao(
            marca=marca, parar=self.parar_espera, **espera
        )

    async def mostrar_janela(self) -> bool:
        """Traz o Chrome do robô para a tela, sem pular na frente (D-799)."""
        conexao = sessao_no_chrome(self._robo().perfil_do_chrome())
        return await asyncio.to_thread(janela_do_robo.mostrar, conexao)

    @classmethod
    async def fechar_abas(cls) -> int:
        """No fim do lote, fecha as abas que o robô deixou (D-1003); diz quantas."""
        return 0


class DestinoTikTokAssistido(DestinoAssistido):
    """O TikTok: sobe, legenda, capa e, pedido, agenda no próprio Studio (D-580)."""

    agenda_sozinho = True

    def _robo(self) -> ModuleType:
        from app.services import tiktok_studio

        return tiktok_studio

    async def _subir(self, pronto: dict, marca: str, publicar_sozinho: bool) -> dict:
        return await self._robo().subir_assistido(
            video=Path(pronto["video"]),
            legenda=self._legenda(pronto),
            capa=self._capa(pronto),
            marca=marca,
            publicar_sozinho=publicar_sozinho,
            agendamento=self.agendamento,
        )

    @classmethod
    async def fechar_abas(cls) -> int:
        """Sai tudo menos a aba que ainda espera o Publicar do operador (D-1003)."""
        from app.services import tiktok_studio

        def fica(pagina) -> bool:
            nome = PaginaDoPlaywright(pagina).nome_da_janela()
            return espera_o_operador(pagina.url, nome)

        return await asyncio.to_thread(
            abas_do_robo.fechar_abas_que_sobraram, tiktok_studio.perfil_do_chrome(), fica
        )


class DestinoInstagramReelsAssistido(DestinoAssistido):
    """O Reels: no compositor do instagram.com, ou no Business Suite quando tem data.

    Mesmo contrato do TikTok assistido, e as diferenças do instagram.com são estas:

      - o compositor é um MODAL, então não há navegação para provar que saiu.
        A vigília espera o modal fechar e procura o aviso de sucesso, porque
        fechar sozinho também é o que acontece quando alguém descarta;
      - a capa entra na etapa "Editar" do compositor (D-589), e como no TikTok
        é o único passo que reporta em vez de interromper.
    """

    # D-1010: o compositor do instagram.com nao agenda (medido em 12/09/2026), e
    # o criador de Reels do Meta Business Suite agenda. Com data, vai por la —
    # menos o Reels de 90s ou mais, que o Business Suite recusa (D-1281, RN-46).
    agenda_sozinho = True

    def __init__(self, plataforma: Plataforma = Plataforma.INSTAGRAM_REELS, **opcoes) -> None:
        super().__init__(plataforma, **opcoes)

    async def preparar(self, contexto: ContextoPublicacao) -> PacotePublicacao:
        """O Reels longo larga a data aqui, onde a duração é conhecida (RN-46).

        Daí em diante este destino sobe, vigia e mostra a janela pelo instagram.com,
        porque `_robo` segue a data. Mudar a si mesmo é seguro: cada item do lote e
        cada pedido com data recebem a sua cópia (`com_agendamento`), e o destino
        registrado nunca tem data.
        """
        pacote = await super().preparar(contexto)
        if self.agendamento and not aceita_a_duracao(contexto.duracao_seg):
            self.agendamento = None
            self.na_hora_porque = motivo_de_sair_na_hora(contexto.duracao_seg)
        return pacote

    def _robo(self) -> ModuleType:
        if self.agendamento:
            from app.services import business_suite_reels

            return business_suite_reels

        from app.services import instagram_reels

        return instagram_reels

    async def _subir(self, pronto: dict, marca: str, publicar_sozinho: bool) -> dict:
        opcoes = {"agendamento": self.agendamento} if self.agendamento else {}
        relatorio = await self._robo().subir_assistido(
            video=Path(pronto["video"]),
            legenda=self._legenda(pronto),
            capa=self._capa(pronto),
            marca=marca,
            publicar_sozinho=publicar_sozinho,
            **opcoes,
        )
        if not self.na_hora_porque:
            return relatorio
        # O motivo vai na frente dos avisos: é o que entra no "sua vez" (D-588).
        return {**relatorio, "avisos": [self.na_hora_porque, *relatorio.get("avisos", [])]}

    @classmethod
    async def fechar_abas(cls) -> int:
        """Sai a aba que agendou e a do instagram.com que já cumpriu (D-1281).

        A que ainda espera o operador fica: o compositor do Business Suite antes
        do clique final, e o do instagram.com antes do Compartilhar.
        """
        from app.services import instagram_reels

        def fica(pagina) -> bool:
            if agendou(pagina.url):
                return False
            if not no_instagram_com(pagina.url):
                return True
            aba = PaginaDoPlaywright(pagina, instagram_reels.SELETORES, escapar_apos_escrever=False)
            aberto = aba.existe("dialogo", segundos=SEGUNDOS_PARA_VER_O_COMPOSITOR)
            return not aba_ja_cumpriu(pagina.url, aba.nome_da_janela(), aberto)

        return await asyncio.to_thread(
            abas_do_robo.fechar_abas_que_sobraram, instagram_reels.perfil_do_chrome(), fica
        )
