"""
Serviço de Análise — gera cortes via Claude e os salva no projeto
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime

from app.core.logging import operational_info
from app.database import AsyncSessionLocal
from app.domain.canal.variacao_prompt import bloco_variacao_de
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.manual_prompt import pedir_resposta_json_em_bloco_codigo
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.compartilhado.time_convert import hms_to_seg, seg_to_hms, to_seg, to_seg_estrito
from app.domain.corte.ancora_match import achatar_palavras, ancorar_intervalo
from app.domain.corte.juncao_das_analises import Proposta
from app.domain.corte.segment_calculator import normalizar_desvio as _normalizar_desvio
from app.domain.projeto.analise_aditiva import bucket_de_30s, mesclar_descartados
from app.domain.projeto.diarizacao_align import mapa_falantes_para_meta
from app.domain.projeto.transcricao_utils import motivo_transcricao_inutilizavel
from app.models import Corte, CorteSnapshot, Projeto, StatusProjeto
from app.services import depois_da_analise, juncao_das_analises, registro_da_cadeia
from app.services.canal import editorial_skills, ia_por_etapa
from app.services.ciclo_de_vida import exigir_a_live, live_a_analisar, mudar_projeto
from app.services.claude_ia import SKILL_CORTES, ClaudeIaService, _carregar_transcricao_raw
from app.services.pedidos_por_fora import como_analise
from app.services.tasks import fire_and_forget
from sqlalchemy import delete as sa_delete
from sqlalchemy import select as sa_select

# D-355: janela (em segundos) para ancorar a borda de CORTE na palavra citada.
# Ampla porque o timestamp do LLM é "de memória" e erra por dezenas de segundos;
# a busca janelada ainda evita casar frase repetida em outro ponto da live.
_JANELA_ANCORA_CORTE_SEG = 60.0

# A mensagem cabe num toast; o texto integral do descarte fica na auditoria.
_LIMITE_MOTIVO_NA_TELA = 400

logger = logging.getLogger(__name__)


def _bordas_ancoradas_do_corte(
    corte_data: dict, inicio_seg: float, fim_seg: float, palavras: list[dict]
) -> tuple[float, float]:
    """D-355: ancora as bordas do corte no tempo real da palavra quando o LLM
    fornece a citação (`inicio_texto`/`fim_texto`).

    Piloto: se `inicio_texto` faltar, usa a `frase_gancho.texto` como âncora de
    início (a skill v2 já produz o gancho verbatim). Sem citação, sem palavras
    (VTT legado) ou sem bom match → devolve o par proposto intacto (não-quebradiço).
    """
    inicio_texto = (corte_data.get("inicio_texto") or "").strip()
    fim_texto = (corte_data.get("fim_texto") or "").strip()
    if not inicio_texto:
        gancho = corte_data.get("frase_gancho")
        if isinstance(gancho, dict):
            inicio_texto = (gancho.get("texto") or "").strip()
    if not palavras or (not inicio_texto and not fim_texto):
        return inicio_seg, fim_seg
    return ancorar_intervalo(
        inicio_texto,
        fim_texto,
        inicio_seg,
        fim_seg,
        palavras,
        janela_seg=_JANELA_ANCORA_CORTE_SEG,
    )


def _snapshot_da_proposta(corte: Corte, origem: str) -> CorteSnapshot:
    """D-303: congela a proposta da IA no instante em que o corte nasce.

    Copia os campos do Corte recém-construído (ainda sem edição humana); a
    proposta não muda depois. Coalesce com defaults: atributo não setado de
    um ORM ainda não flushado vale None (ex.: justificativa no intervalo).
    D-993: o projeto vai junto; apagado o corte, o snapshot ainda diz a live.
    """
    return CorteSnapshot(
        id=str(uuid.uuid4()),
        corte_id=corte.id,
        projeto_id=corte.projeto_id,
        numero=corte.numero or 0,
        titulo_proposto=corte.titulo_proposto or "",
        tema_central=corte.tema_central or "",
        resumo=corte.resumo or "",
        justificativa=corte.justificativa or "",
        inicio_hms=corte.inicio_hms or "00:00:00",
        fim_hms=corte.fim_hms or "00:00:00",
        inicio_seg=corte.inicio_seg or 0.0,
        fim_seg=corte.fim_seg or 0.0,
        desvios=corte.desvios or "[]",
        frase_gancho_hms=corte.frase_gancho_hms or "",
        frase_gancho_texto=corte.frase_gancho_texto or "",
        contextualizacao=corte.contextualizacao or "",
        score_json=corte.score_json or "{}",
        origem_analise=origem,
    )


def _campos_v2_da_proposta(corte_data: dict) -> dict:
    """D-302: extrai os campos da proposta v2 (frase_gancho, contextualizacao,
    score) com tolerância total à ausência — skills anteriores à v2 seguem
    importando normalmente, com os campos vazios.
    """
    gancho = corte_data.get("frase_gancho")
    if not isinstance(gancho, dict):
        gancho = {}
    score = corte_data.get("score")
    return {
        "frase_gancho_hms": str(gancho.get("hms") or "").strip(),
        "frase_gancho_texto": str(gancho.get("texto") or "").strip(),
        "contextualizacao": str(corte_data.get("contextualizacao") or "").strip(),
        "score_json": json.dumps(score, ensure_ascii=False) if isinstance(score, dict) else "{}",
    }


def _com_origem_de_analise(desvio: dict, origem: str) -> dict:
    """D-302: desvio proposto pela análise interna herda o nome do PROVIDER que
    o propôs ("claude"/"gemini") — é o que o torna revisável pela 2ª passada
    (trechos-expert), o conta como IA na telemetria e deixa a tela dizer quem
    gerou. Import manual (`origem='manual'`) fica sem rótulo (o editor assume a
    proveniência ⇒ protegido de revisão), e um desvio que já traga `origem`
    própria é respeitado.
    """
    if desvio.get("origem") or origem == "manual":
        return desvio
    return {**desvio, "origem": origem}


def _ler_proposta(corte_data: dict, palavras: list[dict], origem: str) -> tuple[Proposta, str, str]:
    """A proposta da IA com as bordas ancoradas (D-355), e o HMS de cada borda."""
    bordas = [  # sem os segundos (ou com zero), vale o HMS
        to_seg(corte_data.get(f"{b}_seg")) or hms_to_seg(corte_data.get(f"{b}_hms", "00:00:00"))
        for b in ("inicio", "fim")
    ]
    inicio, fim = _bordas_ancoradas_do_corte(corte_data, bordas[0], bordas[1], palavras)
    ancorado = [inicio, fim] != bordas
    desvios = [
        _normalizar_desvio(_com_origem_de_analise(d, origem)) for d in corte_data.get("desvios", [])
    ]
    return (
        Proposta(origem, inicio, fim, corte_data.get("titulo_proposto") or "", desvios),
        seg_to_hms(inicio) if ancorado else corte_data.get("inicio_hms", "00:00:00"),
        seg_to_hms(fim) if ancorado else corte_data.get("fim_hms", "00:00:00"),
    )


class AnaliseService:
    @staticmethod
    @como_analise
    async def reanalisar(projeto_id: str) -> int:
        """Apaga os cortes e refaz a análise do zero, para quando o guia mudou; devolve quantos
        saíram. O projeto volta a `pronto` antes de a análise partir (D-703)."""
        async with AsyncSessionLocal() as db, db.begin():
            projeto = await live_a_analisar(db, projeto_id)
            if not projeto:
                raise NaoEncontrado("Projeto não encontrado")
            if not projeto.transcricao_raw:
                raise PedidoInvalido("Projeto ainda sem transcrição")
            removidos = (
                await db.execute(sa_delete(Corte).where(Corte.projeto_id == projeto_id))
            ).rowcount
            mudar_projeto(projeto, StatusProjeto.PRONTO, origem="reanalisar/refazer-transcricao")

        logger.info(f"[Reanálise] {projeto_id[:8]}: {removidos} cortes removidos; reanalisando.")
        fire_and_forget(
            AnaliseService.analisar_transcricao(projeto_id), name=f"reanalise-{projeto_id[:8]}"
        )
        await asyncio.sleep(0)  # A tarefa começa, e se marca, antes de esta marca sair.
        return removidos

    @staticmethod
    async def montar_prompt(projeto_id: str) -> dict:
        """Retorna uma lista de prompts divididos em chunks para análise manual."""
        async with AsyncSessionLocal() as db:
            projeto = await db.get(Projeto, projeto_id)
            if not projeto or not projeto.transcricao_raw:
                raise ValueError("Projeto não encontrado ou sem transcrição")

        transcricao = json.loads(projeto.transcricao_raw)
        meta = AnaliseService._meta_do_prompt(projeto, projeto.duracao_segundos or 0)

        from app.domain.projeto.chunker import fatiar_transcricao
        from app.domain.projeto.transcricao_utils import (
            dividir_segmentos_longos,
            limpar_e_ordenar_transcricao,
        )

        # Limpa e ordena para corrigir problemas de legados ou extrações out-of-order
        transcricao_limpa = limpar_e_ordenar_transcricao(transcricao)
        transcricao_granular = dividir_segmentos_longos(
            transcricao_limpa, max_duracao=4.0, max_palavras=6
        )

        # Atribui índices globais para evitar confusão entre chunks
        for idx, seg in enumerate(transcricao_granular):
            seg["global_index"] = idx

        chunks = fatiar_transcricao(
            transcricao_granular,
            chunk_tamanho_seg=2400.0,
            overlap_seg=300.0,
            min_last_chunk_seg=1200.0,
        )

        prompts = []
        for i, chunk in enumerate(chunks):
            linhas = []
            from app.domain.compartilhado.time_convert import seg_to_hms_short

            for seg in chunk:
                inicio = seg.get("inicio", seg.get("start", 0))
                inicio_hms = seg_to_hms_short(to_seg_estrito(inicio))
                texto = seg.get("texto", seg.get("text", "")).strip()
                if texto:
                    idx_global = seg.get("global_index", 0)
                    linhas.append(f"[{idx_global}] ({inicio_hms}) {texto}")

            transcricao_texto = "\n".join(linhas)

            prompt_chunk = AnaliseService._prompt_manual(
                transcricao_texto,
                meta,
                cabecalho=(
                    f"ATENÇÃO: Esta é a PARTE {i + 1} de {len(chunks)} da transcrição. "
                    "Avalie e retorne os cortes apenas deste trecho."
                ),
            )

            prompts.append(
                {
                    "parte": i + 1,
                    "total_partes": len(chunks),
                    "texto": pedir_resposta_json_em_bloco_codigo(prompt_chunk),
                }
            )

        return {
            "prompts": prompts,
            "formato_esperado": {
                "cortes": [
                    {
                        "titulo_proposto": "...",
                        "resumo": "...",
                        "tema_central": "...",
                        "inicio_hms": "HH:MM:SS",
                        "fim_hms": "HH:MM:SS",
                        "inicio_seg": 0,
                        "fim_seg": 0,
                        "desvios": [],
                    }
                ]
            },
        }

    @staticmethod
    async def montar_prompt_intervalo(
        projeto_id: str,
        inicio_seg: float,
        fim_seg: float,
        blocos: int | None = None,
    ) -> dict:
        """Gera prompts particionados apenas para o intervalo especificado.

        Usa a mesma lógica de granularização e chunking do montar_prompt,
        mas filtra a transcrição para o intervalo [inicio_seg, fim_seg].
        """
        async with AsyncSessionLocal() as db:
            projeto = await db.get(Projeto, projeto_id)
            if not projeto:
                raise ValueError("Projeto não encontrado")
            if not projeto.transcricao_raw:
                raise ValueError("Projeto ainda sem transcrição")

        transcricao_completa = json.loads(projeto.transcricao_raw)

        # Filtra segmentos que caem dentro do intervalo.
        # O campo inicio/fim pode ser float OU string HH:MM:SS.mmm dependendo
        # da fonte (json3_parser retorna HH:MM:SS, dividir_segmentos retorna float).

        transcricao_intervalo = []
        for seg in transcricao_completa:
            seg_inicio = to_seg_estrito(seg.get("inicio", seg.get("start", 0)))
            seg_fim = to_seg_estrito(seg.get("fim", seg.get("end", 0)))
            if seg_fim >= inicio_seg and seg_inicio <= fim_seg:
                transcricao_intervalo.append(seg)

        if not transcricao_intervalo:
            raise ValueError(
                f"Nenhuma transcrição encontrada no intervalo {inicio_seg}s – {fim_seg}s"
            )

        from app.domain.compartilhado.time_convert import seg_to_hms_short
        from app.domain.projeto.chunker import fatiar_transcricao
        from app.domain.projeto.transcricao_utils import (
            dividir_segmentos_longos,
            limpar_e_ordenar_transcricao,
        )

        # Limpa e ordena para corrigir problemas de legados ou extrações out-of-order
        transcricao_limpa = limpar_e_ordenar_transcricao(transcricao_intervalo)

        trans_granular = dividir_segmentos_longos(
            transcricao_limpa,
            max_duracao=4.0,
            max_palavras=6,
        )

        for idx, seg in enumerate(trans_granular):
            seg["global_index"] = idx

        if blocos:
            chunks = AnaliseService._dividir_transcricao_em_blocos(
                trans_granular,
                inicio_seg,
                fim_seg,
                blocos,
            )
        else:
            chunks = fatiar_transcricao(
                trans_granular,
                chunk_tamanho_seg=2400.0,
                overlap_seg=300.0,
                min_last_chunk_seg=1200.0,
            )

        meta = AnaliseService._meta_do_prompt(projeto, fim_seg - inicio_seg)

        prompts = []
        for i, chunk in enumerate(chunks):
            linhas = []
            for seg in chunk:
                inicio = seg.get("inicio", seg.get("start", 0))
                inicio_hms = seg_to_hms_short(to_seg_estrito(inicio))
                texto = seg.get("texto", seg.get("text", "")).strip()
                if texto:
                    idx_global = seg.get("global_index", 0)
                    linhas.append(f"[{idx_global}] ({inicio_hms}) {texto}")

            texto_chunk = "\n".join(linhas)
            parte_inicio, parte_fim = AnaliseService._limites_chunk_intervalo(
                chunk,
                inicio_seg,
                fim_seg,
                i,
                len(chunks),
            )

            cabecalho = (
                f"ATENÇÃO: Esta é a PARTE {i + 1} de {len(chunks)} "
                f"do INTERVALO SELECIONADO do vídeo. "
                f"Intervalo desta parte: {seg_to_hms_short(parte_inicio)} ate {seg_to_hms_short(parte_fim)}. "
                f"Gere os cortes apenas para esta parte."
            )

            prompt_chunk = AnaliseService._prompt_manual(texto_chunk, meta, cabecalho=cabecalho)

            prompts.append(
                {
                    "parte": i + 1,
                    "total_partes": len(chunks),
                    "texto": pedir_resposta_json_em_bloco_codigo(prompt_chunk),
                }
            )

        return {
            "prompts": prompts,
            "formato_esperado": {
                "cortes": [
                    {
                        "titulo_proposto": "...",
                        "resumo": "...",
                        "tema_central": "...",
                        "inicio_hms": "HH:MM:SS",
                        "fim_hms": "HH:MM:SS",
                        "inicio_seg": 0,
                        "fim_seg": 0,
                        "desvios": [],
                    }
                ]
            },
        }

    @staticmethod
    def _dividir_transcricao_em_blocos(
        transcricao: list[dict],
        inicio_seg: float,
        fim_seg: float,
        blocos: int,
    ) -> list[list[dict]]:
        duracao = fim_seg - inicio_seg
        tamanho_bloco = duracao / blocos
        chunks: list[list[dict]] = []

        for indice in range(blocos):
            bloco_inicio = inicio_seg + (indice * tamanho_bloco)
            bloco_fim = fim_seg if indice == blocos - 1 else bloco_inicio + tamanho_bloco
            chunk = [
                seg
                for seg in transcricao
                if to_seg_estrito(seg.get("fim", seg.get("end", 0))) >= bloco_inicio
                and to_seg_estrito(seg.get("inicio", seg.get("start", 0))) <= bloco_fim
            ]
            chunks.append(chunk)

        return chunks

    @staticmethod
    def _limites_chunk_intervalo(
        chunk: list[dict],
        inicio_seg: float,
        fim_seg: float,
        indice: int,
        total: int,
    ) -> tuple[float, float]:
        if not chunk:
            tamanho = (fim_seg - inicio_seg) / max(total, 1)
            parte_inicio = inicio_seg + indice * tamanho
            parte_fim = fim_seg if indice == total - 1 else parte_inicio + tamanho
            return parte_inicio, parte_fim

        parte_inicio = min(
            to_seg_estrito(seg.get("inicio", seg.get("start", inicio_seg))) for seg in chunk
        )
        parte_fim = max(to_seg_estrito(seg.get("fim", seg.get("end", fim_seg))) for seg in chunk)
        return max(inicio_seg, parte_inicio), min(fim_seg, parte_fim)

    @staticmethod
    async def _palavras_word_level(db, projeto_id: str) -> list[dict]:
        """D-355: lista achatada e ordenada das palavras word-level (D-337) do
        projeto, fonte da âncora verbatim. Vazia quando o projeto não tem
        `transcricao_raw` ou ela é legado sem `palavras` (âncora vira no-op)."""
        projeto = await db.get(Projeto, projeto_id)
        raw = getattr(projeto, "transcricao_raw", None) if projeto else None
        if not isinstance(raw, str) or not raw:
            return []
        try:
            transcricao = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
        return achatar_palavras(transcricao if isinstance(transcricao, list) else [])

    @staticmethod
    async def importar_resultado(
        projeto_id: str,
        cortes_data: list,
        descartados: list | None = None,
        origem: str = "claude",
    ) -> list[str]:
        """Salva cortes vindos de IA externa com a mesma lógica do analisar_transcricao.

        I-034: além dos cortes, persiste `descartados` (blocos NÃO_RECOMENDADOS
        que a IA decidiu não virar corte) em `projetos.descartados_analise`,
        e a `justificativa` editorial em cada corte. Ambos são audit trail.

        D-303: cada corte criado aqui ganha um `CorteSnapshot` imutável com a
        proposta original da IA. `origem` registra a proveniência da análise;
        o default é "claude" porque o único caller que não passa o parâmetro é
        o pipeline interno (ClaudeIaService) — os endpoints de import manual
        passam "manual" explicitamente.

        D-302: os campos v2 da proposta (frase_gancho, contextualizacao, score)
        são persistidos quando presentes e tolerados quando ausentes (skills
        anteriores à v2). Desvios de análise `origem="claude"` recebem esse
        rótulo de origem — pré-requisito do merge revisável da 2ª passada.

        Devolve os ids dos cortes criados, na ordem da proposta (D-976).
        """
        async with AsyncSessionLocal() as db:
            # Continua a numeração a partir do MAIOR número já usado — robusto a
            # buracos quando o editor apaga cortes do meio (D-298: a análise via
            # Claude passou a ser aditiva, então esse é o caso comum).
            from app.models import Corte
            from sqlalchemy import func, select

            stmt = select(func.max(Corte.numero)).where(Corte.projeto_id == projeto_id)
            result = await db.execute(stmt)
            ultimo_numero = result.scalar() or 0

            # D-355: palavras word-level do projeto (fonte da âncora verbatim).
            # Carregadas UMA vez; vazias em projeto sem timing (VTT) → âncora no-op.
            palavras_flat = await AnaliseService._palavras_word_level(db, projeto_id)

            criados: list[str] = []
            for i, corte_data in enumerate(cortes_data):
                proposta, inicio_hms, fim_hms = _ler_proposta(corte_data, palavras_flat, origem)

                corte = Corte(
                    id=str(uuid.uuid4()),
                    projeto_id=projeto_id,
                    numero=ultimo_numero + i + 1,
                    titulo_proposto=corte_data.get("titulo_proposto", ""),
                    resumo=corte_data.get("resumo", ""),
                    tema_central=corte_data.get("tema_central", ""),
                    justificativa=(corte_data.get("justificativa") or "").strip(),
                    inicio_hms=inicio_hms,
                    fim_hms=fim_hms,
                    inicio_seg=proposta.inicio_seg,
                    fim_seg=proposta.fim_seg,
                    desvios=json.dumps(proposta.desvios, ensure_ascii=False),
                    **_campos_v2_da_proposta(corte_data),
                )
                db.add(corte)
                criados.append(corte.id)
                db.add(_snapshot_da_proposta(corte, origem))

            projeto = await exigir_a_live(db, projeto_id)
            mudar_projeto(projeto, StatusProjeto.ANALISADO, origem="analise")
            projeto.ultima_analise_em = datetime.utcnow()
            # descartados: sobrescreve com o valor recebido (None preserva o anterior;
            # lista vazia zera). Quem quer MESCLAR com a auditoria anterior (análise
            # aditiva, D-298) passa a lista já mesclada.
            if descartados is not None:
                projeto.descartados_analise = json.dumps(descartados, ensure_ascii=False)
            await db.commit()

            # D-448: a numeração acima é só um lugar provisório na fila. Numa
            # análise aditiva (2ª passada, D-298) os cortes novos costumam cair
            # ANTES dos já existentes na live — quem decide a posição final é o
            # tempo, não a ordem de chegada.
            from app.services.corte import CorteService

            await CorteService.renumerar_por_tempo(db, projeto_id)
        return criados

    @staticmethod
    @como_analise
    async def analisar_transcricao(projeto_id: str):
        """Análise em segundo plano: a falha e o aviso da legenda sem fala (RN-47, D-1284)
        vão para o status da live, ERRO com o motivo, que é o que a tela lê."""
        try:
            ia = ia_por_etapa.escolher(ia_por_etapa.Etapa.ANALISE)
            resultado = await AnaliseService.analisar_via_claude(projeto_id, provider=ia)
            # RN-61: a baixa sai em outra sessão porque a análise já fechou a dela.
            async with AsyncSessionLocal() as db:
                await registro_da_cadeia.dar_baixa(db, projeto_id, ia)
            motivo = (resultado or {}).get("aviso_transcricao")
        except Exception as e:  # noqa: BLE001 — tarefa de fundo: a falha vai para o status do projeto
            motivo = str(e)
            logger.warning("[Reanálise] falhou na live %s: %s", projeto_id[:8], motivo)
        if motivo:
            async with AsyncSessionLocal() as db:
                projeto = await db.get(Projeto, projeto_id)
                if projeto:
                    mudar_projeto(projeto, StatusProjeto.ERRO, origem="analise")
                    projeto.erro_msg = motivo
                    await db.commit()

    @staticmethod
    @como_analise
    async def analisar_intervalo(projeto_id: str, inicio_seg: float, fim_seg: float):
        """
        Analisa apenas um intervalo de tempo da transcrição e adiciona os cortes
        retornados ao projeto, sem alterar os cortes já existentes.
        """
        async with AsyncSessionLocal() as db:
            projeto = await db.get(Projeto, projeto_id)
            if not projeto or not projeto.transcricao_raw:
                raise ValueError("Projeto não encontrado ou sem transcrição")

            # Conta cortes existentes para numerar corretamente os novos
            result = await db.execute(
                sa_select(Corte).where(Corte.projeto_id == projeto_id).order_by(Corte.numero)
            )
            proximo_numero = max((c.numero for c in result.scalars()), default=0) + 1

        transcricao_completa = json.loads(projeto.transcricao_raw)
        transcricao_intervalo = [
            seg
            for seg in transcricao_completa
            if hms_to_seg(seg.get("inicio", "0")) >= inicio_seg
            and hms_to_seg(seg.get("fim", "0")) <= fim_seg
        ]

        if not transcricao_intervalo:
            raise ValueError(
                f"Nenhuma transcrição encontrada no intervalo {inicio_seg}s – {fim_seg}s"
            )

        operational_info(
            "AnalisarIntervalo",
            f"{len(transcricao_intervalo)} segmentos no intervalo {inicio_seg}s-{fim_seg}s",
        )

        # D-299: mesma injeção de rótulo [CANAL]/[OUTRO] que a análise completa
        # (D-286) já faz — aqui sempre que o projeto estiver diarizado, sem
        # toggle (a análise de intervalo não expõe `usar_diarizacao`).
        meta = {
            "titulo_live": projeto.titulo_live or "",
            "youtube_url": projeto.youtube_url or "",
            "duracao_segundos": projeto.duracao_segundos or 0,
            "falantes_map": mapa_falantes_para_meta(projeto.falantes_map),
        }
        ia = ia_por_etapa.escolher(ia_por_etapa.Etapa.ANALISE)
        payload = await ClaudeIaService.gerar_cortes(transcricao_intervalo, meta, ia)
        if not (cortes_data := payload.get("cortes", [])):
            raise ValueError("A IA não retornou cortes para o intervalo informado")

        # D-355: palavras word-level do intervalo já carregado (fonte da âncora).
        palavras_flat = achatar_palavras(transcricao_completa)

        # Salva novos cortes sem remover os existentes
        async with AsyncSessionLocal() as db:
            for i, corte_data in enumerate(cortes_data):
                desvios_normalizados = [
                    _normalizar_desvio(_com_origem_de_analise(d, ia))
                    for d in corte_data.get("desvios", [])
                ]

                # Computa inicio_seg/fim_seg a partir de HMS se não fornecidos
                inicio_seg = corte_data.get("inicio_seg")
                if inicio_seg is None or to_seg_estrito(inicio_seg or 0.0) == 0.0:
                    inicio_seg = hms_to_seg(corte_data.get("inicio_hms", "00:00:00"))
                else:
                    inicio_seg = to_seg_estrito(inicio_seg)

                fim_seg = corte_data.get("fim_seg")
                if fim_seg is None or to_seg_estrito(fim_seg or 0.0) == 0.0:
                    fim_seg = hms_to_seg(corte_data.get("fim_hms", "00:00:00"))
                else:
                    fim_seg = to_seg_estrito(fim_seg)

                # D-355: ancora as bordas na palavra citada, se houver citação.
                inicio_ancorado, fim_ancorado = _bordas_ancoradas_do_corte(
                    corte_data, inicio_seg, fim_seg, palavras_flat
                )
                ancorado = inicio_ancorado != inicio_seg or fim_ancorado != fim_seg
                inicio_seg, fim_seg = inicio_ancorado, fim_ancorado
                inicio_hms = (
                    seg_to_hms(inicio_seg) if ancorado else corte_data.get("inicio_hms", "00:00:00")
                )
                fim_hms = seg_to_hms(fim_seg) if ancorado else corte_data.get("fim_hms", "00:00:00")

                corte = Corte(
                    id=str(uuid.uuid4()),
                    projeto_id=projeto_id,
                    numero=proximo_numero + i,
                    titulo_proposto=corte_data.get("titulo_proposto", ""),
                    resumo=corte_data.get("resumo", ""),
                    tema_central=corte_data.get("tema_central", ""),
                    inicio_hms=inicio_hms,
                    fim_hms=fim_hms,
                    inicio_seg=inicio_seg,
                    fim_seg=fim_seg,
                    desvios=json.dumps(desvios_normalizados, ensure_ascii=False),
                    **_campos_v2_da_proposta(corte_data),
                )
                db.add(corte)
                # D-303: intervalo também é proposta de IA — congela.
                db.add(_snapshot_da_proposta(corte, origem=ia))
            # Removida enquanto a IA respondia, a live deixaria os cortes sem dono.
            await exigir_a_live(db, projeto_id)
            await db.commit()

        operational_info(
            "AnalisarIntervalo",
            f"{len(cortes_data)} novos cortes adicionados (a partir do #{proximo_numero})",
        )
        return {"novos_cortes": len(cortes_data), "primeiro_numero": proximo_numero}

    @staticmethod
    def _meta_do_prompt(projeto: Projeto, duracao_seg: float) -> dict:
        return {
            "titulo_live": projeto.titulo_live or "",
            "youtube_url": projeto.youtube_url or "",
            "duracao_segundos": int(duracao_seg),
        }

    @staticmethod
    def _prompt_manual(texto_transcricao: str, meta: dict, *, cabecalho: str) -> str:
        """D-631: o modo manual usa a MESMA receita da análise automática (skill
        `cortador-expert` + scaffold `cortes` do canal). Antes era um prompt fixo
        no código, com a persona de um canal e divergente do que o canal editou."""
        skill = editorial_skills.resolver_skill(SKILL_CORTES)
        prompt = ClaudeIaService.montar_prompt_de_cortes(
            texto_transcricao, meta, cabecalho=cabecalho, variacao=bloco_variacao_de(skill.lentes)
        )
        # A expertise da skill, que no CLI entra como system prompt, vem antes do
        # scaffold num texto só — o JSON devolvido segue o que `importar_resultado` lê.
        expertise = (skill.corpo or "").strip()
        return f"{expertise}\n\n{prompt}" if expertise else prompt

    @staticmethod
    async def analisar_via_claude(
        projeto_id: str,
        *,
        encadear_transcricao: bool = True,
        usar_diarizacao: bool = True,
        provider: ProviderIA | None = None,
    ) -> dict:
        """Analisa a transcrição e ADICIONA os cortes gerados aos do projeto, encadeando
        (opcional) o refazer-transcrição.

        D-298 — modo aditivo: a análise nunca apaga cortes; tirar um corte é
        riscar, gesto do editor (D-1088). Os cortes novos seguem a numeração a partir do maior
        número já usado, e um corte novo cujo início cai no mesmo bucket de 30s
        de um corte JÁ EXISTENTE é pulado — evita inundar a live com
        quase-duplicatas quando o projeto é reanalisado. RN-53: o que se sobrepõe a um
        corte da OUTRA IA entra nele, em vez de criar outro. Os `descartados` são
        MESCLADOS com a auditoria anterior (dedup por `tema`), não sobrescritos.
        A skill `cortador-expert` carrega toda a expertise editorial.

        D-286: quando `usar_diarizacao` e o projeto já foi diarizado, injeta o
        rótulo de falante ([CANAL]/[OUTRO]) na transcrição enviada à IA. Sem
        diarização (ou com o toggle desligado) o prompt sai idêntico ao de antes.
        """
        # RN-89: sem pedido, a preferida da etapa; quem quer as duas é a cadeia (RN-61).
        provider = ia_por_etapa.escolher(ia_por_etapa.Etapa.ANALISE, provider)
        async with AsyncSessionLocal() as db:
            projeto = await db.get(Projeto, projeto_id)
            if not projeto:
                raise ValueError("Projeto não encontrado")
            if not projeto.transcricao_raw:
                raise ValueError(
                    "Este projeto não tem transcrição gravada. Use 'Refazer transcrição' "
                    "para baixar as legendas do YouTube e então rode a análise."
                )

            transcricao = _carregar_transcricao_raw(projeto.transcricao_raw, projeto_id)
            # D-445: recusar ANTES da chamada paga. Sem esta guarda, uma
            # transcrição que existe mas não tem fala (placeholder de legenda
            # indisponível, dado truncado) só era rejeitada pelo próprio modelo
            # — ~20s e ~US$0,10 de Opus para devolver "não retornou cortes",
            # que não diz ao operador o que fazer.
            motivo = motivo_transcricao_inutilizavel(
                transcricao if isinstance(transcricao, list) else [],
                duracao_video_seg=projeto.duracao_segundos or 0,
            )
            if motivo:
                raise ValueError(motivo)

            meta = {
                "projeto_id": projeto_id,  # D-353: contexto p/ telemetria da geração
                "titulo_live": projeto.titulo_live or "",
                "youtube_url": projeto.youtube_url or "",
                "duracao_segundos": projeto.duracao_segundos or 0,
                "falantes_map": mapa_falantes_para_meta(projeto.falantes_map)
                if usar_diarizacao
                else None,
            }
            status_anterior = projeto.status
            mudar_projeto(projeto, StatusProjeto.ANALISANDO, origem="claude-ia")
            await db.commit()

        try:
            # Gera PRIMEIRO; só persiste depois de ter o resultado. Assim uma
            # falha (ou reload que mate a task) NUNCA deixa o projeto sem cortes.
            payload = await ClaudeIaService.gerar_cortes(transcricao, meta, provider)
            descartados = payload.get("descartados", [])
            if not (cortes_data := payload.get("cortes", [])):
                raise ValueError(AnaliseService._motivo_de_zero_cortes(descartados))

            # Modo aditivo (D-298): lê os cortes e a auditoria que já existem
            # para pular quase-duplicatas e mesclar os descartados — sem apagar.
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    sa_select(Corte.inicio_seg).where(Corte.projeto_id == projeto_id)
                )
                buckets_existentes = {bucket_de_30s(row[0]) for row in result.all()}
                projeto = await db.get(Projeto, projeto_id)
                descartados_anteriores = (
                    json.loads(projeto.descartados_analise or "[]") if projeto else []
                )

                palavras = achatar_palavras(transcricao if isinstance(transcricao, list) else [])
                propostas = [_ler_proposta(c, palavras, provider)[0] for c in cortes_data]
                juncao = await juncao_das_analises.juntar(db, projeto_id, propostas, provider)
                await db.commit()
            await juncao_das_analises.sincronizar_os_juntados(juncao)

            cortes_novos, pulados = AnaliseService._filtrar_cortes_em_buckets(
                juncao.restantes(cortes_data), buckets_existentes
            )
            descartados_mesclados = mesclar_descartados(descartados_anteriores, descartados)

            # importar_resultado numera a partir do maior número já usado, então
            # os cortes existentes ficam preservados e os novos seguem a sequência.
            criados = await AnaliseService.importar_resultado(
                projeto_id,
                cortes_novos,
                descartados=descartados_mesclados,
                origem=provider,
            )

            refazer = AnaliseService._refazer_transcricao if encadear_transcricao else None
            aviso = await depois_da_analise.encadear_trechos(
                projeto_id, [*(criados or []), *juncao.alargados], provider, refazer
            )

            logger.info(
                "[ClaudeIA] Projeto %s analisado via Claude (aditivo): +%d cortes, "
                "%d pulados (bucket já existente), %d descartados",
                projeto_id[:8],
                len(cortes_novos),
                pulados,
                len(descartados_mesclados),
            )
            return {
                "total_cortes": len(cortes_novos),
                "pulados_existentes": pulados,
                "total_descartados": len(descartados_mesclados),
                **({"juntados": len(juncao.absorvidas)} if juncao.absorvidas else {}),
                **({"aviso_transcricao": aviso} if aviso else {}),  # RN-47 (D-1284)
            }

        except Exception:  # noqa: BLE001 — restaura status e propaga (endpoint mostra o erro)
            await AnaliseService._restaurar_status(projeto_id, status_anterior)
            raise

    @staticmethod
    def _motivo_de_zero_cortes(descartados: list) -> str:
        """Monta a mensagem de erro de uma análise que não propôs nada.

        Quando o modelo descarta tudo, ele escreve o porquê em `descartados` —
        e esse texto era jogado fora junto com a resposta, sobrando um "não
        retornou cortes" mudo na tela (D-445). Aqui a explicação dele vira a
        mensagem, que é a única que sabe se o problema foi o material ou a
        régua editorial.
        """
        motivo = next(
            (str(d.get("motivo", "")).strip() for d in descartados or [] if d.get("motivo")),
            "",
        )
        if not motivo:
            return (
                "A IA não propôs nenhum corte para esta live e não registrou o motivo. "
                "Confira se a transcrição tem fala de verdade antes de tentar de novo."
            )
        if len(motivo) > _LIMITE_MOTIVO_NA_TELA:
            motivo = motivo[:_LIMITE_MOTIVO_NA_TELA].rstrip() + "…"
        return f"A IA não propôs nenhum corte. Motivo que ela registrou: {motivo}"

    @staticmethod
    def _filtrar_cortes_em_buckets(cortes: list, buckets_existentes: set[int]) -> tuple[list, int]:
        """Descarta os cortes cujo início cai no bucket de 30s de um corte JÁ
        EXISTENTE do projeto (evita inundar a live com quase-duplicatas numa
        reanálise). Retorna (cortes_a_importar, quantidade_pulada)."""
        novos: list = []
        pulados = 0
        for corte in cortes:
            if bucket_de_30s(corte.get("inicio_seg")) in buckets_existentes:
                pulados += 1
                continue
            novos.append(corte)
        return novos, pulados

    @staticmethod
    async def _refazer_transcricao(projeto_id: str) -> bool:
        """Replica o fluxo do botão 'Refazer transcrição' (em `depois_da_analise`)."""
        return await depois_da_analise.refazer_transcricao_dos_cortes(projeto_id)

    @staticmethod
    async def _restaurar_status(projeto_id: str, status) -> None:
        """Restaura o status anterior do projeto (usado quando a análise falha,
        para não deixar o projeto preso em ANALISANDO nem perder os cortes)."""
        async with AsyncSessionLocal() as db:
            projeto = await db.get(Projeto, projeto_id)
            if projeto:
                mudar_projeto(projeto, status, origem="claude-ia: restaurar anterior")
                await db.commit()
