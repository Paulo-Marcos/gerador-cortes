"""A chave da API do Gemini serve só à imagem da capa; texto vai pela assinatura."""

import pytest
from app.domain.compartilhado.modelos_ia import completar
from app.infrastructure import gemini_client
from app.main import app
from app.services.canal import modelos_ia


def test_as_rotas_de_texto_pela_api_do_gemini_nao_existem():
    caminhos = app.openapi()["paths"]

    assert "/api/cortes/{corte_id}/gerar-cenas-remotion" not in caminhos
    assert "/api/cortes/{corte_id}/analisar-desvios-ia" not in caminhos


@pytest.mark.parametrize(
    "caminho",
    [
        # As mesmas tarefas, pela assinatura do Claude ou do Gemini.
        "/api/claude/corte/{corte_id}/gerar-cenas",
        "/api/claude/corte/{corte_id}/gerar-trechos",
        # E o modo manual, que cola a resposta de uma IA de fora.
        "/api/cortes/{corte_id}/cenas-remotion/prompt",
        "/api/cortes/{corte_id}/cenas-remotion/importar",
        "/api/cortes/{corte_id}/desvios/prompt",
        "/api/cortes/{corte_id}/desvios/importar",
    ],
)
def test_os_outros_caminhos_das_cenas_e_dos_trechos_continuam(caminho):
    assert caminho in app.openapi()["paths"]


def test_a_tela_de_canais_oferece_so_o_modelo_de_imagem_da_api():
    assert [p.key for p in modelos_ia.PAPEIS if p.provedor == "gemini_api"] == ["gemini_api_imagem"]
    assert callable(gemini_client.generate_image)


def test_o_modelo_de_texto_ja_gravado_no_canal_e_ignorado():
    """O canal que escolheu um modelo de texto antes da remoção continua lendo os outros."""
    modelos = completar({"gemini_api_texto": "gemini-x", "gemini_api_imagem": "imagem-y"})

    assert modelos.gemini_api_imagem == "imagem-y"
    assert "gemini_api_texto" not in modelos.escolhas


def test_salvar_outro_modelo_funciona_com_o_de_texto_ainda_gravado(tmp_path):
    db = tmp_path / "settings.db"
    modelos_ia.modelos_ia_store.gravar(db, "canal", {"gemini_api_texto": "gemini-x"})

    modelos_ia.definir_modelos({"claude_medio": "outro"}, db_path=db, channel_id="canal")

    assert modelos_ia.modelos_ia_store.ler(db, "canal") == {"claude_medio": "outro"}
