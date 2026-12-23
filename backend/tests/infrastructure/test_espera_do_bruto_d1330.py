"""D-1330: quanto o bruto espera pelo worker, e o que cada relógio mede.

O prazo único de 10 minutos corria desde a entrada na fila. Com a webcam corrigida o
bruto demora mais, e quatro brutos liberados juntos pela mesma medição derrubavam o
último com "o worker não respondeu", com o worker trabalhando o tempo todo.
"""

import pytest
from app.infrastructure import espera_do_bruto
from app.infrastructure.espera_do_bruto import esperar_o_bruto

SEM_SINAL = 600


class Fila:
    """O relógio anda a cada consulta, e o worker escreve na fila na hora marcada."""

    def __init__(self, pasta, monkeypatch):
        self.pasta, self.agora, self.eventos = pasta, 0, []

        async def _dormir(segundos):
            self.agora += segundos
            for quando, acao in self.eventos:
                if quando <= self.agora:
                    acao()

        monkeypatch.setattr(espera_do_bruto.asyncio, "sleep", _dormir)

    def escrever(self, quando, nome):
        self.eventos.append((quando, lambda: (self.pasta / nome).write_text("{}")))

    def apagar(self, quando, nome):
        self.eventos.append((quando, lambda: (self.pasta / nome).unlink(missing_ok=True)))

    async def esperar(self, duracao_seg=1080.0):
        return await esperar_o_bruto(
            self.pasta,
            "c1_bruto",
            duracao_seg=duracao_seg,
            sem_sinal_seg=SEM_SINAL,
            intervalo_seg=2,
        )


@pytest.fixture
def fila(tmp_path, monkeypatch):
    return Fila(tmp_path, monkeypatch)


@pytest.mark.asyncio
async def test_worker_que_nao_da_sinal_desiste_em_dez_minutos(fila):
    assert await fila.esperar() == "Timeout: Native Worker não respondeu em 10 minutos."
    assert fila.agora == SEM_SINAL


@pytest.mark.asyncio
async def test_a_vez_dos_outros_na_fila_nao_conta_como_worker_parado(fila):
    # Vinte minutos atrás de outro job; depois roda o seu e responde.
    (fila.pasta / "ack_outro.json").write_text("{}")
    fila.apagar(1200, "ack_outro.json")
    fila.escrever(1210, "ack_c1_bruto.json")
    fila.escrever(1500, "res_c1_bruto.json")
    assert await fila.esperar() is None


@pytest.mark.asyncio
async def test_worker_que_morre_com_outro_job_aberto_nao_prende_para_sempre(fila):
    (fila.pasta / "ack_outro.json").write_text("{}")
    assert "não saiu da fila" in await fila.esperar()
    assert fila.agora <= 14400


@pytest.mark.asyncio
async def test_corte_longo_tem_prazo_do_seu_tamanho(fila):
    # 65 minutos de corte, renderizados em 11: passava do prazo único.
    fila.escrever(2, "ack_c1_bruto.json")
    fila.escrever(660, "res_c1_bruto.json")
    assert await fila.esperar(duracao_seg=3900.0) is None


@pytest.mark.asyncio
async def test_bruto_que_trava_rodando_diz_que_travou(fila):
    fila.escrever(2, "ack_c1_bruto.json")
    assert await fila.esperar(duracao_seg=1200.0) == (
        "Timeout: Native Worker não terminou o bruto em 20 minutos."
    )


@pytest.mark.asyncio
async def test_corte_curto_mantem_os_dez_minutos(fila):
    fila.escrever(2, "ack_c1_bruto.json")
    assert await fila.esperar(duracao_seg=60.0) == (
        "Timeout: Native Worker não terminou o bruto em 10 minutos."
    )
