"""De onde saiu cada artefato do render: é o que deixa o "continuar" reaproveitar (RN-76).

Reaproveitar pelo arquivo "existir e abrir" entregava vídeo velho dizendo sucesso: com o
bruto regerado, a grade antiga continuava válida e o vídeo final saía com o trecho que o
operador removeu. Cada artefato guarda ao lado a identidade do que entrou nele
(`<arquivo>.origem.json`), e só é reaproveitado se ela ainda for a do corte.

A identidade é do CONTEÚDO. Qualidade, encoder e codec de máquina ficam de fora, e a cena
que só mudou de lugar não refaz o overlay: refazer um render longo à toa também é defeito.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.core.channel_paths import PALCO_DO_CORTE_NO_RENDER, projetos_dir
from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.youtube_layout import regioes_compartilhadas, resolver_layout_em_cascata
from app.infrastructure import trechos_do_bruto
from app.infrastructure.worker_queue import escrever_json_atomico
from app.models import Corte, Projeto
from app.services import palco_componentes
from app.services.app_settings import AppSettingsService
from app.services.render.pipeline_corte_fields import (
    _duracao_layout_corte,
    _find_registered_clip_raw,
    _layout_youtube_cru_do_corte,
)
from app.services.render.pipeline_overlay_chunks import (
    _OVERLAY_EXTENSIONS_LEGADAS,
    _construir_cenas_chunk_relativas,
    _localizar_overlay_existente,
)
from app.services.render.pipeline_render_config import ProjetoRenderConfig

# Os tempos vêm de contas com float: abaixo do milissegundo é ruído, não mudança.
_CASAS_DO_TEMPO = 3
# Nunca é igual a uma identidade, que é um hash.
_EM_TROCA = "em troca"


def _identidade(conteudo: Any) -> str:
    texto = json.dumps(_sem_ruido(conteudo), sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _sem_ruido(valor: Any) -> Any:
    if isinstance(valor, float):
        return round(valor, _CASAS_DO_TEMPO)
    if isinstance(valor, dict):
        return {str(chave): _sem_ruido(item) for chave, item in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sem_ruido(item) for item in valor]
    return valor


def _registro(artefato: Path) -> Path:
    return artefato.with_name(f"{artefato.name}.origem.json")


def _ler(artefato: Path) -> dict[str, Any] | None:
    """O registro do artefato, ou `None` (render de antes da RN-76, ou registro ilegível)."""
    try:
        dados = json.loads(_registro(artefato).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) and "identidade" in dados else None


def _data(arquivo: Path | None) -> float | None:
    try:
        return arquivo.stat().st_mtime if arquivo else None
    except OSError:
        return None


def _veio_antes(artefato: Path | None, insumo: Path | None) -> bool:
    """O artefato é mais velho que o insumo? Sem uma das datas, não há o que acusar."""
    do_artefato, do_insumo = _data(artefato), _data(insumo)
    return do_artefato is not None and do_insumo is not None and do_artefato < do_insumo


def _componentes_do_palco(layout: dict, duracao: float) -> dict[str, Any] | None:
    """Cabeçalho, placa e imagem do canal, só no corte que mostra o palco: mudá-los na tela
    de Canais não refaz o corte em tela cheia, que não os tem."""
    if not regioes_compartilhadas(layout, duracao):
        return None
    imagem = palco_componentes.imagem_para_servir(palco_componentes.ler())
    # A imagem trocada na tela de Canais mantém o nome do arquivo: o que muda é o conteúdo.
    digital = hashlib.sha256(imagem.read_bytes()).hexdigest() if imagem else None
    props = palco_componentes.props_para_palco()
    # O que só o PNG do short usa não refaz o corte horizontal.
    do_corte = {k: v for k, v in props.items() if k not in ("contorno_short", "eco_no_short")}
    cabecalho = {k: v for k, v in props["cabecalho"].items() if k != "posicao_short"}
    return {**do_corte, "cabecalho": cabecalho, "imagem_digital": digital}


class OrigemDoRender:
    """O que entra em cada artefato deste render, fotografado no início dele.

    No início porque o bruto pode ser regerado com o render em curso: o vídeo que sai é o
    do bruto de quando ele começou, e é esse que o registro tem de dizer.
    """

    def __init__(
        self,
        corte: Corte,
        projeto: Projeto | None,
        *,
        bruto: Path | None,
        filtro: str,
        global_padrao: str | dict | None,
        props_dos_overlays: dict,
    ) -> None:
        self._bruto = bruto
        self._props = props_dos_overlays
        self._trechos = trechos_do_bruto.ler_trechos(bruto) if bruto else None
        self._refez_algo = False
        layout = resolver_layout_em_cascata(
            _layout_youtube_cru_do_corte(corte),
            getattr(projeto, "layout_youtube_padrao", None),
            global_padrao,
        )
        duracao = _duracao_layout_corte(corte)
        self._grade = _identidade(
            {
                "bruto": bruto.name if bruto else None,
                "filtro": filtro,
                "layout": layout,
                "duracao": duracao,
                "palco": PALCO_DO_CORTE_NO_RENDER.get(),
                "componentes": _componentes_do_palco(layout, duracao),
            }
        )

    @classmethod
    def do_corte(
        cls,
        corte: Corte,
        projeto: Projeto | None,
        bruto: Path | None,
        filtro: str,
        config: ProjetoRenderConfig,
    ) -> OrigemDoRender:
        return cls(
            corte,
            projeto,
            bruto=bruto,
            filtro=filtro,
            global_padrao=AppSettingsService.get().youtube_layout_padrao_global,
            props_dos_overlays=config.overlay_props_extra(),
        )

    # ── Grade ───────────────────────────────────────────────────────────────

    def grade_atual(self, grade: Path) -> bool:
        return self._atual_ou_adotado(grade, self._grade)

    def comecar_grade(self, grade: Path) -> None:
        """Registra ANTES de gerar: se o app fechar, o worker ainda termina o arquivo, e ele
        precisa dizer de onde saiu. A grade anterior já foi apagada por quem chama."""
        self._refez_algo = True
        self._gravar(grade, self._grade)

    # ── Overlays ────────────────────────────────────────────────────────────

    def chunks_a_renderizar(
        self, chunks: list[dict], pendentes: list[dict], pasta: Path, extensao: str
    ) -> list[dict]:
        """Os pendentes mais os que existem com outra cena, já sem o arquivo antigo no lugar.

        O que falta no disco só entra se já era pendente: em "só o render final", o operador
        aceitou sair sem o overlay que não renderiza.
        """
        ids = {chunk["id"] for chunk in pendentes}
        escolhidos = [
            chunk
            for chunk in chunks
            if chunk["id"] in ids or not self._chunk_atual_ou_ausente(chunk, pasta)
        ]
        for chunk in escolhidos:
            self._comecar_chunk(chunk, pasta, extensao)
        return escolhidos

    def _chunk_atual_ou_ausente(self, chunk: dict, pasta: Path) -> bool:
        arquivo = _localizar_overlay_existente(pasta, f"chunk_{chunk['id']}")
        return arquivo is None or self._atual_ou_adotado(arquivo, self._do_chunk(chunk))

    def _comecar_chunk(self, chunk: dict, pasta: Path, extensao: str) -> None:
        self._refez_algo = True
        for conhecida in _OVERLAY_EXTENSIONS_LEGADAS:
            arquivo = pasta / f"chunk_{chunk['id']}{conhecida}"
            try:
                arquivo.unlink(missing_ok=True)
            except OSError as erro:
                # Seguir comporia o card antigo no vídeo novo: é o defeito que a RN-76 corrige.
                raise RuntimeError(
                    f"O overlay antigo {arquivo.name} está aberto em outro programa. "
                    "Feche o player ou a prévia e mande renderizar de novo."
                ) from erro
        self._gravar(pasta / f"chunk_{chunk['id']}{extensao}", self._do_chunk(chunk))

    def _do_chunk(self, chunk: dict) -> str:
        return _identidade(
            {
                "cenas": _construir_cenas_chunk_relativas(chunk["start_sec"], chunk["entries"]),
                "duracao": float(chunk["end_sec"] - chunk["start_sec"]),
                "props": self._props,
            }
        )

    # ── Vídeo final ─────────────────────────────────────────────────────────

    def final_atual(self, final: Path, grade: Path, chunks: list[dict], pasta: Path) -> bool:
        esperada = self._do_final(chunks)
        registro = _ler(final)
        if registro:
            return registro["identidade"] == esperada
        insumos = [
            self._bruto,
            grade,
            *(_localizar_overlay_existente(pasta, f"chunk_{chunk['id']}") for chunk in chunks),
        ]
        if self._refez_algo or any(_veio_antes(final, insumo) for insumo in insumos):
            return False
        self._gravar(final, esperada)
        return True

    def registrar_final(self, final: Path, chunks: list[dict], pasta: Path) -> None:
        """Só o que entrou de fato: o overlay que falhou deixa o final incompleto, e o
        próximo "continuar" o refaz quando ele renderizar."""
        usados = [c for c in chunks if _localizar_overlay_existente(pasta, f"chunk_{c['id']}")]
        self._gravar(final, self._do_final(usados))

    def _do_final(self, chunks: Sequence[dict]) -> str:
        overlays = [(self._do_chunk(c), float(c["start_sec"]), float(c["end_sec"])) for c in chunks]
        return _identidade({"grade": self._grade, "overlays": overlays})

    # ── Registro ────────────────────────────────────────────────────────────

    def _atual_ou_adotado(self, artefato: Path, esperada: str) -> bool:
        registro = _ler(artefato)
        if registro:
            return registro["identidade"] == esperada
        if _veio_antes(artefato, self._bruto):
            return False
        # De antes da RN-76 e mais novo que o bruto: vale como atual, e ganha o registro
        # para a próxima mudança ser percebida.
        if artefato.exists():
            self._gravar(artefato, esperada)
        return True

    def _gravar(self, artefato: Path, identidade: str) -> None:
        """`trechos` é o que o vídeo mostra da live. O bruto antigo é apagado na troca, e sem
        isto não há como saber depois a que fala corresponde um segundo do `video.mp4`."""
        escrever_json_atomico(
            _registro(artefato),
            {
                "identidade": identidade,
                "bruto": self._bruto.name if self._bruto else None,
                "trechos": self._trechos,
            },
        )


def comecar_troca(final: Path) -> None:
    """Antes de trocar o vídeo: até `registrar_final`, ele não é o de ninguém.

    A troca falha com o vídeo aberto num player, e o app pode cair logo depois dela. Nos dois
    casos o próximo "continuar" tem de refazer. Apagar o registro não serve: sem ele vale a
    regra das datas, e o vídeo antigo, mais novo que os insumos, passaria por atual.
    """
    # O bruto fica: se a troca falhar, é por ele que a tela avisa que o vídeo é antigo.
    escrever_json_atomico(_registro(final), {**(_ler(final) or {}), "identidade": _EM_TROCA})


def final_ficou_para_tras(corte: Corte) -> bool:
    """O `video.mp4` pronto saiu de um bruto que não é o de hoje? Só avisa, nunca bloqueia."""
    pasta = projetos_dir() / corte.projeto_id / "cortes" / corte.id
    final = pasta / "upload_ready" / "video.mp4"
    bruto = _find_registered_clip_raw(corte)
    if bruto is None or not final.exists():
        return False
    registro = _ler(final)
    if registro and "bruto" in registro:
        return registro["bruto"] != bruto.name
    # Sem registro, a grade velha denuncia o final que nasceu depois do bruto novo.
    grade = pasta / "graded" / "clip_graded.mp4"
    return _veio_antes(final, bruto) or _veio_antes(grade, bruto)


def trechos_do_final(corte: Corte) -> list[Trecho] | None:
    """Os trechos da live que o `video.mp4` pronto mostra, na ordem em que tocam.

    `None` = não se sabe: sem vídeo, render sem registro, ou troca do arquivo que não chegou
    ao fim (pode estar lá o antigo ou o novo). Quem converte tempo não supõe.
    """
    final = projetos_dir() / corte.projeto_id / "cortes" / corte.id / "upload_ready" / "video.mp4"
    registro = _ler(final) if final.exists() else None
    if registro and registro["identidade"] == _EM_TROCA:
        return None
    try:
        pares = (registro or {}).get("trechos") or []
        return [(float(inicio), float(fim)) for inicio, fim in pares] or None
    except (TypeError, ValueError):
        return None
