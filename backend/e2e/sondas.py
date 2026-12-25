"""As medidas que a suíte faz na tela: cada uma devolve a lista do que está errado.

São de geometria, e não de imagem: tema, fonte e cor podem mudar sem que a suíte reclame.
"""

from __future__ import annotations

from playwright.sync_api import Page

_FOLGA_PX = 2

_ROLAGEM = """(folga) => {
  const rola = (e) => /auto|scroll/.test(getComputedStyle(e).overflowY)
    && e.scrollHeight > e.clientHeight + folga;
  const nome = (e) => `${e.tagName.toLowerCase()} «${(e.innerText || '').slice(0, 40)}»`;
  const achados = [];
  const raiz = document.documentElement;
  if (raiz.scrollWidth > innerWidth + folga) achados.push('a página rola para o lado');
  for (const e of document.querySelectorAll('body *')) {
    if (!e.getClientRects().length || !rola(e)) continue;
    for (let pai = e.parentElement; pai; pai = pai.parentElement) {
      if (rola(pai)) { achados.push(`${nome(e)} rola dentro de ${nome(pai)}`); break; }
    }
  }
  return achados;
}"""

# O ponto do meio de cada item tem de responder ao clique: pega o menu que passa da janela,
# o que o pai recorta e o que outra peça cobre, sem precisar distinguir os três.
_ITENS_FORA_DE_ALCANCE = """() => {
  const itens = [...document.querySelectorAll('[role=menu] [role=menuitem]')];
  if (!itens.length) return ['nenhum menu aberto'];
  // O foco vai para o primeiro item ao abrir, e o navegador rola até ele inclusive o pai que
  // só recorta: o item fica ao alcance, mas com a tela deslocada e sem barra para desfazer.
  for (let pai = itens[0].parentElement; pai; pai = pai.parentElement) {
    if (getComputedStyle(pai).overflowY === 'hidden' && pai.scrollTop > 0) {
      return [`o menu deslocou a tela em ${pai.scrollTop}px`];
    }
  }
  return itens.filter((e) => {
    const r = e.getBoundingClientRect();
    const alvo = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    return !alvo || !e.contains(alvo);
  }).map((e) => e.innerText.trim());
}"""


def rolagem_indevida(pagina: Page) -> list[str]:
    """Rolagem dentro de rolagem, e página que rola para o lado."""
    return pagina.evaluate(_ROLAGEM, _FOLGA_PX)


def itens_fora_de_alcance(pagina: Page) -> list[str]:
    """O que do menu aberto o ponteiro não alcança, ou só alcança com a tela deslocada."""
    return pagina.evaluate(_ITENS_FORA_DE_ALCANCE)
