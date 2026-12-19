"""D-1299: o cache dos perfis do navegador do robô sai; a sessão logada fica.

O perfil aqui é uma pasta montada no layout do Chromium (`Local State` na raiz,
`Default/Preferences` no perfil), com um arquivo em cada lugar que importa: o
que é cache e o que guarda o login. A faxina é a real; o único dublê é a
pergunta "há um processo com este perfil?", porque a máquina do teste não tem
Chrome.
"""

import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from app.domain.publicacao.cache_do_perfil import argumento_do_limite
from app.services import abas_do_robo, cache_dos_perfis, janela_do_robo, navegador_assistido

CACHE = [
    "Default/Cache/Cache_Data/f_000001",
    "Default/Code Cache/js/index-dir/the-real-index",
    "Default/GPUCache/data_0",
    "Default/DawnWebGPUCache/data_1",
    "Default/DawnGraphiteCache/data_2",
    "GrShaderCache/data_0",
    "ShaderCache/data_0",
]
PASTAS_DE_CACHE = sorted(
    {"/".join(Path(r).parts[: 2 if r.startswith("Default") else 1]) for r in CACHE}
)
SESSAO = [
    "Local State",
    "Default/Preferences",
    "Default/Cookies",
    "Default/Login Data",
    "Default/Local Storage/leveldb/000003.log",
    "Default/Session Storage/000004.log",
    "Default/IndexedDB/https_www.tiktok.com_0.indexeddb.leveldb/000005.ldb",
    "Default/IndexedDB/https_www.tiktok.com_0.indexeddb.blob/1/00/7",
    # Parecem cache, mas não estão na lista: na dúvida, ficam.
    "Default/Service Worker/CacheStorage/abc/index",
    "GraphiteDawnCache/data_0",
]


def _perfil(raiz: Path) -> Path:
    for relativo in CACHE + SESSAO:
        arquivo = raiz / relativo
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(b"x" * 1000)
    return raiz


@pytest.fixture
def fechado(monkeypatch):
    monkeypatch.setattr(cache_dos_perfis, "_processo_com_o_perfil", lambda _p: False)


@pytest.fixture
def perfil(tmp_path) -> Path:
    return _perfil(tmp_path / "instance" / "channels" / "seucanal" / "browser" / "tiktok-edge")


@contextmanager
def _navegador_segurando_o_perfil(perfil: Path):
    """A trava que o navegador vivo deixa, do jeito de cada sistema.

    No Windows ele segura o `lockfile` sem compartilhar a escrita; no Linux
    deixa o link `SingletonLock`, que aponta para um nome que não existe.
    """
    if sys.platform != "win32":
        (perfil / "SingletonLock").symlink_to("maquina-12345")
        yield
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    escrita, partilha_leitura, criar_sempre = 0x40000000, 0x1, 2
    trava = kernel32.CreateFileW(
        str(perfil / "lockfile"), escrita, partilha_leitura, None, criar_sempre, 0, None
    )
    assert trava != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    try:
        yield
    finally:
        kernel32.CloseHandle(trava)


def _ligar_pasta(atalho: Path, destino: Path) -> None:
    """Link de pasta: no Windows, a junção, que não pede privilégio como o symlink."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(destino), str(atalho))
    else:
        atalho.symlink_to(destino, target_is_directory=True)


def _intacta(perfil: Path) -> bool:
    return all((perfil / r).read_bytes() == b"x" * 1000 for r in SESSAO)


def test_limpa_o_cache_e_preserva_a_sessao(perfil, fechado):
    resultado = cache_dos_perfis.limpar(perfil)

    assert resultado.situacao == "limpo"
    for nome in PASTAS_DE_CACHE:
        pasta = perfil / nome
        assert pasta.is_dir(), "a pasta de cache fica; só o conteúdo sai"
        assert list(pasta.iterdir()) == [], f"{nome} deveria estar vazia"
    assert _intacta(perfil)
    assert resultado.antes and resultado.depois
    assert resultado.antes.cache == len(CACHE) * 1000
    assert resultado.depois.cache == 0
    assert resultado.antes.total - resultado.depois.total == len(CACHE) * 1000
    assert resultado.nao_apagados == []


def test_recusa_com_um_processo_do_perfil_no_ar(perfil, monkeypatch):
    class _Processo:
        info = {"cmdline": ["msedge.exe", f"--user-data-dir={perfil}", "--type=renderer"]}

    import psutil

    monkeypatch.setattr(psutil, "process_iter", lambda _attrs: [_Processo()])

    resultado = cache_dos_perfis.limpar(perfil)

    assert resultado.situacao == "aberto"
    assert all((perfil / r).exists() for r in CACHE)


def test_processo_de_outro_perfil_nao_segura_a_limpeza(perfil, monkeypatch):
    class _Processo:
        info = {"cmdline": ["msedge.exe", f"--user-data-dir={perfil.parent / 'instagram'}"]}

    import psutil

    monkeypatch.setattr(psutil, "process_iter", lambda _attrs: [_Processo()])

    assert cache_dos_perfis.limpar(perfil).situacao == "limpo"


def test_sem_conseguir_listar_os_processos_vale_como_aberto(perfil, monkeypatch):
    import psutil

    def falha(_attrs):
        raise psutil.AccessDenied()

    monkeypatch.setattr(psutil, "process_iter", falha)

    assert cache_dos_perfis.limpar(perfil).situacao == "aberto"
    assert all((perfil / r).exists() for r in CACHE)


def test_recusa_com_a_trava_do_navegador_presa(perfil, fechado):
    with _navegador_segurando_o_perfil(perfil):
        assert cache_dos_perfis.limpar(perfil).situacao == "aberto"
    assert all((perfil / r).exists() for r in CACHE)


def test_lockfile_livre_nao_segura_a_limpeza(perfil, fechado):
    """O `lockfile` sobra depois que o Chrome sai; preso, só enquanto ele vive."""
    (perfil / "lockfile").write_bytes(b"")

    assert cache_dos_perfis.limpar(perfil).situacao == "limpo"


def test_pasta_sem_local_state_nao_e_tocada(tmp_path, fechado):
    pasta = tmp_path / "browser" / "outra-coisa"
    (pasta / "Cache").mkdir(parents=True)
    (pasta / "Cache" / "f").write_bytes(b"x")

    assert cache_dos_perfis.limpar(pasta).situacao == "desconhecido"
    assert (pasta / "Cache" / "f").exists()


def test_link_dentro_do_cache_nao_leva_a_faxina_para_fora(perfil, fechado, tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "importante").write_bytes(b"x")
    atalho = perfil / "Default" / "Cache" / "atalho"
    _ligar_pasta(atalho, fora)

    assert cache_dos_perfis.limpar(perfil).nao_apagados == []

    assert not atalho.exists(), "o link sai; o que ele aponta fica"
    assert (fora / "importante").exists()


def test_simular_so_mede(perfil):
    resultado = cache_dos_perfis.limpar(perfil, simular=True)

    assert resultado.situacao == "medido"
    assert resultado.antes and resultado.antes.cache == len(CACHE) * 1000
    assert all((perfil / r).exists() for r in CACHE)


def test_relatorio_por_perfil_com_antes_e_depois(perfil, fechado):
    instancia = perfil.parents[3]
    _perfil(perfil.parent / "instagram")

    resultados = cache_dos_perfis.limpar_perfis_fechados(instancia)
    texto = cache_dos_perfis.relatorio(resultados)

    assert [r.perfil.name for r in resultados] == ["instagram", "tiktok-edge"]
    assert all(r.situacao == "limpo" for r in resultados)
    assert "seucanal/tiktok-edge" in texto
    assert "seucanal/instagram" in texto
    assert "Default/IndexedDB" in texto  # o que mais pesa depois da faxina


def test_subpastas_por_tamanho_mostra_o_que_pesa_no_indexeddb(perfil):
    itens = cache_dos_perfis.subpastas_por_tamanho(perfil / "Default" / "IndexedDB")

    assert [nome for nome, _ in itens][0].startswith("https_www.tiktok.com_0")


def test_abrir_o_navegador_limpa_antes_e_limita_o_cache(perfil, fechado, monkeypatch):
    monkeypatch.setattr(janela_do_robo.foco_do_windows, "janela_da_frente", lambda: 0)
    vistos = {}

    def popen(argumentos, **_kwargs):
        vistos["argumentos"] = argumentos
        vistos["cache_no_lancamento"] = cache_dos_perfis.medir(perfil, completa=False).cache

        class _P:
            pid = 1

        return _P()

    janela_do_robo.abrir_escondido(popen, Path("msedge.exe"), 9250, perfil, "https://x")

    assert vistos["cache_no_lancamento"] == 0
    assert argumento_do_limite() in vistos["argumentos"]
    assert vistos["argumentos"][-1] == "https://x"
    assert _intacta(perfil)


def test_faxina_que_falha_nao_impede_abrir(perfil, fechado, monkeypatch):
    monkeypatch.setattr(janela_do_robo.foco_do_windows, "janela_da_frente", lambda: 0)

    def quebra(*_a, **_k):
        raise OSError("disco")

    monkeypatch.setattr(cache_dos_perfis, "_limpar_sem_trava", quebra)
    chamado = []

    janela_do_robo.abrir_escondido(
        lambda a, **_k: chamado.append(a), Path("chrome.exe"), 9250, perfil, "https://x"
    )

    assert chamado


def test_fim_do_lote_espera_o_navegador_sair_e_limpa(perfil, monkeypatch):
    respostas = iter([True, True, False])
    monkeypatch.setattr(cache_dos_perfis, "perfil_aberto", lambda _p: next(respostas, False))
    monkeypatch.setattr(cache_dos_perfis.time, "sleep", lambda _s: None)

    assert cache_dos_perfis.limpar_quando_fechar(perfil).situacao == "limpo"


def test_fim_do_lote_nao_limpa_se_o_navegador_nao_sair(perfil, monkeypatch):
    monkeypatch.setattr(cache_dos_perfis, "perfil_aberto", lambda _p: True)

    resultado = cache_dos_perfis.limpar_quando_fechar(perfil, segundos=0)

    assert resultado.situacao == "aberto"
    assert all((perfil / r).exists() for r in CACHE)


class _Aba:
    def __init__(self, url):
        self.url = url

    def close(self):
        pass


def _abas_no_ar(monkeypatch, urls):
    contexto = type("Contexto", (), {"pages": [_Aba(u) for u in urls]})()
    navegador = type("Navegador", (), {"contexts": [contexto]})()

    @contextmanager
    def sessao(_perfil, **_kwargs):
        yield navegador, False

    monkeypatch.setattr(janela_do_robo, "livre_depois_de_usado", lambda _p: True)
    monkeypatch.setattr(abas_do_robo, "_chrome_no_ar", lambda _p: True)
    monkeypatch.setattr(navegador_assistido, "sessao_no_chrome", sessao)
    limpos = []
    monkeypatch.setattr(cache_dos_perfis, "limpar_quando_fechar", limpos.append)
    return limpos


def test_fechar_a_ultima_aba_do_lote_limpa_o_cache(perfil, monkeypatch):
    limpos = _abas_no_ar(monkeypatch, ["https://a", "https://b"])

    assert abas_do_robo.fechar_abas_que_sobraram(perfil) == 2
    assert limpos == [perfil]


def test_aba_que_fica_mantem_o_navegador_e_o_cache(perfil, monkeypatch):
    limpos = _abas_no_ar(monkeypatch, ["https://login", "https://b"])

    abas_do_robo.fechar_abas_que_sobraram(perfil, fica=lambda aba: "login" in aba.url)

    assert limpos == []


def test_boot_dispara_a_faxina_dos_perfis():
    fonte = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text(encoding="utf-8")
    assert "cache_dos_perfis.limpar_perfis_fechados" in fonte
