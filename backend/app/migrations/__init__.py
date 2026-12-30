"""Evolução de schema do SQLite no boot: reconciliação declarativa + migrations.

Caminho único (D-701): o boot chama :func:`migrar_schema`, que cria as tabelas
novas, reconcilia as colunas e aplica as migrations versionadas, nessa ordem.
Coluna nova se declara no modelo — a reconciliação a acrescenta, com o default
literal dele. Transformação de dado, índice ou restrição vira migration versionada.

O ``.db`` do usuário é gitignored: num ``git pull`` de uma versão nova, o banco
precisa ser MIGRADO no boot, não recriado. Este módulo aplica migrations
idempotentes em ordem crescente de versão e carimba ``PRAGMA user_version`` a
cada passo. Migrations já aplicadas (``version <= user_version``) NÃO
reexecutam — rerodar o boot é seguro.

Antes das migrations versionadas roda a reconciliação declarativa
(:mod:`app.migrations.reconciliacao`), que deriva de ``Base.metadata`` as colunas
que o modelo declara e o banco não tem. Ela é a rede de segurança para a coluna
que entrou no modelo sem migration nem ALTER — cenário que quebrava a API com
``no such column`` (D-403). Roda em TODO boot, não uma vez só: a
``user_version`` marca a evolução intencional, não o estado real do arquivo.

Escolha de ``PRAGMA user_version`` (em vez de tabela ``schema_version``):
é um inteiro no cabeçalho do próprio arquivo, sem custo de tabela extra,
atômico e já existente em qualquer banco SQLite (inicia em ``0``). É a opção
mais simples e robusta para um banco local de aplicação pessoal.

Para registrar uma migration futura: crie ``migration_NNN_<slug>.py`` com uma
coroutine ``upgrade(conn)`` que faça o DDL de evolução, importe-a aqui e
acrescente uma entrada à tupla ``MIGRATIONS`` com a próxima ``version``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.migrations import (
    migration_001_baseline,
    migration_002_paths_relativos,
    migration_003_paths_video_short,
    migration_004_campos_v2_cortes,
    migration_005_trechos_geracoes,
    migration_006_indices_filtros_quentes,
    migration_007_fire_no_corte,
    migration_008_modo_do_corte_e_global_vivo,
    migration_009_snapshot_sobrevive_ao_corte,
    migration_010_sinal_do_video_final,
    migration_011_marca_da_nota_de_sentimento,
    migration_012_titulo_da_live_na_passagem,
    migration_013_sem_o_marcador_do_canal,
    migration_014_nome_do_trecho_manual,
    reconciliacao,
)
from app.models import Base
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


@dataclass(frozen=True)
class Migration:
    """Uma migration de schema: a versão que ela carimba e o DDL que aplica."""

    version: int
    description: str
    upgrade: Callable[[AsyncConnection], Awaitable[None]]


# Migrations em ordem crescente de versão. A baseline (001) apenas carimba o
# schema existente — toda evolução real de schema entra como versão >= 2.
MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version=1,
        description="baseline — carimba o schema existente sem alterar dados",
        upgrade=migration_001_baseline.upgrade,
    ),
    Migration(
        version=2,
        description="D-158 — caminhos de artefato relativos ao projeto",
        upgrade=migration_002_paths_relativos.upgrade,
    ),
    Migration(
        version=3,
        description="D-172 — arquivo_video_path e arquivo_short_path relativos ao projeto",
        upgrade=migration_003_paths_video_short.upgrade,
    ),
    Migration(
        version=4,
        description="D-302 — campos v2 (frase_gancho, contextualizacao, score) em cortes/snapshots",
        upgrade=migration_004_campos_v2_cortes.upgrade,
    ),
    Migration(
        version=5,
        description="D-334 — trechos_geracoes/trechos_geracoes_log em cortes",
        upgrade=migration_005_trechos_geracoes.upgrade,
    ),
    Migration(
        version=6,
        description="D-650 — índices em cortes.projeto_id, shorts.corte_id e projetos.youtube_url",
        upgrade=migration_006_indices_filtros_quentes.upgrade,
    ),
    Migration(
        version=7,
        description="D-713 — is_fire e candidato_shorts passam do metadado para o corte",
        upgrade=migration_007_fire_no_corte.upgrade,
    ),
    Migration(
        version=8,
        description="D-966 — sai a sentinela de modo dos cortes e as cópias do Global dos projetos",
        upgrade=migration_008_modo_do_corte_e_global_vivo.upgrade,
    ),
    Migration(
        version=9,
        description="D-993 — o snapshot da proposta sobrevive ao corte (sem FK, com projeto)",
        upgrade=migration_009_snapshot_sobrevive_ao_corte.upgrade,
    ),
    Migration(
        version=10,
        description="D-1223 — is_pos_producao zerado onde o vídeo final não existe",
        upgrade=migration_010_sinal_do_video_final.upgrade,
    ),
    Migration(
        version=11,
        description="D-1270 — marca as notas de sentimento que o Claude já deu",
        upgrade=migration_011_marca_da_nota_de_sentimento.upgrade,
    ),
    Migration(
        version=12,
        description="RN-60 — copia o título da live para as passagens já guardadas",
        upgrade=migration_012_titulo_da_live_na_passagem.upgrade,
    ),
    Migration(
        version=13,
        description="RN-78 — tira o marcador `#seucanal` das descrições e das tags já gravadas",
        upgrade=migration_013_sem_o_marcador_do_canal.upgrade,
    ),
    Migration(
        version=14,
        description="RN-91 — o short manual com post passa a se chamar pelo título dele",
        upgrade=migration_014_nome_do_trecho_manual.upgrade,
    ),
)


async def _ler_versao_schema(conn: AsyncConnection) -> int:
    """Lê a versão de schema gravada no cabeçalho do banco (``0`` se nunca migrado)."""
    resultado = await conn.execute(text("PRAGMA user_version"))
    return int(resultado.scalar_one())


async def _carimbar_versao_schema(conn: AsyncConnection, versao: int) -> None:
    """Grava a versão de schema. ``PRAGMA`` não aceita bind param; ``versao`` é
    inteiro controlado internamente (nunca vem de entrada externa)."""
    await conn.execute(text(f"PRAGMA user_version = {int(versao)}"))


async def aplicar_migrations(conn: AsyncConnection) -> int:
    """Reconcilia o schema declarativo, aplica as migrations pendentes em ordem
    e retorna a versão final do schema.

    Idempotente nas duas etapas: a reconciliação só age sobre coluna do modelo
    ausente no banco, e as migrations pulam tudo que já está abaixo ou na
    ``user_version`` atual.
    """
    await reconciliacao.reconciliar_schema(conn)

    versao_atual = await _ler_versao_schema(conn)
    for migration in MIGRATIONS:
        if migration.version <= versao_atual:
            continue
        await migration.upgrade(conn)
        await _carimbar_versao_schema(conn, migration.version)
        versao_atual = migration.version
    return versao_atual


async def migrar_schema(conn: AsyncConnection) -> int:
    """O schema do boot, por um caminho só: tabelas novas, colunas, migrations.

    O `create_all` só cria tabela ausente — completa, com todas as colunas; a
    tabela que já existe fica com a reconciliação e as migrations. Devolve a
    versão final do schema.
    """
    await conn.run_sync(Base.metadata.create_all)
    return await aplicar_migrations(conn)
