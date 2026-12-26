"""Mixin de estado/fila e orquestração em lote do ExportService.

Extraído de `export` (E-006). Guarda os acessores de estado por corte, os
disparos em lote (cortar todos, gerar brutos, processar, upload YouTube) e a
fila de upload com controle de cota. Todos os métodos resolvem irmãos via
`cls.` — a classe final `ExportService` recompõe os mixins e detém o estado.
"""

import asyncio
from pathlib import Path

from app.core.channel_paths import active_channel_root
from app.core.logging import operational_error, operational_info
from app.domain.publicacao.conta_do_destino import CANAL_TROCADO
from app.domain.publicacao.trava_de_capa import SemCapa
from app.services import agenda_youtube_em_voo
from app.services.linha_do_tempo import cronometrar_envio_ao_youtube
from app.services.tasks import fire_and_forget

# D-364: o render final em lote roda SEQUENCIAL (1 corte por vez). Cada corte
# dispara ffmpeg pesado (normalização + filtro); rodar vários em
# paralelo estoura CPU/RAM da máquina do editor. A fila (`_fila_processamento`)
# continua mostrando o progresso — só um fica "processando" de cada vez.


class _ExportBulkQueueMixin:
    # Por projeto e corte: por que o upload não saiu, ou o que faltou no que saiu.
    _motivos_youtube: dict[str, dict[str, str]] = {}

    @classmethod
    def get_tarefa_corte_status(cls, corte_id: str) -> str:
        return cls._tarefas_corte.get(corte_id, "nao_iniciado")

    @classmethod
    def set_tarefa_corte_status(cls, corte_id: str, status: str):
        cls._tarefas_corte[corte_id] = status

    @classmethod
    def get_tarefas_corte(cls) -> dict[str, str]:
        """Cópia do mapa corte→status do gerar-bruto (D-417: fila global)."""
        return dict(cls._tarefas_corte)

    @classmethod
    def get_fila_processamento(cls) -> dict:
        return cls._fila_processamento

    @classmethod
    def get_fila_youtube(cls) -> dict:
        return cls._fila_youtube

    @classmethod
    def motivo_do_youtube(cls, projeto_id: str, corte_id: str) -> str:
        """Por que este corte está em erro na fila; vazio quando só se sabe que falhou."""
        if cls.get_fila_youtube().get(projeto_id, {}).get(corte_id) != "erro":
            return ""
        return cls._motivos_youtube.get(projeto_id, {}).get(corte_id, "")

    @classmethod
    def ressalva(cls, projeto_id: str, corte_id: str) -> str:
        """O que faltou num corte que subiu (a capa, RN-51), para vir depois do "Publicado"."""
        if cls.get_fila_youtube().get(projeto_id, {}).get(corte_id) != "concluido":
            return ""
        recado = cls._motivos_youtube.get(projeto_id, {}).get(corte_id)
        return f". {recado}" if recado else ""

    @classmethod
    def cancelar_item_processamento(cls, corte_id: str) -> bool:
        """Marca um corte da fila de pós como cancelado (D-426).

        Devolve False quando o corte não está numa fila ativa ou já chegou a um
        estado terminal — não há o que cancelar. O item que ainda espera a vez é
        PULADO por `_processar_com_sem`; o que já está processando depende do
        cancelamento dos jobs no native worker (feito por quem chamou).
        """
        for fila in cls._fila_processamento.values():
            status = fila.get(corte_id)
            if status in ("aguardando", "processando"):
                fila[corte_id] = "cancelado"
                operational_info("ExportService", f"Cancelado na fila de pós: {corte_id}")
                return True
        return False

    @classmethod
    async def bulk_upload_youtube_impl(
        cls,
        projeto_id: str,
        corte_ids: list[str],
        scheduled_dates: list[str | None],
    ):
        agenda = cls._montar_agenda_youtube(corte_ids, scheduled_dates)
        if not agenda:
            return

        cls._fila_youtube[projeto_id] = {corte_id: "aguardando" for corte_id, _ in agenda}
        cls._motivos_youtube.pop(projeto_id, None)
        # D-934: a agenda do próximo lote precisa ver estes horários antes de o
        # upload gravá-los no corte.
        for corte_id, agendado_para in agenda:
            agenda_youtube_em_voo.reservar(corte_id, agendado_para)
        fire_and_forget(
            cls._run_youtube_upload_queue(projeto_id, agenda),
            name=f"yt-upload-{projeto_id[:8]}",
        )

    @staticmethod
    def _montar_agenda_youtube(
        corte_ids: list[str],
        scheduled_dates: list[str | None],
    ) -> list[tuple[str, str | None]]:
        return [
            (corte_id, scheduled_dates[index] if index < len(scheduled_dates) else None)
            for index, corte_id in enumerate(corte_ids)
        ]

    @classmethod
    async def _run_youtube_upload_queue(
        cls,
        projeto_id: str,
        agenda: list[tuple[str, str | None]],
        cleanup_delay: float | None = 300,
    ) -> None:
        if cls._bulk_upload_sem is None:
            cls._bulk_upload_sem = asyncio.Semaphore(1)

        # RN-31: o upload lê o login do canal ativo a cada vídeo. Trocado o canal no meio do
        # lote, o que falta sairia no outro, e a conta conferida seria a dele: para aqui.
        canal = active_channel_root()
        for idx, (corte_id, scheduled_at) in enumerate(agenda):
            resultado = await cls._upload_youtube_item(projeto_id, corte_id, scheduled_at, canal)
            if resultado.get("canal_trocado"):
                cls._parar_por_troca_de_canal(projeto_id, [cid for cid, _ in agenda[idx:]])
                break
            if resultado.get("cota_excedida"):
                restantes = [cid for cid, _ in agenda[idx + 1 :]]
                cls._marcar_restantes_cota_excedida(projeto_id, restantes)
                break

        if cleanup_delay is not None:
            await asyncio.sleep(cleanup_delay)
            cls._fila_youtube.pop(projeto_id, None)
            cls._motivos_youtube.pop(projeto_id, None)

    @classmethod
    async def _upload_youtube_item(
        cls,
        projeto_id: str,
        corte_id: str,
        scheduled_at: str | None,
        canal: Path | None = None,
    ) -> dict:
        from app.services.youtube import YouTubeService

        async with cls._bulk_upload_sem:
            # Só aqui, já na vez: esperando outro lote terminar, o canal ainda pode mudar.
            if canal is not None and active_channel_root() != canal:
                return {"canal_trocado": True}
            fila = cls._fila_youtube.setdefault(projeto_id, {})
            fila[corte_id] = "enviando"
            operational_info("ExportService", f"Enviando: {corte_id} | Agendado: {scheduled_at}")
            try:
                resultado = await cronometrar_envio_ao_youtube(
                    corte_id, YouTubeService.upload_video(corte_id, scheduled_at=scheduled_at)
                )
            except SemCapa as exc:  # RN-51: a fila mostra o motivo, e o operador resolve a capa
                cls._motivos_youtube.setdefault(projeto_id, {})[corte_id] = str(exc)
                resultado = {"status": "erro", "mensagem": str(exc)}
            except Exception as exc:  # noqa: BLE001 — lote: um upload que falha não para os outros
                resultado = {"status": "erro", "mensagem": str(exc)}
            finally:
                agenda_youtube_em_voo.liberar(corte_id)

            if resultado.get("cota_excedida"):
                fila[corte_id] = "cota_excedida"
            elif resultado.get("status") == "ok":
                fila[corte_id] = "concluido"
                if resultado.get("mensagem"):
                    motivos = cls._motivos_youtube.setdefault(projeto_id, {})
                    motivos[corte_id] = resultado["mensagem"]
            else:
                fila[corte_id] = "erro"
                if resultado.get("para_o_operador"):  # RN-67: sem o motivo, ele repetiria
                    motivos = cls._motivos_youtube.setdefault(projeto_id, {})
                    motivos[corte_id] = resultado["mensagem"]
            operational_info("ExportService", f"Resultado: {corte_id}: {resultado}")
            return resultado

    @classmethod
    def _parar_por_troca_de_canal(cls, projeto_id: str, corte_ids: list[str]) -> None:
        cls._marcar_restantes(projeto_id, corte_ids, "erro")
        motivos = cls._motivos_youtube.setdefault(projeto_id, {})
        motivos.update(dict.fromkeys(corte_ids, CANAL_TROCADO))
        operational_error(
            "ExportService",
            f"O canal ativo mudou no meio do lote: {len(corte_ids)} uploads não saíram.",
        )

    @classmethod
    def _marcar_restantes(cls, projeto_id: str, corte_ids: list[str], estado: str) -> None:
        fila = cls._fila_youtube.setdefault(projeto_id, {})
        for corte_id in corte_ids:
            fila[corte_id] = estado
            agenda_youtube_em_voo.liberar(corte_id)

    @classmethod
    def _marcar_restantes_cota_excedida(cls, projeto_id: str, corte_ids: list[str]) -> None:
        """Marca cortes restantes como cota_excedida sem tentar upload."""
        cls._marcar_restantes(projeto_id, corte_ids, "cota_excedida")
        if corte_ids:
            operational_info(
                "ExportService",
                f"Cota YouTube excedida. "
                f"{len(corte_ids)} uploads restantes cancelados. "
                f"Reset ~04h Brasília.",
            )
