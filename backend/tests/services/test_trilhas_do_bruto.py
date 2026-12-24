"""Quantos trechos o bruto corta ao mesmo tempo, e o pedido que chega ao worker."""

import json
from pathlib import Path

import pytest
from app.services import export as export_module
from app.services import trilhas_do_bruto as modulo

_RAM_FOLGADA = 32_000.0


@pytest.fixture(autouse=True)
def maquina(monkeypatch):
    monkeypatch.delenv("BRUTO_TRECHOS_EM_PARALELO", raising=False)
    monkeypatch.delenv("RENDER_MIN_RAM_LIVRE_MB", raising=False)
    monkeypatch.setattr(modulo, "ram_disponivel_mb", lambda: _RAM_FOLGADA)


def test_com_ram_folgada_o_padrao_sao_tres_trilhas():
    assert modulo.trilhas_do_bruto(40) == 3


@pytest.mark.parametrize(("valor", "esperado"), [("1", 1), ("2", 2), ("0", 1), ("dois", 3)])
def test_a_variavel_de_ambiente_decide_e_valor_invalido_cai_no_padrao(monkeypatch, valor, esperado):
    monkeypatch.setenv("BRUTO_TRECHOS_EM_PARALELO", valor)
    assert modulo.trilhas_do_bruto(40) == esperado


def test_nunca_ha_mais_trilhas_que_trechos():
    assert modulo.trilhas_do_bruto(2) == 2
    assert modulo.trilhas_do_bruto(1) == 1


def test_ram_abaixo_da_folga_do_portao_volta_ao_corte_em_serie(monkeypatch):
    monkeypatch.setenv("RENDER_MIN_RAM_LIVRE_MB", "4096")
    monkeypatch.setattr(modulo, "ram_disponivel_mb", lambda: 4095.0)
    assert modulo.trilhas_do_bruto(40) == 1
    monkeypatch.setattr(modulo, "ram_disponivel_mb", lambda: 4096.0)
    assert modulo.trilhas_do_bruto(40) == 3


def test_sem_leitura_de_ram_nao_ha_veto(monkeypatch):
    monkeypatch.setattr(modulo, "ram_disponivel_mb", lambda: None)
    assert modulo.trilhas_do_bruto(40) == 3


def _enfileirar(corte_id: str, projetos: Path) -> tuple[Path, dict]:
    pasta = projetos / "p1" / "cortes" / corte_id
    pasta.mkdir(parents=True)
    trechos = [(0.0, 1.0), (2.0, 3.0), (4.0, 5.0)]
    export_module._enfileirar_bruto(
        corte_id, Path("v.mkv"), pasta / "clip_raw_1.mkv", pasta, trechos, pasta / "d.log"
    )
    pedido = projetos / "fila_remotion" / f"req_{corte_id}_bruto.json"
    return pasta, json.loads(pedido.read_text(encoding="utf-8"))


def test_o_bruto_em_trilhas_segue_um_job_so_e_exclusivo_no_worker(monkeypatch, tmp_path):
    """Um job por corte, sem `category`: a agenda do worker não roda nada ao lado dele.

    É o que impede as trilhas de somarem com o render por fora do portão (ADR-0014).
    """
    monkeypatch.setattr(export_module, "projetos_dir", lambda: tmp_path)

    pasta, pedido = _enfileirar("c1", tmp_path)

    assert [p.name for p in (tmp_path / "fila_remotion").iterdir()] == ["req_c1_bruto.json"]
    assert pedido["cmd"] == ["cmd", "/c", "job_bruto.bat"]
    assert "category" not in pedido
    assert len(list(pasta.glob("job_bruto_trilha_*.bat"))) == 3


def test_dois_cortes_na_fila_nao_dividem_arquivo_nenhum(monkeypatch, tmp_path):
    monkeypatch.setattr(export_module, "projetos_dir", lambda: tmp_path)

    pastas = [_enfileirar(corte, tmp_path)[0] for corte in ("c1", "c2")]

    for pasta, outra in (pastas, pastas[::-1]):
        for arquivo in [*pasta.glob("*.bat"), pasta / "concat_list.txt"]:
            texto = arquivo.read_text(encoding="utf-8")
            assert str(outra) not in texto and outra.as_posix() not in texto
