import { useLayoutEffect, useRef, useState, type RefObject } from 'react';

// O painel da linha do tempo não encolhe abaixo do que ele mostra.
//
// A onda fica com a sobra do painel. A 1024×900 a barra de ferramentas quebra em duas
// linhas e, com a legenda, tomava tudo: a onda ficava com 0 px. Dar altura mínima só à
// onda empurraria a legenda para cima da faixa "O bruto vai ter", então o piso é do
// painel inteiro, e quem cede é o player.
//
// O piso é medido, e não fixo, porque a barra e a legenda quebram conforme a largura e
// os alertas entram e saem. O react-resizable-panels só fala em porcentagem: a conversão
// segue a do painel lateral da Pós (D-1077).

/** O bastante para o desenho da onda aparecer por baixo do rótulo da agulha (18 px). */
export const ALTURA_MINIMA_DA_ONDA_PX = 48;

/** A área da onda dentro do `TimelinePanel`, que tem essa mesma altura mínima no estilo. */
export const SELETOR_DA_ONDA = '[data-area-da-onda]';

/** O player fica com pelo menos 30% (o `minSize` dele). */
const MAXIMO_EM_PERCENTUAL = 70;

interface Alturas {
  /** O que o player e a linha do tempo dividem: o grupo sem a alça entre eles. */
  paineis: number;
  /** Tudo o que o painel mostra: barra, onda, régua, legenda e faixa. */
  conteudo: number;
  onda: number;
}

/** A porcentagem em que cabem a onda na altura mínima e todo o resto. */
export function pisoDaLinhaDoTempo({ paineis, conteudo, onda }: Alturas, minimo: number): number {
  if (!(paineis > 0)) return minimo;
  const precisa = conteudo - onda + ALTURA_MINIMA_DA_ONDA_PX;
  // Uma casa decimal: a sobra de subpixel da medida não vira um piso novo.
  const percentual = Math.ceil((precisa / paineis) * 1000) / 10;
  return Math.min(MAXIMO_EM_PERCENTUAL, Math.max(minimo, percentual));
}

const alturaDe = (el: Element) => el.getBoundingClientRect().height;

const alturaDosPaineis = (grupo: Element) =>
  [...grupo.children].filter((filho) => filho.matches('[data-panel]')).reduce((soma, painel) => soma + alturaDe(painel), 0);

/** O `minSize` do painel, medido pelo elemento que envolve todo o conteúdo dele. */
export function usePisoDaLinhaDoTempo(minimo: number): [RefObject<HTMLDivElement | null>, number] {
  const conteudoRef = useRef<HTMLDivElement>(null);
  const [piso, setPiso] = useState(minimo);

  useLayoutEffect(() => {
    const conteudo = conteudoRef.current;
    const grupo = conteudo?.closest('[data-panel-group]');
    const onda = conteudo?.querySelector(SELETOR_DA_ONDA);
    if (!conteudo || !grupo || !onda || typeof ResizeObserver === 'undefined') return;
    const medir = () =>
      setPiso(
        pisoDaLinhaDoTempo(
          { paineis: alturaDosPaineis(grupo), conteudo: alturaDe(conteudo), onda: alturaDe(onda) },
          minimo,
        ),
      );
    medir();
    const observador = new ResizeObserver(medir);
    for (const el of [grupo, conteudo, onda]) observador.observe(el);
    return () => observador.disconnect();
  }, [minimo]);

  return [conteudoRef, piso];
}
