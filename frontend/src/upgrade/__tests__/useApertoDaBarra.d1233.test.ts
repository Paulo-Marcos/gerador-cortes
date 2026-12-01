// D-1233 (achado da auditoria do PR #474): o teste da D-1206 prova as duas pontas da regra do
// subtítulo espremido, a marca no HTML e a medida pura `medirBarra`, mas troca o hook por um
// mock. Um `useApertoDaBarra` que sobrescrevesse `subtituloEspremido` depois de medir (ou que
// voltasse a montar a medida à mão, sem o campo) deixava a suíte verde.
//
// Aqui o hook roda de verdade. Os testes são em node, sem DOM (`.claude/rules/front-end.md`),
// então o React é trocado só no que o hook usa: `useState`, `useRef` e os efeitos, num
// agendador mínimo que faz o que o React faz na montagem — renderiza, liga as refs aos
// elementos, roda o efeito de layout cujas dependências mudaram e renderiza de novo enquanto
// houver estado novo. As refs apontam para elementos falsos com as medidas da tela, e o
// subtítulo some do "DOM" quando o degrau 1 é cedido, como na `LinhaDoTopo`.
import { describe, expect, it, vi } from 'vitest';

const r = vi.hoisted(() => {
  type Efeito = { deps: unknown[] | undefined; rodar: () => void | (() => void) };
  const estado = { celulas: [] as unknown[], i: 0, sujo: false, efeitos: [] as Efeito[] };

  function celula<T>(inicial: () => T): { valor: T } {
    const i = estado.i++;
    if (!(i in estado.celulas)) estado.celulas[i] = { valor: inicial() };
    return estado.celulas[i] as { valor: T };
  }

  function useState<T>(inicial: T | (() => T)) {
    const c = celula(() => (typeof inicial === 'function' ? (inicial as () => T)() : inicial));
    const definir = (novo: T | ((anterior: T) => T)) => {
      const valor = typeof novo === 'function' ? (novo as (a: T) => T)(c.valor) : novo;
      if (!Object.is(valor, c.valor)) {
        c.valor = valor;
        estado.sujo = true;
      }
    };
    return [c.valor, definir] as const;
  }

  const useRef = <T>(inicial: T) => celula(() => ({ current: inicial })).valor;

  function useEfeito(rodar: Efeito['rodar'], deps?: unknown[]) {
    const c = celula<{ deps: unknown[] | undefined } | null>(() => null);
    const mudou = !c.valor || !deps || deps.some((d, j) => !Object.is(d, c.valor!.deps?.[j]));
    c.valor = { deps };
    if (mudou) estado.efeitos.push({ deps, rodar });
  }

  /** Monta o componente: cada passada renderiza, liga as refs (`ligar`) e roda os efeitos. */
  function montar<T>(componente: () => T, ligar: (resultado: T) => void): T {
    estado.celulas = [];
    for (let passada = 0; passada < 20; passada++) {
      estado.i = 0;
      estado.sujo = false;
      estado.efeitos = [];
      const resultado = componente();
      if (estado.sujo) continue; // estado definido durante a renderização: o React renderiza de novo
      ligar(resultado);
      for (const efeito of estado.efeitos) efeito.rodar();
      if (!estado.sujo) return resultado;
    }
    throw new Error('o componente não parou de renderizar');
  }

  return { useState, useRef, useEfeito, montar };
});

vi.mock('react', async (original) => ({
  ...(await original<typeof import('react')>()),
  useState: r.useState,
  useRef: r.useRef,
  useLayoutEffect: r.useEfeito,
  useEffect: r.useEfeito,
}));

const { NIVEL_MAX, SELETOR_DO_SUBTITULO, useApertoDaBarra } = await import('../apertoDaBarra');

type Largura = { clientWidth: number; scrollWidth: number };

/** A barra larga, com a trilha folgada: só o subtítulo pode pedir aperto. Como na `LinhaDoTopo`,
 *  o subtítulo só está na trilha enquanto o degrau é 0. */
function montarBarra(subtitulo: Largura) {
  return r.montar(
    () => useApertoDaBarra('Biblioteca|Metadados|sub'),
    (aperto) => {
      Object.assign(aperto.barra, { current: { clientWidth: 1300, scrollWidth: 1300 } });
      Object.assign(aperto.trilha, {
        current: {
          offsetWidth: 760,
          querySelector: (seletor: string) => (seletor === SELETOR_DO_SUBTITULO && aperto.nivel === 0 ? subtitulo : null),
        },
      });
      Object.assign(aperto.espacador, { current: { offsetWidth: 8 } });
    },
  );
}

describe('D-1233 · o hook da barra leva a medida do subtítulo ao degrau', () => {
  it('o subtítulo cortado a ponto de não se ler faz o hook ceder o degrau 1, e só ele', () => {
    expect(montarBarra({ clientWidth: 34, scrollWidth: 300 }).nivel).toBe(1);
  });

  it('o subtítulo inteiro não cede degrau nenhum', () => {
    expect(montarBarra({ clientWidth: 300, scrollWidth: 300 }).nivel).toBe(0);
  });

  it('o subtítulo cortado, mas ainda largo para ler, não cede degrau nenhum', () => {
    expect(montarBarra({ clientWidth: 200, scrollWidth: 300 }).nivel).toBe(0);
  });

  // Sem estas, as de cima passariam com um agendador que nunca roda o efeito ou roda só uma vez.
  it('com a barra transbordando em todo degrau, o hook cede até o último', () => {
    const aperto = r.montar(
      () => useApertoDaBarra('x'),
      (a) => {
        Object.assign(a.barra, { current: { clientWidth: 900, scrollWidth: 1100 } });
        Object.assign(a.trilha, { current: { offsetWidth: 40, querySelector: () => null } });
        Object.assign(a.espacador, { current: { offsetWidth: 8 } });
      },
    );
    expect(aperto.nivel).toBe(NIVEL_MAX);
  });

  it('sem as refs ligadas, o hook não mede nem cede', () => {
    const aperto = r.montar(
      () => useApertoDaBarra('x'),
      () => {},
    );
    expect(aperto.nivel).toBe(0);
  });
});
