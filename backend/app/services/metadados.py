"""
Serviço de Metadados — geração via Claude, monta descrição com créditos obrigatórios
"""

import json
import logging
import uuid
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from app.config import settings
from app.core.logging import operational_error
from app.database import AsyncSessionLocal
from app.domain.canal.variacao_prompt import bloco_variacao_de
from app.domain.compartilhado.manual_prompt import pedir_resposta_json_em_bloco_codigo
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.corte.capitulos import tempo_do_capitulo as _mmss
from app.domain.corte.hashtag_do_canal import trocar_marcador_do_canal
from app.domain.corte.metadado_corte import formatar_bloco_capitulos, so_o_que_falta
from app.domain.corte.pontos_da_fala import pedido_dos_capitulos
from app.domain.corte.reading_metadata import (
    aplicar_emojis_texto_capa,
    aplicar_prefixo_leitura_titulo,
)
from app.infrastructure.channel_config_loader import (
    PROMPT_GERAR_METADADOS,
    PROMPT_GERAR_THUMBNAIL,
    PROMPT_GERAR_THUMBNAIL_AGENTE,
    PROMPT_GERAR_THUMBNAIL_AGENTE_LIVRE,
)
from app.models import Corte, MetadadoCorte, Projeto
from app.services import capitulos_do_corte, capitulos_por_ponto, channels
from app.services.canal import capa_do_canal, editorial_scaffolds, editorial_skills, ia_por_etapa
from app.services.canal.editorial_identity import identidade_do_mascote
from app.services.claude_ia import (
    SKILL_METADADOS,
    gerar_json,
    gerar_texto,
    registrar_skill_usada,
    sem_cercas_de_codigo,
)
from app.services.creditos_da_descricao import montar_creditos
from app.services.metadados_em_geracao import reservar_ou_recusar
from app.services.pedidos_capa_chatgpt import pedir_sozinho
from app.services.tasks import fire_and_forget
from app.services.thumbnail import ThumbnailService
from sqlalchemy import select

logger = logging.getLogger(__name__)

_SKILL_THUMBNAIL = "thumbnail-prompt-expert"

# Gradê de cores da série (ciclo)
CORES_SERIE = [
    "Vermelho profundo / Carmesim",
    "Magenta / Roxo-avermelhado escuro",
    "Roxo / Violeta profundo",
    "Índigo / Azul-violeta frio",
    "Azul ciano / Azul profundo",
]


def formatar_transcricao_timestampada(segmentos: list | None, bucket_seg: float = 25.0) -> str:
    """Transcrição com marcadores `[MM:SS]` a cada ~`bucket_seg` (D-342).

    A transcrição final limpa (`transcricao_final_texto`) é texto corrido **sem
    tempo**, então a IA não conseguiria posicionar capítulos. Aqui reconstruímos
    o texto a partir de `transcricao_final` (JSON com `start` já rebaseado ao
    início do corte), inserindo um marcador de tempo a cada bloco de ~`bucket_seg`
    segundos — esqueleto suficiente para ancorar os `chapters` sem inflar o prompt
    com um timestamp por palavra. Lista vazia/inválida → `""`.

    O app não a chama mais: a fala vai em pontos numerados (`pontos_da_fala`, RN-74). Fica
    enquanto os testes dela, que são contrato, não forem liberados para sair.
    """
    if not segmentos:
        return ""
    linhas: list[str] = []
    bucket_inicio: float | None = None
    bucket_textos: list[str] = []
    for seg in segmentos:
        if not isinstance(seg, dict):
            continue
        texto = str(seg.get("texto", "")).strip()
        if not texto:
            continue
        try:
            start = float(seg.get("start"))
        except (TypeError, ValueError):
            start = bucket_inicio if bucket_inicio is not None else 0.0
        if bucket_inicio is None:
            bucket_inicio = start
        if start - bucket_inicio >= bucket_seg and bucket_textos:
            linhas.append(f"[{_mmss(bucket_inicio)}] " + " ".join(bucket_textos))
            bucket_inicio = start
            bucket_textos = []
        bucket_textos.append(texto)
    if bucket_textos and bucket_inicio is not None:
        linhas.append(f"[{_mmss(bucket_inicio)}] " + " ".join(bucket_textos))
    return "\n".join(linhas)


def formatar_bloco_hints_thumbnail(hints: str | None) -> str:
    """F-058: bloco opcional com as sugestões manuais do editor para a capa.

    Quando o editor preenche `corte.hints_thumbnail`, o texto entra no prompt
    da thumbnail como direção PRIORITÁRIA — o capista/skill deve incorporá-lo à
    própria inteligência, sem contrariar a identidade do mascote nem inventar
    fatos. Vazio retorna "" (prompt idêntico ao comportamento anterior).

    E-010: o nome do mascote vem do instance/editorial (D-220), não mais embutido
    no código; com nome="Sapo" o bloco fica idêntico ao anterior.
    """
    texto = (hints or "").strip()
    if not texto:
        return ""
    mascote = identidade_do_mascote().nome
    return (
        "\n=== SUGESTÕES DO EDITOR PARA A CAPA (PRIORIDADE — incorpore à sua "
        f"direção de arte, mantendo a identidade do {mascote} e sem inventar fatos) "
        "===\n"
        f"{texto}\n"
    )


class MetadadosService:
    @staticmethod
    async def toggle_fire(corte_id: str) -> dict:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = result.scalar_one_or_none()
            corte = await db.get(Corte, corte_id)

            if not meta:
                if not corte:
                    raise ValueError("Corte não encontrado")
                meta = MetadadoCorte(
                    id=str(uuid.uuid4()),
                    corte_id=corte_id,
                    titulo_youtube=corte.titulo_proposto,
                    descricao_youtube="",
                    # D-666: o mesmo crédito que o default do model gravava.
                    canal_credito=channels.identidade_do_canal_ativo().credito,
                )
                db.add(meta)

            # D-713: o Fire é do corte; o metadado só leva o 🔥 no título e na capa.
            corte.is_fire = not corte.is_fire

            emoji = "🔥 "
            titulo = meta.titulo_youtube or ""

            if corte.is_fire:
                if not titulo.startswith(emoji):
                    meta.titulo_youtube = emoji + titulo
            else:
                if titulo.startswith(emoji):
                    meta.titulo_youtube = titulo[len(emoji) :]

            if corte:
                meta.texto_capa = aplicar_emojis_texto_capa(
                    meta.texto_capa,
                    bool(corte.is_fire),
                    bool(corte.is_leitura),
                )

            await db.commit()
            resposta = {"is_fire": bool(corte.is_fire), "titulo_youtube": meta.titulo_youtube}

        # A moldura da capa lê o mesmo par de marcas que os emojis logo acima. Se
        # o 🔥 entrou no texto, a moldura Fire entra em volta — senão a capa diria
        # uma coisa no texto e outra na borda. Fora do `async with` porque a
        # recomposição abre a própria sessão.
        await ThumbnailService.reaplicar_moldura(corte_id)
        return resposta

    @staticmethod
    async def _obter_transcricao_final(corte_id: str) -> str:
        """Retorna a transcrição final limpa (sem desvios/silêncios) gerada pelo sincronizador."""
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                return ""
            return corte.transcricao_final_texto or ""

    @staticmethod
    async def _obter_historico_thumbnails(
        projeto_id: str, corte_id_atual: str, limite: int | None = None
    ) -> list[dict]:
        """Últimas N thumbnails geradas em QUALQUER projeto (memória global).

        WHY: rotular a memória por projeto deixava cada vídeo começar do zero —
        e o modelo voltava aos mesmos defaults. A memória global das últimas N
        capas (independente do projeto) força variação real entre vídeos do
        canal, que é o que o espectador vê na grade do YouTube.

        `limite` vem de `settings.thumbnail_anti_repeticao_janela` (fonte única;
        era um 4 hard-coded espalhado por 4 call-sites, curto demais — a mesma
        roupa voltava ao sair da janela). Passe `limite` só para sobrescrever.

        Cada item retorna o prompt completo: o parser de tags
        (`parse_variation_tags`) extrai os eixos usados; o formatador injeta
        como ELEMENTOS PROIBIDOS no meta-prompt do Claude.
        """
        n = limite if limite is not None else settings.thumbnail_anti_repeticao_janela
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(MetadadoCorte)
                .where(MetadadoCorte.corte_id != corte_id_atual)
                .where(MetadadoCorte.prompt_thumbnail.isnot(None))
                .where(MetadadoCorte.prompt_thumbnail != "")
                .order_by(MetadadoCorte.id.desc())
                .limit(n)
            )
            rows = result.scalars().all()

        return [
            {
                "texto_capa": meta.texto_capa or "",
                "prompt": meta.prompt_thumbnail or "",
            }
            for meta in rows
        ]

    @staticmethod
    def _formatar_historico_visual(historico: list[dict]) -> str:
        """Formata o histórico das últimas N capas como ELEMENTOS PROIBIDOS.

        Lê a linha `[VARIATION_TAGS]` do início de cada prompt salvo, consolida
        os eixos usados (cenário, pose, paleta, tipografia, roupa) e devolve um
        bloco pronto pra concatenar no meta-prompt. Prompts sem tags (legacy)
        contribuem com 0 valores — não quebram o fluxo.
        """
        from app.domain.canal.variacao_prompt import (
            coletar_eixos_proibidos,
            contar_eixos_modais,
            formatar_eixos_proibidos,
            formatar_pressao_positiva,
            parse_variation_tags,
        )

        if not historico:
            return "(nenhuma capa anterior registrada — esta é a primeira da série)"

        historico_tags = [parse_variation_tags(h["prompt"]) for h in historico]
        consolidado = coletar_eixos_proibidos(historico_tags)
        bloco = formatar_eixos_proibidos(consolidado)

        # Pressão POSITIVA: além de proibir o valor exato, manda inverter o eixo
        # que SATUROU (apareceu 2+ vezes). Ataca direto a recorrência de roupa e
        # de registro tonal (dark) que a memória só-negativa não resolvia.
        pressao = formatar_pressao_positiva(contar_eixos_modais(historico_tags))
        if pressao:
            bloco += (
                "\n\n  >>> EIXOS SATURADOS — leve ao polo OPOSTO nesta capa "
                "(não basta evitar repetir):\n" + pressao
            )
        return bloco

    @staticmethod
    async def _obter_historico_titulos(corte_id_atual: str, limite: int = 5) -> list[str]:
        """Últimos N títulos YouTube já publicados na memória global do canal.

        Espelha _obter_historico_thumbnails: memória global (não por projeto),
        para que cada novo título evite repetir estrutura/tom dos anteriores na
        mesma série do canal.
        """
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(MetadadoCorte)
                .where(MetadadoCorte.corte_id != corte_id_atual)
                .where(MetadadoCorte.titulo_youtube.isnot(None))
                .where(MetadadoCorte.titulo_youtube != "")
                .order_by(MetadadoCorte.id.desc())
                .limit(limite)
            )
            rows = result.scalars().all()
        return [meta.titulo_youtube for meta in rows if meta.titulo_youtube]

    @staticmethod
    def _formatar_historico_titulos(titulos: list[str]) -> str:
        if not titulos:
            return "(nenhum título anterior registrado — esta é a primeira da série)"
        return "\n".join(f"- {t}" for t in titulos)

    @staticmethod
    async def montar_contexto_meta(corte_id: str) -> dict:
        """Retorna apenas os DADOS do corte para gerar metadados (sem template).

        Espelha `montar_contexto_thumbnail`: a expertise (regras, famílias de
        título, lista negra, checklist) vive inteira na skill
        `metadados-expert`. O service só fornece o input.
        """
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                raise ValueError("Corte não encontrado")

        transcricao = await MetadadosService._obter_transcricao_final(corte_id)
        pontos = capitulos_por_ponto.pontos_do_corte(corte)
        historico_titulos = await MetadadosService._obter_historico_titulos(corte_id)

        return {
            "titulo_proposto": corte.titulo_proposto or "",
            "tema": corte.tema_central or "",
            "resumo": corte.resumo or "",
            "numero_corte": corte.numero,
            "transcricao": transcricao
            or "(transcrição indisponível — sincronize o corte primeiro)",
            # RN-74: a mesma fala em pontos numerados, em que a IA diz onde começa cada capítulo.
            # Fallback no texto puro quando não há a versão estruturada.
            "transcricao_marcada": capitulos_por_ponto.linhas_da_fala(pontos)
            or transcricao
            or "(transcrição indisponível — sincronize o corte primeiro)",
            "historico_titulos": MetadadosService._formatar_historico_titulos(historico_titulos),
            "trechos_lidos": capitulos_do_corte.trechos_lidos(corte),
            "pontos": pontos,
        }

    @staticmethod
    async def gerar_metadados(corte_id: str):
        """Gera metadados YouTube via Claude (skill metadados-expert) e salva.

        Delega ao caminho Claude (`gerar_metadados_via_claude`),
        que monta o contexto do corte e persiste via `importar_resultado_meta`
        (créditos, cores da série, prefixo de leitura, emojis). Mantém a
        semântica de background task: em falha apenas loga, sem derrubar a task.
        """
        try:
            await MetadadosService.gerar_metadados_via_claude(corte_id)
        except Exception as e:  # noqa: BLE001 — background task: loga e segue
            operational_error("Metadados", f"Erro ao gerar metadados para corte {corte_id}: {e}")

    @staticmethod
    async def gerar_prompt_thumbnail(corte_id: str):
        """Gera o prompt visual da thumbnail via Claude (skill thumbnail-prompt-expert).

        Delega ao caminho Claude (`gerar_prompt_thumbnail_via_claude`),
        que reusa o builder/importador existentes. Mantém a semântica de
        background task: em falha apenas loga.
        """
        try:
            await MetadadosService.gerar_prompt_thumbnail_via_claude(corte_id)
        except Exception as e:  # noqa: BLE001 — background task: loga e segue
            operational_error(
                "Metadados", f"Erro ao gerar prompt da thumbnail para {corte_id}: {e}"
            )

    @staticmethod
    async def gerar_metadados_via_claude(
        corte_id: str, provider: ProviderIA | None = None, substituir: bool = False
    ) -> dict:
        """Gera metadados do corte usando contexto puro + skill.

        WHY: a expertise editorial (regras de título, lista negra, checklist) vive inteira na
        skill `metadados-expert`; o service só fornece o input do corte.
        D-1043: preenche o que falta; `substituir` é o Regerar explícito.
        """
        provider = ia_por_etapa.escolher(ia_por_etapa.Etapa.METADADOS, provider)
        with reservar_ou_recusar(corte_id):
            skill = editorial_skills.resolver_skill(SKILL_METADADOS)
            ctx = await MetadadosService.montar_contexto_meta(corte_id)
            # D-349: o scaffold (invólucro "INPUT DO CORTE" + contrato de saída) vem do
            # banco por canal, como as demais etapas. O corpo/expertise (regras de
            # título, checklist, seção OUTPUT) continua na skill metadados-expert.
            scaffold_meta = editorial_scaffolds.resolver_scaffold("metadados")
            prompt = scaffold_meta.format(
                variacao=bloco_variacao_de(skill.lentes),
                titulo_proposto=ctx["titulo_proposto"],
                tema_central=ctx["tema"],
                numero_corte=ctx["numero_corte"],
                resumo_historico=ctx["resumo"],
                transcricao_marcada=ctx["transcricao_marcada"],
                historico_titulos=ctx["historico_titulos"],
            )
            # Depois do scaffold, que é do canal: o formato dos capítulos é do código.
            pontos, trechos = ctx.get("pontos") or [], ctx.get("trechos_lidos") or []
            prompt += pedido_dos_capitulos(pontos)
            registrar_skill_usada(SKILL_METADADOS, skill, scaffold_meta)
            resultado = await gerar_json(
                provider, prompt, skill, SKILL_METADADOS, corte_id=corte_id
            )
            resultado = await capitulos_por_ponto.com_capitulos_aceitos(
                resultado, pontos, trechos, provider, skill, corte_id, substituir
            )
            gravar = (
                MetadadosService.substituir_resultado_meta
                if substituir
                else MetadadosService.importar_resultado_meta
            )
            # RN-74: o tempo dos capítulos é o da fala que a IA leu.
            lidos = {capitulos_do_corte.TRECHOS_LIDOS: trechos}
            lidos |= {capitulos_por_ponto.PONTOS_LIDOS: pontos} if "pontos" in ctx else {}
            await gravar(corte_id, {**resultado, **lidos})
        logger.info("[ClaudeIA] Metadados gerados via Claude p/ corte %s", corte_id[:8])
        return {"ok": True}

    @staticmethod
    async def gerar_prompt_thumbnail_via_claude(
        corte_id: str, provider: ProviderIA | None = None
    ) -> dict:
        """Gera o prompt de imagem da thumbnail, reusando o builder e o importador existentes.

        Salva o campo `prompt_thumbnail` (string) que o gerador de imagem consome.
        """
        provider = ia_por_etapa.escolher(ia_por_etapa.Etapa.THUMBNAIL, provider)
        ctx = await MetadadosService.montar_contexto_thumbnail(corte_id)
        # E-010: nome do mascote vem do instance/editorial (fallback neutro), não
        # mais do código — o canal atual segue "Sapo" porque o instance/ o fornece.
        mascote = identidade_do_mascote().nome
        # F-058: direção manual do editor, anexada ao prompt como prioridade.
        bloco_hints = formatar_bloco_hints_thumbnail(ctx.get("hints"))
        # D-349: este bloco PERMANECE no código (não vira scaffold): é DADO
        # COMPUTADO a partir das flags editoriais do corte (is_fire/is_leitura), não
        # prosa editável. O scaffold de thumbnail o consome via `{marca_emojis}`.
        emojis_obrigatorios = []
        if ctx.get("is_fire"):
            emojis_obrigatorios.append("🔥")
        if ctx.get("is_leitura"):
            emojis_obrigatorios.append("📖")
        marca_emojis = (
            f"EMOJIS EDITORIAIS OBRIGATÓRIOS NA ARTE: {' '.join(emojis_obrigatorios)} "
            "— este corte foi classificado pelo editor com esta(s) marca(s). "
            "Os emojis 🔥/📖 DEVEM aparecer NA ARTE da thumbnail, mas SEMPRE como "
            "elemento TIPOGRÁFICO/GRÁFICO ao lado do texto do APOIO (mesmo "
            "lockup), NUNCA como elemento da cena (NÃO desenhe chama subindo do "
            f"ombro do {mascote}, NÃO ponha o livro como objeto na mesa). "
            "Pode ser o próprio emoji Unicode renderizado, ou um ícone "
            "estilizado simples (chama / livro) no mesmo peso/estilo da "
            "tipografia do apoio, em tamanho ≥40% da altura da letra do APOIO. "
            "🔥 = TOP do canal; 📖 = série de Leitura."
            if emojis_obrigatorios
            else "EMOJIS EDITORIAIS: nenhum (corte não é TOP nem Leitura — não invente emojis decorativos)."
        )
        prompt = MetadadosService._montar_prompt_thumbnail(ctx, marca_emojis, bloco_hints, mascote)
        prompt = capa_do_canal.bloco_do_modo_da_capa() + prompt  # D-909: mascote/apresentador
        skill = editorial_skills.resolver_skill(_SKILL_THUMBNAIL)
        registrar_skill_usada(
            _SKILL_THUMBNAIL, skill, editorial_scaffolds.resolver_scaffold("thumbnail")
        )
        texto = await gerar_texto(provider, prompt, skill, _SKILL_THUMBNAIL, corte_id=corte_id)
        prompt_thumbnail = sem_cercas_de_codigo(texto)
        if not prompt_thumbnail:
            raise ValueError("Claude não retornou o prompt de thumbnail.")

        await MetadadosService.importar_prompt_thumbnail(corte_id, prompt_thumbnail)
        logger.info("[ClaudeIA] Prompt de thumbnail gerado via Claude p/ corte %s", corte_id[:8])
        await pedir_sozinho("youtube", corte_id, prompt_thumbnail)  # D-899: já pede a imagem
        # D-525: a capa do TikTok herda deste prompt (mascote, paleta, luz), então o
        # encadeamento mora aqui, encostado na gravação. Em background porque é
        # acessório: esperar outra volta de modelo pela etiqueta do TikTok inverteria
        # as prioridades; falhar só custa um clique no botão da capa depois.
        fire_and_forget(
            MetadadosService._encadear_prompt_da_capa_tiktok(corte_id),
            name=f"capa-tiktok-prompt-{corte_id[:8]}",
        )
        return {"ok": True}

    @staticmethod
    async def _encadear_prompt_da_capa_tiktok(corte_id: str) -> None:
        """Escreve o prompt da capa do TikTok logo depois do do YouTube, e pede a arte (D-899)."""
        from app.services import capa_tiktok

        try:
            prompt = await capa_tiktok.gerar_prompt_da_arte(corte_id)
            await pedir_sozinho("tiktok", corte_id, prompt)
            logger.info("[ClaudeIA] Prompt da capa do TikTok encadeado p/ %s", corte_id[:8])
        except Exception:
            logger.exception(
                "[ClaudeIA] nao consegui encadear o prompt da capa do TikTok de %s", corte_id[:8]
            )

    @staticmethod
    def _montar_prompt_thumbnail(
        ctx: dict, marca_emojis: str, bloco_hints: str, mascote: str
    ) -> str:
        # D-297: o scaffold (contexto do corte + regras não-negociáveis + formato de
        # saída [VARIATION_TAGS]) vem do banco por canal. O método editorial completo
        # continua na skill thumbnail-prompt-expert (corpo/expertise).
        return editorial_scaffolds.resolver_scaffold("thumbnail").format(
            tema=ctx["tema"],
            titulo_youtube=ctx["titulo_youtube"],
            texto_capa=ctx["texto_capa"],
            resumo=ctx["resumo"],
            marca_emojis=marca_emojis,
            bloco_hints=bloco_hints,
            transcricao=ctx["transcricao"],
            historico_visual=ctx["historico_visual"],
            mascote=mascote,
        )

    @staticmethod
    async def montar_prompt_meta(corte_id: str) -> dict:
        """Retorna o prompt de geração de metadados sem chamar o n8n.

        Usa a transcrição final (pós-remoção de desvios) como fonte primária
        para que a IA tenha acesso a tudo que foi falado no corte.

        RN-74: a resposta colada devolve a `versao_da_fala` do prompt. Sem isso, o número de
        um ponto valeria para a fala de hoje, que pode não ser a que a IA leu.
        """
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                raise ValueError("Corte não encontrado")

        transcricao = await MetadadosService._obter_transcricao_final(corte_id)
        historico_titulos = await MetadadosService._obter_historico_titulos(corte_id)
        fala, pedido, formato = capitulos_por_ponto.pedido_manual(corte)

        prompt = PROMPT_GERAR_METADADOS.format(
            titulo=corte.titulo_proposto,
            resumo=corte.resumo or "(não disponível)",
            tema=corte.tema_central or "(não disponível)",
            numero=corte.numero,
            transcricao=fala
            or transcricao
            or "(transcrição não disponível — sincronize o corte primeiro)",
            historico_titulos=MetadadosService._formatar_historico_titulos(historico_titulos),
        )
        return {
            "prompt": pedir_resposta_json_em_bloco_codigo(prompt + pedido),
            "formato_esperado": {
                "opcoes_titulo": ["", "", "", ""],
                "opcoes_texto_capa": ["", "", "", ""],
                "sinopse": "",
                "hashtags": [],
                **formato,
            },
        }

    @staticmethod
    async def substituir_resultado_meta(corte_id: str, resultado: dict):
        """Pedido explícito (Regerar, colar o resultado): reescreve os textos do metadado."""
        await MetadadosService.importar_resultado_meta(corte_id, resultado, substituir=True)

    @staticmethod
    async def importar_resultado_meta(corte_id: str, resultado: dict, substituir: bool = False):
        """Grava o resultado da IA; sem `substituir`, só no que falta (D-1043).

        O padrão é o seguro: o gesto do bruto pede sozinho, e o texto do operador fica.
        Quem quer reescrever (Regerar, colar o resultado) usa `substituir_resultado_meta`.

        RN-74: os capítulos vêm no tempo da fala que a IA leu e entram no do bruto de agora.
        A descrição que não foi trocada mantém o registro que tinha.
        """
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                raise ValueError("Corte não encontrado")
            projeto = await db.get(Projeto, corte.projeto_id)
            if not projeto:
                raise ValueError("Projeto não encontrado")

        resultado = await capitulos_por_ponto.com_os_capitulos_conferidos(corte, projeto, resultado)
        link_live = MetadadosService._gerar_link_timestampado(projeto.youtube_url, corte.inicio_seg)
        sinopse = resultado.get("sinopse", "")
        canal = channels.identidade_do_canal_ativo().nome  # RN-78: assina no lugar do marcador
        hashtags = trocar_marcador_do_canal(resultado.get("hashtags"), canal)
        # D-342: tags é lista PRÓPRIA (SEO oculto: nomes soletráveis + marca),
        # separada das hashtags. Contrato antigo não trazia `tags` → fallback
        # para as hashtags preserva o comportamento dos cortes já gerados.
        tags = trocar_marcador_do_canal(resultado.get("tags"), canal) or hashtags
        capitulos_str = formatar_bloco_capitulos(resultado.get("chapters"))
        hashtags_str = " ".join(f"#{tag}" for tag in hashtags)
        # Ordem da descrição: gancho+corpo (sinopse) → capítulos → créditos → hashtags. Os
        # créditos são montados por último: a lista das lives do vídeo montado se ajusta ao
        # espaço que os outros blocos deixam (RN-71).
        creditos = montar_creditos(projeto, corte, link_live, sinopse, capitulos_str, hashtags_str)
        descricao = "\n\n".join(filter(None, [sinopse, capitulos_str, creditos, hashtags_str]))

        async with AsyncSessionLocal() as db:
            existing = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = existing.scalar_one_or_none()
            if not meta:
                meta = MetadadoCorte(id=str(uuid.uuid4()), corte_id=corte_id)
                db.add(meta)

            opcoes_titulo = resultado.get("opcoes_titulo") or []
            opcoes_texto_capa = resultado.get("opcoes_texto_capa") or []

            titulo = (
                resultado.get("titulo")
                or (opcoes_titulo[0] if opcoes_titulo else None)
                or corte.titulo_proposto
            )
            if corte.is_leitura:
                titulo = aplicar_prefixo_leitura_titulo(
                    titulo, corte.autor_leitura, getattr(corte, "parte_leitura", 1)
                )

            textos = {
                "titulo_youtube": titulo,
                "descricao_youtube": descricao,
                "tags_youtube": json.dumps(tags, ensure_ascii=False),
                "opcoes_titulo": json.dumps(opcoes_titulo, ensure_ascii=False),
                "opcoes_texto_capa": json.dumps(opcoes_texto_capa, ensure_ascii=False),
            }
            if opcoes_texto_capa:
                textos["texto_capa"] = aplicar_emojis_texto_capa(
                    opcoes_texto_capa[0], bool(corte.is_fire), bool(corte.is_leitura)
                )
            if not substituir:
                # Relido nesta sessão: vale também o que foi digitado enquanto a IA pensava.
                gravados = {campo: getattr(meta, campo) for campo in textos}
                textos = so_o_que_falta(textos, gravados, corte.titulo_proposto)
            for campo, valor in textos.items():
                setattr(meta, campo, valor)

            meta.link_live_com_timestamp = link_live
            meta.canal_credito = projeto.canal_origem
            meta.numero_serie = corte.numero
            meta.cor_serie = CORES_SERIE[(corte.numero - 1) % len(CORES_SERIE)]
            await capitulos_do_corte.prender_os_da_ia(db, corte_id, meta, descricao, resultado)
            await db.commit()

    @staticmethod
    async def montar_prompt_thumbnail_externo(corte_id: str) -> dict:
        """Retorna o prompt de geração de thumbnail sem chamar o n8n."""
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                raise ValueError("Corte não encontrado")
            result = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = result.scalar_one_or_none()

        transcricao_final = await MetadadosService._obter_transcricao_final(corte_id)
        texto_capa = aplicar_emojis_texto_capa(
            meta.texto_capa if meta else "",
            bool(corte.is_fire),
            bool(corte.is_leitura),
        )

        historico = await MetadadosService._obter_historico_thumbnails(corte.projeto_id, corte_id)
        historico_visual = MetadadosService._formatar_historico_visual(historico)

        prompt = PROMPT_GERAR_THUMBNAIL.format(
            titulo=corte.titulo_proposto or "",
            tema=corte.tema_central or "",
            resumo=corte.resumo or "",
            transcricao=transcricao_final or "(transcrição indisponível)",
            texto_capa=texto_capa,
            historico_visual=historico_visual,
        )
        prompt += formatar_bloco_hints_thumbnail(corte.hints_thumbnail)
        return {
            "prompt": pedir_resposta_json_em_bloco_codigo(prompt),
            "formato_esperado": {
                "diferenca_planejada": [],
                "beat": "",
                "momento_visual": "",
                "vibe": "",
                "intensidade": 0,
                "expressao": {"boca": "", "olhos": "", "sobrancelhas": "", "corpo": ""},
                "shot_type": "",
                "paleta": "",
                "cenario_factual": "",
                "personagens_identificados": [],
                "atuacao_do_mascote": "",
                "prompt_thumbnail": "...",
            },
        }

    @staticmethod
    async def montar_prompt_thumbnail_agente(corte_id: str) -> dict:
        """Retorna um prompt para o GPT capista gerar imagens diretamente."""
        return await MetadadosService._montar_prompt_agente(corte_id, PROMPT_GERAR_THUMBNAIL_AGENTE)

    @staticmethod
    async def montar_prompt_thumbnail_agente_livre(corte_id: str) -> dict:
        """Variante permissiva: libera composicao e texto, mantendo a identidade do mascote."""
        return await MetadadosService._montar_prompt_agente(
            corte_id, PROMPT_GERAR_THUMBNAIL_AGENTE_LIVRE
        )

    @staticmethod
    async def _montar_prompt_agente(corte_id: str, template: str) -> dict:
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                raise ValueError("Corte nao encontrado")
            result = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = result.scalar_one_or_none()

        transcricao_final = await MetadadosService._obter_transcricao_final(corte_id)
        texto_capa = aplicar_emojis_texto_capa(
            meta.texto_capa if meta else "",
            bool(corte.is_fire),
            bool(corte.is_leitura),
        )
        historico = await MetadadosService._obter_historico_thumbnails(corte.projeto_id, corte_id)
        titulo_youtube = (
            meta.titulo_youtube if meta and meta.titulo_youtube else corte.titulo_proposto or ""
        )

        prompt = template.format(
            titulo_youtube=titulo_youtube,
            tema=corte.tema_central or "",
            resumo=corte.resumo or "",
            transcricao=transcricao_final or "(transcricao indisponivel)",
            texto_capa=texto_capa or "(defina o texto de capa antes de gerar)",
            historico_visual=MetadadosService._formatar_historico_visual(historico),
        )
        prompt += formatar_bloco_hints_thumbnail(corte.hints_thumbnail)
        return {
            "prompt": prompt,
            "formato_esperado": {
                "acao": "gerar_3_imagens_16_9",
                "destino": "GPT customizado Capista Editorial do canal",
            },
        }

    @staticmethod
    async def montar_contexto_thumbnail(corte_id: str) -> dict:
        """Retorna apenas os DADOS do corte para gerar a thumbnail (sem template).

        Usado pelo provider Claude, cuja expertise (instruções + conhecimento +
        modo livre do capista) vive inteira na skill `thumbnail-prompt-expert`.
        """
        async with AsyncSessionLocal() as db:
            corte = await db.get(Corte, corte_id)
            if not corte:
                raise ValueError("Corte não encontrado")
            result = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = result.scalar_one_or_none()

        transcricao_final = await MetadadosService._obter_transcricao_final(corte_id)
        texto_capa = aplicar_emojis_texto_capa(
            meta.texto_capa if meta else "",
            bool(corte.is_fire),
            bool(corte.is_leitura),
        )
        historico = await MetadadosService._obter_historico_thumbnails(corte.projeto_id, corte_id)
        titulo_youtube = (
            meta.titulo_youtube if meta and meta.titulo_youtube else corte.titulo_proposto or ""
        )
        return {
            "tema": corte.tema_central or "",
            "titulo_youtube": titulo_youtube,
            "texto_capa": texto_capa or "",
            "resumo": corte.resumo or "",
            "transcricao": transcricao_final or "(transcricao indisponivel)",
            "historico_visual": MetadadosService._formatar_historico_visual(historico),
            # F-058: sugestões manuais do editor (vazio = sem influência).
            "hints": corte.hints_thumbnail or "",
            # Flags editoriais para o capista. Quando ativas, os emojis 🔥/📖
            # JÁ aparecem prefixados em `texto_capa`, mas precisam ser
            # explicitamente entregues na arte (o Claude vinha descartando-os
            # ao condensar o apoio para ≤3 palavras).
            "is_fire": bool(corte.is_fire),
            "is_leitura": bool(corte.is_leitura),
        }

    @staticmethod
    async def importar_prompt_thumbnail(corte_id: str, prompt_thumbnail: str):
        """Salva prompt de thumbnail vindo de IA externa."""
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = result.scalar_one_or_none()
            if not meta:
                raise ValueError("Metadados não encontrados — gere os metadados primeiro")
            meta.prompt_thumbnail = prompt_thumbnail.strip()
            await db.commit()

    @staticmethod
    def _gerar_link_timestampado(youtube_url: str, inicio_seg: float) -> str:
        """Gera link YouTube com ?t=Xs (início do corte); vazio no vídeo montado (RN-69)."""
        parsed = urlparse(youtube_url)
        params = parse_qs(parsed.query)
        params["t"] = [str(int(inicio_seg))]
        novo_query = urlencode({k: v[0] for k, v in params.items()})
        return urlunparse(parsed._replace(query=novo_query)) if youtube_url else ""
