"""Portão enxuto: CSS do frontend e config do Tailwind/PostCSS rodam o completo (D-1266).

A auditoria do D-1264 (achado N1) mostrou que o delta não roda o `npm run build`, e
só ele passa a CSS pelo Tailwind e pelo PostCSS: um `@apply` inválido no
`frontend/src/index.css` passava no lint, nos tipos e no vitest, e só o CI acusava.
Quem toca CSS ou a config que a processa não é pequeno.
"""

import pytest

from tests.test_portao_delta_d1264 import _m, delta


@pytest.mark.parametrize(
    "caminho",
    ["frontend/src/index.css", "frontend/src/styles/tokens.css"],
)
def test_css_do_frontend_roda_completo(caminho):
    veredito = delta.classificar_delta([_m(caminho, linhas=1)])

    assert not veredito.pequeno
    assert caminho in veredito.motivo
    assert "build" in veredito.motivo


@pytest.mark.parametrize(
    "caminho",
    ["frontend/tailwind.config.ts", "frontend/postcss.config.js"],
)
def test_config_do_tailwind_e_do_postcss_e_sensivel(caminho):
    veredito = delta.classificar_delta([_m(caminho, linhas=1)])

    assert delta.eh_sensivel(caminho)
    assert not veredito.pequeno
    assert "configuração" in veredito.motivo


def test_codigo_do_frontend_sem_css_segue_pequeno():
    veredito = delta.classificar_delta(
        [_m("frontend/src/features/cortes/Lista.tsx"), _m("frontend/src/lib/cores.ts")]
    )

    assert veredito.pequeno, veredito.motivo
