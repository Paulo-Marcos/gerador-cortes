"""
Resolução única dos caminhos do canal ativo.

Este módulo é o ÚNICO ponto que decide ONDE vivem os arquivos de um canal —
editorial, mascote e banco/projetos. Todos os consumidores derivam daqui, em vez
de montar `… / "instance" / …` cada um por conta própria.

POR QUÊ (épico Multi-canal — Opção X): cada canal será uma pasta autocontida
(`instance/channels/<canal>/{channel.yaml, editorial/, mascot/, projetos/,
projetos.db}`) com um ponteiro de "canal ativo". Quando isso existir (D-151), basta
`active_channel_root()` passar a apontar para `instance/channels/<ativo>/` e TODOS
os caminhos seguem atomicamente — sem caçar usos espalhados pelo código.

DESDE D-151 a raiz resolvida passou a apontar para a pasta do canal ATIVO
(`<repo>/instance/channels/<ativo>/`), lida do ponteiro `instance/active-channel`
que o migrador de boot (`channel_layout_migration`) garante existir. Com isso
TODOS os caminhos (editorial, mascote, banco/projetos) seguem o canal ativo
atomicamente. Mantemos um fallback seguro para o `instance/` plano legado caso o
ponteiro ainda não exista (ex.: primeiro boot antes do migrador rodar).
"""

from __future__ import annotations

import hashlib
import os
import re
from contextvars import ContextVar
from pathlib import Path

# Raiz do repositório, derivada do próprio arquivo (backend/app/core/channel_paths.py):
# parents[0] = core, [1] = app, [2] = backend, [3] = raiz do repo.
# Mesma convenção de ancoragem usada por channel_config_loader e mascot_catalog.
_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = _REPO_ROOT / "backend"
_VIDEO_RENDERER_ROOT = _REPO_ROOT / "video-renderer"

_DIR_CANAIS = "channels"
_PONTEIRO_ATIVO = "active-channel"
# Slug de canal: o mesmo `_RE_ID_CANAL` de domain/canal/identidade.py (D-811).
_ID_DE_CANAL = re.compile(r"[a-z0-9][a-z0-9-]*")

# Subpasta que agrega os ASSETS VISUAIS do canal (D-156): mascote,
# fundos editoriais (youtube_bg), retratos e a paleta (theme.config.json).
_DIR_ASSETS = "assets"

# Nome da subpasta de PNGs do mascote. Desde E-011 o naming é genérico
# (`mascote/`); `sapo/` permanece aceito como fallback para não quebrar canais que
# já consolidaram assets sob o nome legado antes da genericização.
_DIR_MASCOTE = "mascote"
_DIR_MASCOTE_LEGADO = "sapo"


def _instance_root() -> Path:
    return _REPO_ROOT / "instance"


def instance_root() -> Path:
    """Raiz da instância (`<repo>/instance`), independente do canal ativo.

    É onde vive o banco de settings GLOBAL (D-191), fora da pasta de qualquer
    canal — settings de app e o registry de canais não pertencem a um canal só.
    """
    return _instance_root()


def repo_root() -> Path:
    """Raiz do repositório: onde moram o `CHANGELOG.md` e o `changelog.d/` (D-922)."""
    return _REPO_ROOT


def settings_db_path() -> Path:
    """Banco de configurações da aplicação (`instance/settings.db`, D-191).

    Fonte da verdade das configs editáveis pelo app (ajustes de app por canal +
    identidade dos canais). Global e à parte do `projetos.db` (dados/mídias), para
    que evoluir a config nunca toque no banco pesado.
    """
    return _instance_root() / "settings.db"


# D-656: tentei um cache aqui (o ponteiro é lido dezenas de vezes por request:
# 0,18 ms contra 0,008 ms de um `stat`) com invalidação por data+tamanho. NÃO
# FUNCIONA: no Windows, duas escritas seguidas do ponteiro saem com o MESMO
# mtime_ns e o MESMO tamanho ("canal-a" e "canal-b" têm 7 bytes) — medido em
# 18/09/2026. O cache devolveria o canal ANTIGO, e este ponteiro decide em qual
# banco o app escreve. 0,15 ms não paga esse risco: lê-se sempre.
def _ler_canal_ativo(instance_root: Path) -> str:
    """Id do canal ativo gravado no ponteiro, ou string vazia se ausente.

    D-811: ponteiro fora do padrão de id (`..`, barra invertida, caminho
    absoluto) vale como ausente — o layout cai no `instance/` plano em vez de
    ler banco e prompts de fora de `channels/`. A mesma regra da criação
    (`domain.canal.identidade`), repetida aqui porque o `core` roda antes dela.
    """
    try:
        canal = (instance_root / _PONTEIRO_ATIVO).read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return canal if _ID_DE_CANAL.fullmatch(canal) else ""


def active_channel_root() -> Path:
    """Raiz física do canal ATIVO.

    Resolve `<repo>/instance/channels/<canal-ativo>/` lendo o ponteiro
    `instance/active-channel`. Fallback seguro para o `instance/` plano quando o
    ponteiro/pasta do canal ainda não existir (layout legado pré-migração).
    Este é o ÚNICO ponto de virada do épico Multi-canal — todos os demais
    caminhos derivam daqui.
    """
    instance_root = _instance_root()
    canal = _ler_canal_ativo(instance_root)
    if canal:
        canal_root = instance_root / _DIR_CANAIS / canal
        if canal_root.is_dir():
            return canal_root
    return instance_root


def editorial_dir() -> Path:
    """Diretório editorial do canal ativo (`<raiz>/editorial`).

    Fonte editorial única (prompts/skills sobrescritas, `canal_config.py`).
    """
    return active_channel_root() / "editorial"


def mascot_dir() -> Path:
    """Diretório do mascote do canal ativo (`<raiz>/mascot`)."""
    return active_channel_root() / "mascot"


def fichas_do_chatgpt_dir() -> Path:
    """As fichas que o robô anexa em toda capa gerada no ChatGPT (D-804).

    Fora de `mascot/` de propósito: aquela pasta é espelhada no `public/` do
    Remotion e entra na impressão digital do bundle — uma ficha nova ali
    invalidaria o cache do render sem mudar nada no vídeo.
    """
    return active_channel_root() / "capa_chatgpt" / "fichas"


def fotos_do_apresentador_dir() -> Path:
    """O banco de fotos do apresentador, uma por expressão (D-909).

    Em `assets/`, ao lado das molduras, mas fora de `mascote/`: só aquela pasta é
    espelhada no `public/` do Remotion, e uma foto nova aqui não muda o render.
    """
    return active_channel_root() / _DIR_ASSETS / "apresentador"


# --------------------------------------------------------------------------- #
# Assets visuais do canal (D-156)
# --------------------------------------------------------------------------- #


def _channel_assets_root() -> Path | None:
    """`<canal-ativo>/assets` se o canal já consolidou seus assets, senão None.

    Mesma disciplina de virada de `projetos_dir`: a virada é guiada pela PRESENÇA
    física da pasta `assets/` dentro do canal (criada pelo comando offline de move),
    não só pela existência da pasta do canal. Enquanto o canal não tiver `assets/`,
    os resolvedores caem no local LEGADO — garantindo render IDÊNTICO antes do move.
    """
    canal_root = active_channel_root()
    if canal_root != _instance_root():
        canal_assets = canal_root / _DIR_ASSETS
        if canal_assets.is_dir():
            return canal_assets
    return None


def assets_root() -> Path | None:
    """Raiz pública dos assets do canal ativo, ou None no layout legado (pré-move)."""
    return _channel_assets_root()


def youtube_bg_dir() -> Path:
    """Fundos editoriais (`youtube_bg/`) do canal ativo, com fallback ao legado."""
    canal_assets = _channel_assets_root()
    if canal_assets is not None and (canal_assets / "youtube_bg").is_dir():
        return canal_assets / "youtube_bg"
    return _BACKEND_ROOT / "assets" / "youtube_bg"


def retratos_dir() -> Path:
    """Cache de retratos (`retratos/`) do canal ativo, com fallback ao legado."""
    canal_assets = _channel_assets_root()
    if canal_assets is not None and (canal_assets / "retratos").is_dir():
        return canal_assets / "retratos"
    return _BACKEND_ROOT / "assets" / "retratos"


def palco_assets_dir() -> Path:
    """Imagens do palco (`palco/`) do canal ativo: a do cabeçalho, por ora (D-911).

    Diferente dos outros resolvedores, não exige que `assets/` já exista: esta
    pasta nasce no primeiro upload, pela mão do operador, e um canal que ainda
    não consolidou os assets receberia a imagem no lugar legado (`backend/assets`)
    e a perderia na consolidação. No layout legado (sem pasta de canal) cai no
    legado mesmo, porque não há outro lugar.
    """
    canal_root = active_channel_root()
    if canal_root != _instance_root():
        return canal_root / _DIR_ASSETS / "palco"
    return _BACKEND_ROOT / "assets" / "palco"


def moldura_thumbnail_path(arquivo: str) -> Path | None:
    """O PNG de UMA moldura de capa (pelo nome), ou None se ela não existir.

    Moldura é identidade: cada canal tem o seu jogo, e um canal recém-criado não
    tem nenhum. Por isso devolve `Path | None` em vez de um caminho que pode não
    existir — quem chama decide o que fazer com a ausência, e a resposta certa é
    publicar a capa crua, não falhar.

    Resolve UM nome de propósito. Qual moldura o corte merece, e para qual cair
    quando ela falta, é regra editorial e mora em `domain.corte.moldura_thumbnail`.
    """
    for base in (_channel_assets_root(), _BACKEND_ROOT / "assets"):
        if base is None:
            continue
        caminho = base / "moldura" / arquivo
        if caminho.is_file():
            return caminho
    return None


def _subdir_mascote(base: Path) -> Path | None:
    """Subpasta de PNGs do mascote em `base`: `mascote/` (canônica) ou `sapo/` (legada).

    Prefere o nome genérico introduzido em E-011 e cai no nome legado quando só
    este existir — mantém render idêntico para canais consolidados antes da
    genericização. None quando nenhum dos dois existe.
    """
    for nome in (_DIR_MASCOTE, _DIR_MASCOTE_LEGADO):
        if (base / nome).is_dir():
            return base / nome
    return None


def mascot_pngs_dir() -> Path:
    """PNGs do mascote (`mascote/`) do canal ativo, com fallback ao legado.

    Estes PNGs são consumidos pelo frontend (Vite) e pelo Remotion (`staticFile`)
    a partir dos diretórios públicos SERVIDOS; o canal os fornece e o
    `channel_assets_sync` materializa-os nesses diretórios. O fallback aponta para
    o superset versionado em `video-renderer/public/mascote` (51 poses), aceitando
    ainda o nome legado `sapo/` em ambos os níveis (assets do canal e versionado).
    """
    canal_assets = _channel_assets_root()
    if canal_assets is not None:
        do_canal = _subdir_mascote(canal_assets)
        if do_canal is not None:
            return do_canal
    versionado = _VIDEO_RENDERER_ROOT / "public"
    return _subdir_mascote(versionado) or versionado / _DIR_MASCOTE


def theme_config_path() -> Path:
    """`theme.config.json` (paleta) do canal ativo, com fallback ao legado.

    O Remotion importa a paleta em build (`theme-v2.ts`); o `channel_assets_sync`
    materializa este arquivo em `video-renderer/theme.config.json`. O fallback é o
    arquivo versionado nesse mesmo caminho.
    """
    canal_assets = _channel_assets_root()
    if canal_assets is not None and (canal_assets / "theme.config.json").is_file():
        return canal_assets / "theme.config.json"
    return _VIDEO_RENDERER_ROOT / "theme.config.json"


def palco_cache_dir() -> Path:
    """Cache do "palco" (frente editorial), derivado dos dados do canal ativo.

    O palco é um CACHE regenerável que vive DENTRO de `projetos/` — logo segue o
    canal automaticamente pela consolidação de dados (D-155), sem move próprio.
    Centralizamos aqui a resolução do nome do diretório (`_palco_cache`).
    """
    return projetos_dir() / "_palco_cache"


# D-923: o palco escolhido para o corte em render (as escolhas do projeto e do
# corte, em JSON), fixado no começo do render de um corte ou de um short. Quem
# lê os componentes do palco durante o render vê a escolha por cima do canal, e
# o cache do PNG vai para uma pasta por escolha: a chave do PNG é a do layout,
# e dois cortes de mesmo layout e palcos diferentes não podem dividir arquivo.
# Vazio (o padrão, fora de um render) = só o canal.
PALCO_DO_CORTE_NO_RENDER: ContextVar[str] = ContextVar("palco_do_corte_no_render", default="")

# D-1343: as marcas do corte em render (Fire, Leitura, em JSON), que dão a cor do
# palco limpo. Vazio = o estilo não usa as marcas, ou não há corte em render.
MARCAS_DO_CORTE_NO_RENDER: ContextVar[str] = ContextVar("marcas_do_corte_no_render", default="")


def palco_cache_dir_do_render() -> Path:
    """A pasta do cache do palco para o render em curso.

    Uma por escolha (D-923) e, no palco limpo, por marcas do corte (D-1343): um
    Fire e um normal de mesmo layout têm a mesma chave de PNG e cores diferentes.
    """
    escolha = PALCO_DO_CORTE_NO_RENDER.get() + MARCAS_DO_CORTE_NO_RENDER.get()
    if not escolha:
        return palco_cache_dir()
    return palco_cache_dir() / f"escopo-{hashlib.sha1(escolha.encode()).hexdigest()[:12]}"


def _projetos_legado() -> Path:
    """Local legado dos dados: `PROJETOS_DIR` (env) ou `backend/projetos`."""
    env = os.getenv("PROJETOS_DIR")
    return Path(env) if env else _BACKEND_ROOT / "projetos"


# --------------------------------------------------------------------------- #
# Credenciais OAuth do YouTube (D-168)
# --------------------------------------------------------------------------- #
# POR QUÊ: no modelo OAuth há DOIS artefatos com escopos distintos:
#   • `client_secrets.json` = a identidade do APP (CutCut) perante o Google.
#     É emitido pelo Google Cloud e é UM SÓ do app — logo, compartilhado. Vive na
#     raiz do backend (local histórico), com override opcional por canal caso
#     algum canal use um app OAuth próprio.
#   • `token.json` = a autorização de UMA conta do YouTube (o login). Cada canal
#     publica numa conta diferente, então o token é SEMPRE por canal ativo.
# Ambos degradam para o layout legado (raiz do backend) quando não há canal ativo.

_DIR_YOUTUBE = "youtube"


def youtube_client_secrets_path() -> Path:
    """`client_secrets.json` (crachá do app) — compartilhado, com override por canal.

    É um credencial do APP (um só), então o padrão é a raiz do backend. Mas se um
    canal trouxer o seu próprio (`<canal-ativo>/youtube/client_secrets.json`), ele
    tem precedência — permitindo apps OAuth distintos por canal quando necessário.
    """
    canal_root = active_channel_root()
    if canal_root != _instance_root():
        candidato = canal_root / _DIR_YOUTUBE / "client_secrets.json"
        if candidato.exists():
            return candidato
    return _BACKEND_ROOT / "client_secrets.json"


def youtube_token_path() -> Path:
    """`token.json` (login) — SEMPRE do canal ativo (`<canal-ativo>/youtube/`).

    Cada canal autoriza uma conta diferente do YouTube, então o token segue o canal
    ativo mesmo que o `client_secrets.json` seja compartilhado na raiz do backend.
    Degrada para a raiz do backend apenas no layout legado (sem canal ativo).
    """
    canal_root = active_channel_root()
    if canal_root != _instance_root():
        return canal_root / _DIR_YOUTUBE / "token.json"
    return _BACKEND_ROOT / "token.json"


def projetos_dir() -> Path:
    """Diretório de dados operacionais (mídias + banco) do canal ativo.

    DESDE D-155 os dados podem viver em `instance/channels/<ativo>/projetos`. A
    virada é guiada pela PRESENÇA do banco já consolidado (não só pela existência
    da pasta do canal): enquanto `…/<ativo>/projetos/projetos.db` não existir,
    apontamos para o local legado. Assim, uma instalação com os dados ainda no
    `backend/` lê de onde eles realmente estão — sem criar um banco vazio
    paralelo — e, quando o banco existe no canal, segue o canal automaticamente.
    """
    canal_root = active_channel_root()
    if canal_root != _instance_root():
        canal_projetos = canal_root / "projetos"
        if (canal_projetos / "projetos.db").exists():
            return canal_projetos
    return _projetos_legado()


def database_url() -> str:
    """URL SQLAlchemy do banco do canal ativo (ou do legado até a consolidação).

    Derivada de `projetos_dir() / "projetos.db"`. Ver `projetos_dir`: a virada para
    a pasta do canal só ocorre quando o banco já foi consolidado lá, evitando abrir
    um banco vazio enquanto os dados ainda estão no local legado.
    """
    db = projetos_dir() / "projetos.db"
    return f"sqlite+aiosqlite:///{db.as_posix()}"


# --------------------------------------------------------------------------- #
# Caminhos de artefatos RELATIVOS à pasta do projeto (D-158)
# --------------------------------------------------------------------------- #
# POR QUÊ: o banco guardava caminhos ABSOLUTOS de artefatos (clip bruto,
# thumbnail, snapshot de avaliação). Quando a pasta do canal é relocada (move de
# dados do D-155, split PROD/DEV, container Docker), esses valores ficam stale e
# quebram a leitura. A cura é guardar o sub-caminho RELATIVO ao projeto e
# reancorá-lo, na leitura, pela raiz de dados vigente (`projetos_dir()`).


def para_relativo_ao_projeto(valor: str | os.PathLike[str], projeto_id: str) -> str:
    """Sub-caminho de um artefato RELATIVO à pasta do projeto.

    Aceita caminho absoluto legado (`C:\\...\\projetos\\<projeto_id>\\cortes\\...`),
    caminho de container Docker (`/app/projetos/<projeto_id>/...`) ou um valor já
    relativo — sempre devolve o trecho após o segmento `<projeto_id>/`, com barras
    normalizadas para `/`. Se `<projeto_id>` não aparecer (valor já relativo à raiz
    do projeto, ou vazio/não normalizável), devolve o próprio valor normalizado.
    """
    if not valor:
        return ""
    segmentos = [s for s in str(valor).replace("\\", "/").split("/") if s not in ("", ".")]
    for indice in range(len(segmentos) - 1, -1, -1):
        if segmentos[indice] == projeto_id:
            return "/".join(segmentos[indice + 1 :])
    return "/".join(segmentos)


def resolver_do_projeto(valor: str | os.PathLike[str], projeto_id: str) -> Path:
    """Caminho ABSOLUTO de um artefato, reancorado na raiz de dados vigente.

    Aceita valor relativo-ao-projeto (novo padrão) OU absoluto/Docker legado — o
    trecho relativo é extraído por `para_relativo_ao_projeto` e recolocado sob
    `projetos_dir() / <projeto_id>`. Assim um path gravado noutra máquina/local
    volta a resolver na raiz do canal ATIVO.
    """
    relativo = para_relativo_ao_projeto(valor, projeto_id)
    return projetos_dir() / projeto_id / relativo
