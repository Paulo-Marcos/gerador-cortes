"""Helpers do router de cortes: conversão HMS, serialização de Corte e limpeza
pós-sincronização.

Extraído de `cortes` (E-006). Funções sem dependência do objeto `router`.
`_corte_to_dict` monta o payload da API a partir do ORM `Corte` (decodifica
campos JSON, mede duração via ffprobe quando ausente). Re-exportadas pela
fachada `app.routers.cortes`.

NOTA: os helpers do cluster `pipeline-status` (`_pipeline_paths`,
`_grade_aproveitavel`, etc.) e `_corte_ja_gerou_bruto` permanecem no módulo do router
porque seus testes fazem monkeypatch em `cortes.projetos_dir`/`_corte_ja_gerou_bruto`.
"""

import json
import logging
import subprocess
from dataclasses import asdict
from functools import lru_cache

from app.core.channel_paths import projetos_dir, resolver_do_projeto
from app.domain.compartilhado.time_convert import hms_to_seg
from app.domain.corte.alerta_conferir import alertas_gravados
from app.domain.corte.corte_mapper import normalizar_cenas_remotion_payload, score_do_corte
from app.domain.corte.desvio_categoria import classificar_desvio
from app.domain.corte.motivo_apagado import ler_motivos_gravados
from app.domain.corte.riscados import riscados_gravados, trechos_da_ultima_rodada
from app.domain.corte.rodada_vazia import provedores_sem_trechos
from app.domain.corte.sincronia_por_parte import ler_partes
from app.domain.projeto.entidades_da_legenda import decodificar_entidades_da_legenda
from app.models import Corte
from app.services.bruto_do_corte import reservar_cenas_do_operador
from app.services.regioes_do_bruto import ler_aviso
from fastapi import HTTPException
from sqlalchemy import inspect

# O ffprobe da duração só lê o cabeçalho do arquivo.
_TIMEOUT_DO_FFPROBE_S = 10

logger = logging.getLogger(__name__)


@lru_cache(maxsize=512)
def _medir_duracao(caminho: str, _versao: tuple[int, int]) -> float:
    """A duração do arquivo, medida uma vez por versão dele (D-1341).

    A falha levanta erro, e por isso não fica guardada: a próxima resposta tenta de novo.
    """
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration"]
    result = subprocess.run(
        [*cmd, "-of", "default=noprint_wrappers=1:nokey=1", caminho],
        capture_output=True,
        text=True,
        timeout=_TIMEOUT_DO_FFPROBE_S,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe rc={result.returncode}: {result.stderr[-200:]}")
    return float(result.stdout.strip())


async def com_a_marca_das_cenas(corte_id: str):
    """Segura a marca das cenas durante a rota (D-1049): a recusa vai ao tratador global."""
    with reservar_cenas_do_operador(corte_id):
        yield


def _hms_to_seg(hms: str) -> float:
    """HH:MM:SS -> segundos, pelo conversor do domínio (D-654).

    Havia aqui uma segunda implementação que, diante de um tempo estranho,
    devolvia 0.0 em SILÊNCIO: dividir um corte em "12:34x" cortaria no começo do
    vídeo, sem uma linha de log para explicar. Agora o tempo inválido vira 400 —
    o operador lê o motivo e corrige, em vez de ver um corte no lugar errado.

    A troca foi conferida contra os dados reais: 78.981 tempos gravados nos
    bancos de DEV e de PROD, zero divergências entre as duas implementações.
    """
    try:
        return hms_to_seg(hms)
    except (ValueError, TypeError, AttributeError) as erro:
        raise HTTPException(
            status_code=400, detail=f"Tempo inválido: {hms!r}. Use HH:MM:SS."
        ) from erro


def _lista_json(corte: Corte, coluna: str) -> list:
    """Uma coluna de lista JSON do corte; vazia, ausente ou ilegível vira []."""
    try:
        return json.loads(getattr(corte, coluna, None) or "[]")
    except (ValueError, TypeError):
        return []


def _decodificar_linhas(corte: Corte, coluna: str) -> list:
    """D-1083: a transcrição do corte com as entidades HTML do VTT decodificadas.

    O que foi gravado antes da correção do parser sai limpo na leitura, sem regravar.
    """
    linhas = json.loads(getattr(corte, coluna) or "[]")
    for linha in linhas:
        if isinstance(linha, dict) and isinstance(linha.get("texto"), str):
            linha["texto"] = decodificar_entidades_da_legenda(linha["texto"])
    return linhas


def _origem_da_analise(corte: Corte) -> str | None:
    """D-988: quem propôs o corte; None no corte criado na mão (sem snapshot).

    Lê só o snapshot que já veio carregado (`selectin`). Criar e dividir devolvem
    o corte que acabaram de gravar, sem reler: tocar a relação ali dispararia um
    lazy load fora do contexto assíncrono (MissingGreenlet). Esse corte nasceu
    agora, sem proposta de IA, então None é a resposta certa.
    """
    snapshot = inspect(corte).attrs.snapshot.loaded_value
    return getattr(snapshot, "origem_analise", None)


def _ler_motivo_do_riscado(corte: Corte) -> list[str]:
    """D-1092: por que o corte foi riscado, os slugs gravados no snapshot (D-1088).

    O corte feito na mão não tem snapshot e fica sem motivo. Lê só o que já veio
    carregado, pela mesma razão de `_origem_da_analise`.
    """
    snapshot = inspect(corte).attrs.snapshot.loaded_value
    if getattr(snapshot, "apagado_em", None) is None:
        return []
    return ler_motivos_gravados(getattr(snapshot, "motivo_apagado", ""))


def _trechos_do_corte(corte) -> dict:
    """RN-36: o que sai, o que foi riscado e o que desfazer leva; RN-50: quem voltou vazio."""
    desvios = [classificar_desvio(x) for x in json.loads(corte.desvios or "[]")]
    return {
        "desvios": desvios,
        "desvios_riscados": [
            classificar_desvio(x) for x in riscados_gravados(corte.desvios_riscados)
        ],
        "trechos_da_ultima_rodada": trechos_da_ultima_rodada(desvios),
        "provedores_sem_trechos": provedores_sem_trechos(
            _lista_json(corte, "trechos_geracoes_log"),
            (corte.fim_seg or 0) - (corte.inicio_seg or 0),
        ),
    }


def _ler_layout_youtube(corte: Corte) -> dict:
    """O layout do YouTube do corte: o JSON gravado, o dict já lido ou {}.

    Saiu do `_corte_to_dict` (D-1092), que estava no teto de instruções da D-772.
    """
    layout_val = getattr(corte, "layout_youtube", None)
    if isinstance(layout_val, str) and layout_val.strip():
        return json.loads(layout_val)
    if isinstance(layout_val, dict):
        return layout_val
    return {}


def _corte_to_dict(corte: Corte) -> dict:
    # WHY: itera por __table__.columns — colunas novas (ex.: I-034 `justificativa`)
    # entram automaticamente no payload. Só ajustamos abaixo campos JSON-encoded.
    # D-1040: `sincronia_falhou` não é coluna (vale só na instância da requisição).
    d = {c: getattr(corte, c) for c in (*corte.__table__.columns.keys(), "sincronia_falhou")}
    # D-422: classifica no caminho de LEITURA, não só na geração — assim os cortes
    # analisados antes da categoria existir também chegam badgeados ao editor, sem
    # migrar banco e sem replicar a tabela de inferência no frontend. Este é o
    # único ponto de serialização de corte da API, então cobre todas as rotas.
    d.update(_trechos_do_corte(corte))
    d["alertas_conferir"] = alertas_gravados(corte.alertas_conferir)
    # D-314: `score_json` (proposta v2, D-302) é ranking relativo entre os cortes
    # da mesma análise — {hook, flow, value, total}. Sai parseado como objeto no
    # campo `score` para o editor priorizar qual corte tratar primeiro. Corte
    # antigo/manual (anterior à v2 ou sem análise) → {} — o front não exibe badge.
    # frase_gancho_hms/frase_gancho_texto/contextualizacao já saem como strings
    # pela iteração de colunas acima (default "" nos cortes legados).
    d["score"] = score_do_corte(getattr(corte, "score_json", None))
    # D-713: o Fire é coluna do corte agora; a API sempre o entregou booleano.
    d["is_fire"] = bool(getattr(corte, "is_fire", False))
    d["origem_analise"] = _origem_da_analise(corte)
    d["sugestoes_ia"] = _lista_json(corte, "sugestoes_ia")
    d["motivo_riscado"] = _ler_motivo_do_riscado(corte)
    d["transcricao_corte"] = _decodificar_linhas(corte, "transcricao_corte")
    d["transcricao_final"] = _decodificar_linhas(corte, "transcricao_final")
    d["transcricao_final_texto"] = corte.transcricao_final_texto or ""
    d["cenas_remotion"] = normalizar_cenas_remotion_payload(
        json.loads(corte.cenas_remotion or "[]")
    )
    d["layout_youtube"] = _ler_layout_youtube(corte)
    d["aviso_das_regioes"] = ler_aviso(getattr(corte, "layout_na_live", None))
    d["cenas_validadas"] = int(getattr(corte, "cenas_validadas", 0) or 0)
    d["cenas_validadas_em"] = getattr(corte, "cenas_validadas_em", None)
    # F-054: lista pode estar vazia (corte ainda não rodou detecção) ou
    # ausente em cortes legados — sempre devolve [].
    d["segmentos_detectados"] = _lista_json(corte, "segmentos_detectados")
    # D-576: ordem de exibição dos blocos. Lista vazia = ordem cronológica, que
    # é o caso da esmagadora maioria dos cortes — e o que os legados devolvem.
    d["arranjo_blocos"] = _lista_json(corte, "arranjo_blocos")
    # D-334: log de invocações da skill trechos-expert (telemetria D-303).
    d["trechos_geracoes_log"] = _lista_json(corte, "trechos_geracoes_log")

    d["sincronia_por_parte"] = [
        asdict(p) for p in ler_partes(getattr(corte, "sincronia_por_parte", None))
    ]
    d["is_pos_producao"] = getattr(corte, "is_pos_producao", 0)

    # Heurística para dados legados ou renderizados antes da flag
    if not d["is_pos_producao"]:
        p_path = (
            projetos_dir() / corte.projeto_id / "cortes" / corte.id / "upload_ready" / "video.mp4"
        )
        if p_path.exists():
            d["is_pos_producao"] = 1

    # Fallback: se duracao_clip_seg ainda não foi salva (cortes legados
    # gerados antes desse campo existir) mas o arquivo existe no disco,
    # mede via ffprobe síncrono e retorna na resposta.  Resposta da API
    # passa a refletir o valor REAL sem precisar regerar o bruto.
    d["duracao_clip_seg"] = float(getattr(corte, "duracao_clip_seg", 0.0) or 0.0)
    if d["duracao_clip_seg"] <= 0 and corte.arquivo_clip_path:
        p = resolver_do_projeto(corte.arquivo_clip_path, corte.projeto_id)
        if p.exists():
            try:
                arquivo = p.stat()
                versao = (arquivo.st_mtime_ns, arquivo.st_size)
                d["duracao_clip_seg"] = _medir_duracao(str(p), versao)
            except Exception as erro:  # noqa: BLE001 — duração é acessória
                # D-654: acessória não quer dizer invisível. Sem este log, um
                # ffprobe quebrado vira "o editor não mostra a duração" e a
                # investigação começa no lugar errado.
                logger.debug("[Cortes] não consegui medir a duração de %s: %s", p.name, erro)

    return d
